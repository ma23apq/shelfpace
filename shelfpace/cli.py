"""Command line.

python -m shelfpace plan examples/sections.json --day busy
python -m shelfpace simulate examples/sections.json --day busy
"""

from __future__ import annotations

import argparse
import random
import sqlite3
import sys
from collections.abc import Sequence
from datetime import date, datetime, timedelta

from shelfpace import log as morning_log
from shelfpace.calculator import available_hours, plan_section
from shelfpace.profiles import ProfileError, Profiles, load_profiles, parse_clock
from shelfpace.simulate import (
    chance_of_finishing,
    people_for_confidence,
    percentile,
    simulate_section,
)


def _fmt_time(t) -> str:
    return t.strftime("%H:%M")


def _clock_after(start, hours: float) -> str:
    if hours >= 24:
        return "next day"
    return (datetime.combine(datetime.min, start) + timedelta(hours=hours)).strftime("%H:%M")


def _table(headers: list[str], rows: list[list[str]]) -> list[str]:
    widths = [max(len(r[i]) for r in [headers, *rows]) for i in range(len(headers))]

    def line(cells: list[str]) -> str:
        return "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True)).rstrip()

    return [line(headers), line(["-" * w for w in widths]), *[line(r) for r in rows]]


def _sections_for_day(profiles: Profiles, day: str):
    sections = [s for s in profiles.sections.values() if day in s.days]
    if not sections:
        raise ProfileError(
            f"no section has a day called {day!r}; choose from {profiles.day_names()}"
        )
    return sections


def plan_table(
    profiles: Profiles, day: str, deadlines: Sequence, breaks_before_deadline: bool = False
) -> tuple[list[str], list[list[str]]]:
    """Headers and rows for the plan table. The last row is TOTAL."""
    sections = _sections_for_day(profiles, day)

    headers = ["Section", "Work (h)", "Team", "Team finishes"] + [
        f"Need by {_fmt_time(d)}" for d in deadlines
    ]
    rows: list[list[str]] = []
    total_work = 0.0
    total_team = 0
    latest_finish = None
    totals_needed = [0] * len(deadlines)

    for section in sections:
        plans = [
            plan_section(
                items=section.days[day],
                pace=section.pace,
                start=profiles.start,
                deadline=d,
                current_team=section.team,
                team_break_minutes=section.team_break_minutes,
                breaks_before_deadline=breaks_before_deadline,
                overhead_hours=section.overhead_hours,
            )
            for d in deadlines
        ]
        first = plans[0]
        total_work += first.workload_hours
        total_team += section.team
        if latest_finish is None or first.finish_with_current_team > latest_finish:
            latest_finish = first.finish_with_current_team
        for i, p in enumerate(plans):
            totals_needed[i] += p.people_needed
        rows.append(
            [
                section.name,
                f"{first.workload_hours:.1f}",
                str(section.team),
                _fmt_time(first.finish_with_current_team),
            ]
            + [str(p.people_needed) for p in plans]
        )

    rows.append(
        ["TOTAL", f"{total_work:.1f}", str(total_team), _fmt_time(latest_finish)]
        + [str(n) for n in totals_needed]
    )
    return headers, rows


def render_plan(
    profiles: Profiles, day: str, deadlines: Sequence, breaks_before_deadline: bool = False
) -> str:
    headers, rows = plan_table(profiles, day, deadlines, breaks_before_deadline)
    out = [
        f"Day: {day}   Start: {_fmt_time(profiles.start)}",
        *_table(headers, rows),
        "",
        "Team-level estimates only. 'Need by' assumes extra people speed things up",
        "in proportion, which is optimistic. See docs/ASSUMPTIONS.md.",
    ]
    return "\n".join(out)


