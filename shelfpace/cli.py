"""Command line: ``python -m shelfpace plan examples/sections.json --day busy``."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from shelfpace.calculator import plan_section
from shelfpace.profiles import ProfileError, Profiles, load_profiles, parse_clock


def _fmt_time(t) -> str:
    return t.strftime("%H:%M")


def render_plan(
    profiles: Profiles, day: str, deadlines: Sequence, breaks_before_deadline: bool = False
) -> str:
    sections = [s for s in profiles.sections.values() if day in s.days]
    if not sections:
        raise ProfileError(
            f"no section has a day called {day!r}; choose from {profiles.day_names()}"
        )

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

    widths = [max(len(r[i]) for r in [headers, *rows]) for i in range(len(headers))]

    def line(cells: list[str]) -> str:
        return "  ".join(c.ljust(w) for c, w in zip(cells, widths, strict=True)).rstrip()

    out = [
        f"Day: {day}   Start: {_fmt_time(profiles.start)}",
        line(headers),
        line(["-" * w for w in widths]),
        *[line(r) for r in rows],
        "",
        "Team-level estimates only. 'Need by' assumes extra people speed things up",
        "in proportion, which is optimistic. See docs/ASSUMPTIONS.md.",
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
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        profiles = load_profiles(args.profiles)
        deadlines = [parse_clock(d) for d in args.deadline] if args.deadline else profiles.deadlines
        print(render_plan(profiles, args.day, deadlines, args.breaks_before_deadline))
    except (ProfileError, OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0
