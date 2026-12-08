"""Deterministic staffing calculator.

The core idea is one formula:

    people_needed = workload / (pace x time)

where
    workload  = how much work the delivery is, in person-hours
    pace      = units shelved per person-hour, for a *team-level average*
    time      = hours available between shelving start and the deadline

Pace is always a team average for a section. This module never models,
stores or estimates the speed of an individual colleague.

Different load types (cages, dollies, pallets of trays...) take different
amounts of effort, so each type has its own pace. Workload is a fixed
overhead (date checks, rotation) plus the sum over types of ``count / pace``.

Known simplifications (see docs/ASSUMPTIONS.md):
* Adding people is assumed to speed the work up linearly. In real aisles,
  people get in each other's way, so this is optimistic for large teams.
* Every unit of a given type is assumed to take the same effort.
* Breaks are counted as a team total and spread evenly across the team.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

# Any date works: we only use it to do arithmetic on clock times.
_ANCHOR = date(2000, 1, 1)


@dataclass(frozen=True)
class LoadItem:
    """A number of delivery units of one type, e.g. 12 dollies."""

    unit_type: str
    count: float

    def __post_init__(self) -> None:
        if not self.unit_type:
            raise ValueError("unit_type must not be empty")
        if self.count < 0:
            raise ValueError(f"count for {self.unit_type!r} must be >= 0, got {self.count}")


def workload_hours(
    items: Iterable[LoadItem], pace: Mapping[str, float], overhead_hours: float = 0
) -> float:
    """Total work in person-hours.

    ``pace`` maps unit type -> units one person shelves per hour
    (team-level average).

    ``overhead_hours`` is fixed work that takes about the same time every
    morning whatever the delivery size, such as date checks and rotation.
    """
    if overhead_hours < 0:
        raise ValueError("overhead_hours must be >= 0")
    total = float(overhead_hours)
    for item in items:
        if item.unit_type not in pace:
            raise KeyError(f"no pace given for unit type {item.unit_type!r}")
        rate = pace[item.unit_type]
        if rate <= 0:
            raise ValueError(f"pace for {item.unit_type!r} must be > 0, got {rate}")
        total += item.count / rate
    return total


def available_hours(start: time, deadline: time, break_minutes: float = 0) -> float:
    """Working hours between ``start`` and ``deadline`` on the same morning,
    minus any break time.
    """
    if break_minutes < 0:
        raise ValueError("break_minutes must be >= 0")
    start_dt = datetime.combine(_ANCHOR, start)
    end_dt = datetime.combine(_ANCHOR, deadline)
    if end_dt <= start_dt:
        raise ValueError(f"deadline {deadline} must be after start {start}")
    hours = (end_dt - start_dt).total_seconds() / 3600 - break_minutes / 60
    if hours <= 0:
        raise ValueError("breaks use up all the available time")
    return hours


def people_needed(workload: float, hours: float) -> int:
    """Whole number of people needed to finish ``workload`` person-hours
    in ``hours``. Always rounds up: 2.1 people means 3 people.
    """
    if workload < 0:
        raise ValueError("workload must be >= 0")
    if hours <= 0:
        raise ValueError("hours must be > 0")
    # Round first so floating-point noise such as 3.0000000000000004
    # does not turn into an extra person.
    return math.ceil(round(workload / hours, 9))


def finish_time(start: time, workload: float, people: int, team_break_minutes: float = 0) -> time:
    """Clock time the team finishes, given a team size.

    ``team_break_minutes`` is the total break time for the whole team, for
    example 15 + 30 = 45 for two people. Breaks are spread evenly across the
    team, so they push the finish back by ``team_break_minutes / people``.
    """
    if people <= 0:
        raise ValueError("people must be >= 1")
    if workload < 0:
        raise ValueError("workload must be >= 0")
    if team_break_minutes < 0:
        raise ValueError("team_break_minutes must be >= 0")
    elapsed = timedelta(hours=(workload + team_break_minutes / 60) / people)
    if elapsed >= timedelta(days=1):
        raise ValueError("finish time is more than a day after start")
    return (datetime.combine(_ANCHOR, start) + elapsed).time()


def required_pace_factor(workload: float, people: int, hours: float) -> float:
    """How much faster than the usual pace a team of ``people`` would need
    to work to finish in ``hours``.

    1.0 means the usual pace is enough; 1.25 means 25% faster than usual;
    values below 1.0 mean there is slack.
    """
    if people <= 0:
        raise ValueError("people must be >= 1")
    if hours <= 0:
        raise ValueError("hours must be > 0")
    if workload < 0:
        raise ValueError("workload must be >= 0")
    return workload / (people * hours)


@dataclass(frozen=True)
class Plan:
    workload_hours: float
    available_hours: float
    people_needed: int
    finish_with_current_team: time
    pace_factor_with_current_team: float


def plan_section(
    items: Iterable[LoadItem],
    pace: Mapping[str, float],
    start: time,
    deadline: time,
    current_team: int,
    team_break_minutes: float = 0,
    breaks_before_deadline: bool = False,
    overhead_hours: float = 0,
) -> Plan:
    """Answer the three questions for one section in one call:
    how many people, when the current team finishes, and how hard the
    current team would have to push to make the deadline.

    ``team_break_minutes`` is the total break time for the current team.
    It always counts towards the finish time. It only reduces the time
    available before the deadline if ``breaks_before_deadline`` is True,
    because early-morning breaks are often taken after opening.
    """
    if current_team <= 0:
        raise ValueError("current_team must be >= 1")
    work = workload_hours(items, pace, overhead_hours)
    per_person_break = team_break_minutes / current_team if breaks_before_deadline else 0
    hours = available_hours(start, deadline, per_person_break)
    return Plan(
        workload_hours=work,
        available_hours=hours,
        people_needed=people_needed(work, hours),
        finish_with_current_team=finish_time(start, work, current_team, team_break_minutes),
        pace_factor_with_current_team=required_pace_factor(work, current_team, hours),
    )