def simulation_tables(
    profiles: Profiles,
    day: str,
    deadlines: Sequence,
    runs: int = 10_000,
    confidence: float = 0.8,
    seed: int | None = None,
    breaks_before_deadline: bool = False,
):
    """Return ``(headers, rows, chance_headers, chance_rows)``."""
    sections = _sections_for_day(profiles, day)
    rng = random.Random(seed)
    start = profiles.start

    sims = [
        simulate_section(
            name=sec.name,
            ranges=sec.ranges[day],
            pace=sec.pace,
            team=sec.team,
            team_break_minutes=sec.team_break_minutes,
            pace_spread=sec.pace_spread,
            runs=runs,
            rng=rng,
            overhead_hours=sec.overhead_hours,
        )
        for sec in sections
    ]

    def hours_for(sim, deadline) -> float:
        per_person_break = sim.break_hours_per_person * 60 if breaks_before_deadline else 0
        return available_hours(start, deadline, per_person_break)

    need_headers = [f"Need by {_fmt_time(d)}" for d in deadlines]
    headers = ["Section", "Work P10-P90 (h)", "Team", "Finish P50", "Finish P90", *need_headers]
    rows = []
    totals_needed = [0] * len(deadlines)
    for sim in sims:
        needs = [people_for_confidence(sim.work, hours_for(sim, d), confidence) for d in deadlines]
        for i, n in enumerate(needs):
            totals_needed[i] += n
        rows.append(
            [
                sim.name,
                f"{percentile(sim.work, 0.1):.1f}-{percentile(sim.work, 0.9):.1f}",
                str(sim.team),
                _clock_after(start, percentile(sim.finish, 0.5)),
                _clock_after(start, percentile(sim.finish, 0.9)),
                *[str(n) for n in needs],
            ]
        )
    total_work = [sum(ws) for ws in zip(*(s.work for s in sims), strict=True)]
    latest = [max(fs) for fs in zip(*(s.finish for s in sims), strict=True)]
    rows.append(
        [
            "TOTAL",
            f"{percentile(total_work, 0.1):.1f}-{percentile(total_work, 0.9):.1f}",
            str(sum(s.team for s in sims)),
            _clock_after(start, percentile(latest, 0.5)),
            _clock_after(start, percentile(latest, 0.9)),
            *[str(n) for n in totals_needed],
        ]
    )

    chance_rows = [
        [
            sim.name,
            *[
                f"{chance_of_finishing(sim.work, sim.team, hours_for(sim, d)):.0%}"
                for d in deadlines
            ],
        ]
        for sim in sims
    ]

    chance_headers = ["Section", *[_fmt_time(d) for d in deadlines]]
    return headers, rows, chance_headers, chance_rows


def render_simulation(
    profiles: Profiles,
    day: str,
    deadlines: Sequence,
    runs: int = 10_000,
    confidence: float = 0.8,
    seed: int | None = None,
    breaks_before_deadline: bool = False,
) -> str:
    headers, rows, chance_headers, chance_rows = simulation_tables(
        profiles, day, deadlines, runs, confidence, seed, breaks_before_deadline
    )
    start = profiles.start
    pct = f"{confidence:.0%}"
    out = [
        f"Day: {day}   Start: {_fmt_time(start)}   Runs: {runs}   "
        f"'Need by' = people to finish on {pct} of mornings",
        *_table(headers, rows),
        "",
        "Chance the usual team has finished shelving by:",
        *_table(chance_headers, chance_rows),
        "",
        "Team-level estimates from made-up ranges. Sections are simulated",
        "independently. See docs/ASSUMPTIONS.md.",
    ]
    return "\n".join(out)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shelfpace")
    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan", help="people needed per section for one day")
    plan.add_argument("profiles", help="path to a profile JSON file")
    plan.add_argument("--day", required=True, help="which day in the file, e.g. busy")
    plan.add_argument(
        "--deadline",
        action="append",
        metavar="HH:MM",
        help="deadline to plan for; repeat for several (default: from the file)",
    )
    plan.add_argument(
        "--breaks-before-deadline",
        action="store_true",
        help="assume breaks are taken before the deadline",
    )

    sim = sub.add_parser("simulate", help="Monte Carlo: chances and people needed from ranges")
    sim.add_argument("profiles", help="path to a profile JSON file")
    sim.add_argument("--day", required=True, help="which day in the file, e.g. busy")
    sim.add_argument("--deadline", action="append", metavar="HH:MM", help="repeatable")
    sim.add_argument("--runs", type=int, default=10_000, help="simulated mornings (default 10000)")
    sim.add_argument(
        "--confidence",
        type=float,
        default=0.8,
        help="share of mornings that must finish in time (default 0.8)",
    )
    sim.add_argument("--seed", type=int, help="random seed, for repeatable results")
    sim.add_argument("--breaks-before-deadline", action="store_true")

    log = sub.add_parser("log", help="record and view real mornings (stored locally)")
    log.add_argument(
        "--db",
        default=str(morning_log.DEFAULT_DB),
        help=f"database file (default {morning_log.DEFAULT_DB}, ignored by git)",
    )
    log_sub = log.add_subparsers(dest="log_command", required=True)

    add = log_sub.add_parser("add", help="record one section's morning")
    add.add_argument("--section", required=True)
    add.add_argument("--date", type=date.fromisoformat, default=None, help="YYYY-MM-DD (today)")
    add.add_argument("--team", type=int, required=True, help="team size (number only)")
    add.add_argument("--start", default="04:00", help="HH:MM (default 04:00)")
    add.add_argument("--finish", required=True, help="HH:MM")
    add.add_argument("--break", dest="breaks", type=float, default=0, help="total team minutes")
    add.add_argument(
        "--units", nargs="+", default=[], metavar="TYPE=COUNT", help="e.g. cage=16 dolly=2"
    )
    add.add_argument("--notes", default="", help="short note, e.g. 'late lorry'. No names.")
    add.add_argument("--replace", action="store_true", help="overwrite an existing entry")

    lst = log_sub.add_parser("list", help="show logged mornings")
    lst.add_argument("--section")

    exp = log_sub.add_parser("export", help="write all mornings to CSV")
    exp.add_argument("csv", help="output file, or - for the screen")
    exp.add_argument("--section")

    sub.add_parser("hash-password", help="make a password hash for the web app's owner login")

    rm = log_sub.add_parser("delete", help="remove one entry")
    rm.add_argument("--section", required=True)
    rm.add_argument("--date", type=date.fromisoformat, required=True)
    return parser


