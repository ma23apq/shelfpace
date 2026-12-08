"""Load section profiles (pace, team size, breaks and example deliveries)
from a JSON file.

A profile describes a *team*, never a person. See docs/DATA_POLICY.md.
The file in ``examples/`` is made up.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import time
from pathlib import Path

from shelfpace.calculator import LoadItem


class ProfileError(ValueError):
    """The profile file is missing something or has a bad value."""


@dataclass(frozen=True)
class Section:
    name: str
    pace: dict[str, float]
    team: int
    team_break_minutes: float
    days: dict[str, list[LoadItem]]


@dataclass(frozen=True)
class Profiles:
    start: time
    deadlines: list[time]
    sections: dict[str, Section]

    def day_names(self) -> list[str]:
        names: list[str] = []
        for section in self.sections.values():
            for day in section.days:
                if day not in names:
                    names.append(day)
        return names


def parse_clock(text: str) -> time:
    """Parse ``"HH:MM"`` into a time."""
    try:
        hours, minutes = text.split(":")
        return time(int(hours), int(minutes))
    except (ValueError, AttributeError) as exc:
        raise ProfileError(f"expected a time like 06:30, got {text!r}") from exc


def _positive_number(value: object, what: str, allow_zero: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProfileError(f"{what} must be a number, got {value!r}")
    if value < 0 or (value == 0 and not allow_zero):
        raise ProfileError(f"{what} must be {'>= 0' if allow_zero else '> 0'}, got {value}")
    return float(value)


def _parse_section(name: str, raw: dict) -> Section:
    for key in ("pace", "team", "days"):
        if key not in raw:
            raise ProfileError(f"section {name!r} is missing {key!r}")

    pace = {
        unit: _positive_number(rate, f"{name}: pace for {unit!r}")
        for unit, rate in raw["pace"].items()
    }
    team = raw["team"]
    if isinstance(team, bool) or not isinstance(team, int) or team < 1:
        raise ProfileError(f"{name}: team must be a whole number >= 1, got {team!r}")
    breaks = _positive_number(
        raw.get("team_break_minutes", 0), f"{name}: team_break_minutes", allow_zero=True
    )

    days: dict[str, list[LoadItem]] = {}
    for day, counts in raw["days"].items():
        items = []
        for unit, count in counts.items():
            if unit not in pace:
                raise ProfileError(f"{name}/{day}: no pace given for unit type {unit!r}")
            items.append(
                LoadItem(unit, _positive_number(count, f"{name}/{day}: {unit}", allow_zero=True))
            )
        days[day] = items

    return Section(name=name, pace=pace, team=team, team_break_minutes=breaks, days=days)


def parse_profiles(raw: dict) -> Profiles:
    if "sections" not in raw or not raw["sections"]:
        raise ProfileError("profile file has no sections")
    deadlines = [parse_clock(d) for d in raw.get("deadlines", ["06:30"])]
    if not deadlines:
        raise ProfileError("give at least one deadline")
    return Profiles(
        start=parse_clock(raw.get("start", "04:00")),
        deadlines=deadlines,
        sections={name: _parse_section(name, sec) for name, sec in raw["sections"].items()},
    )


def load_profiles(path: str | Path) -> Profiles:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ProfileError(f"{path} is not valid JSON: {exc}") from exc
    return parse_profiles(raw)
