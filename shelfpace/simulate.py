"""Monte Carlo: turn single numbers into ranges.

The plain calculator gives one answer from one guess. Real mornings vary:
some Saturdays have 11 dollies, some 15; some mornings go well, some don't.
This module runs the calculator many times with values drawn from ranges
and reports how often each team size finishes in time.

Each simulated morning draws:
* every delivery count uniformly from its ``[low, high]`` range
  (whole numbers if both ends are whole numbers);
* one *pace factor* for the whole section from a triangular distribution
  between ``1 - pace_spread`` and ``1 + pace_spread``, most likely 1.0.
  A good or bad morning affects all unit types together.

A section's fixed overhead (date checks, rotation) is added to every run
unchanged: it is not drawn from a range and the pace factor does not apply.

Sections are simulated independently. Everything is team-level.
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from shelfpace.calculator import people_needed


@dataclass(frozen=True)
class SectionSimulation:
    """Results of many simulated mornings for one section.

    ``work`` is person-hours per run. ``finish`` is hours after the start
    for the current team, including breaks.
    """

    name: str
    team: int
    break_hours_per_person: float
    work: list[float]
    finish: list[float]


def _draw_count(rng: random.Random, low: float, high: float) -> float:
    if low == high:
        return low
    if float(low).is_integer() and float(high).is_integer():
        return rng.randint(int(low), int(high))
    return rng.uniform(low, high)


def simulate_section(
    name: str,
    ranges: Mapping[str, tuple[float, float]],
    pace: Mapping[str, float],
    team: int,
    team_break_minutes: float = 0,
    pace_spread: float = 0.0,
    runs: int = 10_000,
    rng: random.Random | None = None,
    overhead_hours: float = 0,
) -> SectionSimulation:
    if runs < 1:
        raise ValueError("runs must be >= 1")
    if team < 1:
        raise ValueError("team must be >= 1")
    if not 0 <= pace_spread < 1:
        raise ValueError("pace_spread must be from 0 to below 1")
    if team_break_minutes < 0:
        raise ValueError("team_break_minutes must be >= 0")
    if overhead_hours < 0:
        raise ValueError("overhead_hours must be >= 0")
    for unit, rate in pace.items():
        if rate <= 0:
            raise ValueError(f"pace for {unit!r} must be > 0")
    missing = set(ranges) - set(pace)
    if missing:
        raise KeyError(f"no pace given for unit types {sorted(missing)}")

    rng = rng or random.Random()
    break_hours = team_break_minutes / 60 / team
    work: list[float] = []
    finish: list[float] = []
    for _ in range(runs):
        base = sum(_draw_count(rng, lo, hi) / pace[unit] for unit, (lo, hi) in ranges.items())
        factor = rng.triangular(1 - pace_spread, 1 + pace_spread, 1) if pace_spread else 1.0
        w = overhead_hours + base / factor
        work.append(w)
        finish.append(w / team + break_hours)
    return SectionSimulation(name, team, break_hours, work, finish)


def percentile(values: Sequence[float], p: float) -> float:
    """Nearest-rank percentile, ``p`` from 0 to 1. ``p=0.9`` means 90% of
    values are at or below the result.
    """
    if not values:
        raise ValueError("no values")
    if not 0 <= p <= 1:
        raise ValueError("p must be from 0 to 1")
    ordered = sorted(values)
    index = max(math.ceil(p * len(ordered)) - 1, 0)
    return ordered[index]


def chance_of_finishing(work: Sequence[float], people: int, hours: float) -> float:
    """Share of simulated mornings where ``people`` finish ``work`` within
    ``hours`` of working time.
    """
    if people < 1:
        raise ValueError("people must be >= 1")
    if hours <= 0:
        raise ValueError("hours must be > 0")
    if not work:
        raise ValueError("no values")
    capacity = people * hours
    return sum(1 for w in work if w <= capacity + 1e-9) / len(work)


def people_for_confidence(work: Sequence[float], hours: float, confidence: float) -> int:
    """Smallest team that finishes in ``hours`` on at least ``confidence``
    of simulated mornings.
    """
    if not 0 < confidence <= 1:
        raise ValueError("confidence must be above 0 and at most 1")
    return people_needed(percentile(work, confidence), hours)
