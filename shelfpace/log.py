"""Local SQLite log of shelving mornings.

One row per section per morning: what arrived, how big the team was, when
they started and finished, and total team break minutes.

Data rules (see docs/DATA_POLICY.md):
* Team level only. There are no columns for names or for who did what.
* The database lives on your own machine, by default in ``data/private/``,
  which git ignores. Never commit it.
"""

from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import TextIO

DEFAULT_DB = Path("data/private/shelfpace.db")
SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS mornings (
    id                 INTEGER PRIMARY KEY,
    date               TEXT    NOT NULL,          -- YYYY-MM-DD
    section            TEXT    NOT NULL,
    team_size          INTEGER NOT NULL CHECK (team_size >= 1),
    start              TEXT    NOT NULL,          -- HH:MM
    finish             TEXT    NOT NULL,          -- HH:MM
    team_break_minutes REAL    NOT NULL DEFAULT 0 CHECK (team_break_minutes >= 0),
    notes              TEXT    NOT NULL DEFAULT '',
    UNIQUE (date, section)
);
CREATE TABLE IF NOT EXISTS morning_units (
    morning_id INTEGER NOT NULL REFERENCES mornings(id) ON DELETE CASCADE,
    unit_type  TEXT    NOT NULL,
    count      REAL    NOT NULL CHECK (count >= 0),
    PRIMARY KEY (morning_id, unit_type)
);
"""


class LogError(ValueError):
    """A morning could not be saved, found or read."""


def _minutes(t: time) -> int:
    return t.hour * 60 + t.minute


@dataclass(frozen=True)
class Morning:
    """One section's shelving on one morning. Team-level only."""

    date: date
    section: str
    team_size: int
    start: time
    finish: time
    team_break_minutes: float = 0
    units: dict[str, float] = field(default_factory=dict)
    notes: str = ""

    def __post_init__(self) -> None:
        if not self.section.strip():
            raise LogError("section must not be empty")
        if isinstance(self.team_size, bool) or self.team_size < 1:
            raise LogError("team size must be at least 1")
        if self.team_break_minutes < 0:
            raise LogError("break minutes must be >= 0")
        if _minutes(self.finish) <= _minutes(self.start):
            raise LogError(f"finish {self.finish:%H:%M} must be after start {self.start:%H:%M}")
        if self.team_break_minutes >= self.team_size * self.elapsed_hours * 60:
            raise LogError("breaks are longer than the whole team's shift")
        for unit, count in self.units.items():
            if not unit.strip():
                raise LogError("unit type must not be empty")
            if count < 0:
                raise LogError(f"count for {unit!r} must be >= 0")

    @property
    def elapsed_hours(self) -> float:
        return (_minutes(self.finish) - _minutes(self.start)) / 60

    @property
    def observed_work_hours(self) -> float:
        """Person-hours actually worked: team x elapsed time, minus breaks.

        This is the number later PRs compare against ``workload_hours``.
        """
        return self.team_size * self.elapsed_hours - self.team_break_minutes / 60


def connect(path: str | Path = DEFAULT_DB) -> sqlite3.Connection:
    """Open (and if needed create) the log database."""
    path = Path(path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        conn.close()
        raise LogError(f"database schema v{version} is newer than this version of shelfpace")
    conn.executescript(_SCHEMA)
    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
    conn.commit()
    return conn


def add_morning(conn: sqlite3.Connection, morning: Morning, replace: bool = False) -> int:
    """Save a morning and return its id.

    A section can only have one entry per date. Pass ``replace=True`` to
    overwrite an existing one.
    """
    with conn:
        existing = conn.execute(
            "SELECT id FROM mornings WHERE date = ? AND section = ?",
            (morning.date.isoformat(), morning.section),
        ).fetchone()
        if existing and not replace:
            raise LogError(
                f"{morning.section} already has an entry for {morning.date}; "
                "use replace to overwrite"
            )
        if existing:
            conn.execute("DELETE FROM mornings WHERE id = ?", (existing[0],))
        cur = conn.execute(
            "INSERT INTO mornings (date, section, team_size, start, finish, "
            "team_break_minutes, notes) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                morning.date.isoformat(),
                morning.section,
                morning.team_size,
                morning.start.strftime("%H:%M"),
                morning.finish.strftime("%H:%M"),
                morning.team_break_minutes,
                morning.notes,
            ),
        )
        morning_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO morning_units (morning_id, unit_type, count) VALUES (?, ?, ?)",
            [(morning_id, unit, count) for unit, count in morning.units.items()],
        )
    return morning_id


def list_mornings(
    conn: sqlite3.Connection, section: str | None = None, since: date | None = None
) -> list[Morning]:
    """All logged mornings, oldest first, optionally filtered."""
    query = "SELECT id, date, section, team_size, start, finish, team_break_minutes, notes "
    query += "FROM mornings WHERE 1 = 1"
    params: list[object] = []
    if section:
        query += " AND section = ?"
        params.append(section)
    if since:
        query += " AND date >= ?"
        params.append(since.isoformat())
    query += " ORDER BY date, section"

    mornings = []
    for mid, d, sec, team, start, finish, breaks, notes in conn.execute(query, params):
        units = dict(
            conn.execute(
                "SELECT unit_type, count FROM morning_units "
                "WHERE morning_id = ? ORDER BY unit_type",
                (mid,),
            ).fetchall()
        )
        mornings.append(
            Morning(
                date=date.fromisoformat(d),
                section=sec,
                team_size=team,
                start=datetime.strptime(start, "%H:%M").time(),
                finish=datetime.strptime(finish, "%H:%M").time(),
                team_break_minutes=breaks,
                units=units,
                notes=notes,
            )
        )
    return mornings


def delete_morning(conn: sqlite3.Connection, on: date, section: str) -> None:
    with conn:
        cur = conn.execute(
            "DELETE FROM mornings WHERE date = ? AND section = ?", (on.isoformat(), section)
        )
    if cur.rowcount == 0:
        raise LogError(f"no entry for {section} on {on}")


def export_csv(mornings: Iterable[Morning], out: TextIO) -> int:
    """Write mornings as a wide CSV (one column per unit type) for pandas.

    Returns the number of rows written.
    """
    mornings = list(mornings)
    unit_types = sorted({u for m in mornings for u in m.units})
    writer = csv.writer(out)
    writer.writerow(
        [
            "date",
            "weekday",
            "section",
            "team_size",
            "start",
            "finish",
            "team_break_minutes",
            "observed_work_hours",
            *[f"units_{u}" for u in unit_types],
            "notes",
        ]
    )
    for m in mornings:
        writer.writerow(
            [
                m.date.isoformat(),
                m.date.strftime("%a"),
                m.section,
                m.team_size,
                m.start.strftime("%H:%M"),
                m.finish.strftime("%H:%M"),
                f"{m.team_break_minutes:g}",
                f"{m.observed_work_hours:.2f}",
                *[f"{m.units.get(u, 0):g}" for u in unit_types],
                m.notes,
            ]
        )
    return len(mornings)