def _parse_units(pairs: Sequence[str]) -> dict[str, float]:
    units: dict[str, float] = {}
    for pair in pairs:
        unit, sep, count = pair.partition("=")
        if not sep or not unit:
            raise morning_log.LogError(f"units must look like cage=16, got {pair!r}")
        try:
            units[unit] = float(count)
        except ValueError as exc:
            raise morning_log.LogError(f"count for {unit!r} must be a number") from exc
    return units


def hash_password() -> int:
    import getpass

    from werkzeug.security import generate_password_hash

    first = getpass.getpass("New password (12+ characters): ")
    if len(first) < 12:
        print("error: use at least 12 characters", file=sys.stderr)
        return 2
    if getpass.getpass("Again: ") != first:
        print("error: passwords did not match", file=sys.stderr)
        return 2
    print(generate_password_hash(first))
    return 0


def run_log(args) -> None:
    conn = morning_log.connect(args.db)
    try:
        if args.log_command == "add":
            morning = morning_log.Morning(
                date=args.date or date.today(),
                section=args.section,
                team_size=args.team,
                start=parse_clock(args.start),
                finish=parse_clock(args.finish),
                team_break_minutes=args.breaks,
                units=_parse_units(args.units),
                notes=args.notes,
            )
            morning_log.add_morning(conn, morning, replace=args.replace)
            print(
                f"Saved {morning.section} {morning.date}: "
                f"{morning.observed_work_hours:.2f} person-hours worked"
            )
        elif args.log_command == "list":
            mornings = morning_log.list_mornings(conn, section=args.section)
            if not mornings:
                print("No mornings logged yet.")
                return
            rows = [
                [
                    m.date.isoformat(),
                    m.date.strftime("%a"),
                    m.section,
                    str(m.team_size),
                    _fmt_time(m.finish),
                    f"{m.team_break_minutes:g}",
                    f"{m.observed_work_hours:.2f}",
                    " ".join(f"{u}={c:g}" for u, c in m.units.items()),
                ]
                for m in mornings
            ]
            headers = ["Date", "Day", "Section", "Team", "Finish", "Breaks", "Hours", "Units"]
            print("\n".join(_table(headers, rows)))
        elif args.log_command == "export":
            mornings = morning_log.list_mornings(conn, section=args.section)
            if args.csv == "-":
                n = morning_log.export_csv(mornings, sys.stdout)
            else:
                with open(args.csv, "w", newline="", encoding="utf-8") as f:
                    n = morning_log.export_csv(mornings, f)
                print(f"Wrote {n} mornings to {args.csv}")
        elif args.log_command == "delete":
            morning_log.delete_morning(conn, args.date, args.section)
            print(f"Deleted {args.section} {args.date}")
    finally:
        conn.close()


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "log":
            run_log(args)
            return 0
        if args.command == "hash-password":
            return hash_password()
        profiles = load_profiles(args.profiles)
        deadlines = [parse_clock(d) for d in args.deadline] if args.deadline else profiles.deadlines
        if args.command == "plan":
            print(render_plan(profiles, args.day, deadlines, args.breaks_before_deadline))
        else:
            print(
                render_simulation(
                    profiles,
                    args.day,
                    deadlines,
                    runs=args.runs,
                    confidence=args.confidence,
                    seed=args.seed,
                    breaks_before_deadline=args.breaks_before_deadline,
                )
            )
    except (ProfileError, OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0
