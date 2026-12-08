import json
from datetime import time
from pathlib import Path

import pytest

from shelfpace.calculator import LoadItem
from shelfpace.profiles import ProfileError, load_profiles, parse_clock, parse_profiles

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "sections.json"


def minimal(**section_overrides):
    section = {"pace": {"dolly": 2.0}, "team": 1, "days": {"busy": {"dolly": 4}}}
    section.update(section_overrides)
    return {"sections": {"meat": section}}


def test_example_file_loads():
    profiles = load_profiles(EXAMPLE)
    assert set(profiles.sections) == {"chilled", "produce", "meat"}
    assert profiles.start == time(4, 0)
    assert profiles.deadlines == [time(6, 30), time(7, 0), time(8, 0)]
    assert profiles.day_names() == ["busy", "quiet"]


def test_example_file_is_marked_made_up():
    raw = json.loads(EXAMPLE.read_text())
    assert "MADE-UP" in raw["note"]


def test_defaults_for_start_deadline_and_breaks():
    profiles = parse_profiles(minimal())
    assert profiles.start == time(4, 0)
    assert profiles.deadlines == [time(6, 30)]
    assert profiles.sections["meat"].team_break_minutes == 0
    assert profiles.sections["meat"].days["busy"] == [LoadItem("dolly", 4)]


@pytest.mark.parametrize("text, expected", [("04:00", time(4, 0)), ("9:30", time(9, 30))])
def test_parse_clock(text, expected):
    assert parse_clock(text) == expected


@pytest.mark.parametrize("text", ["0400", "25:00", "aa:bb", ""])
def test_parse_clock_rejects_bad_times(text):
    with pytest.raises(ProfileError):
        parse_clock(text)


def test_no_sections_is_an_error():
    with pytest.raises(ProfileError, match="no sections"):
        parse_profiles({"sections": {}})


@pytest.mark.parametrize("missing", ["pace", "team", "days"])
def test_missing_key_is_an_error(missing):
    raw = minimal()
    del raw["sections"]["meat"][missing]
    with pytest.raises(ProfileError, match=missing):
        parse_profiles(raw)


@pytest.mark.parametrize("team", [0, -1, 1.5, True, "2"])
def test_bad_team_size(team):
    with pytest.raises(ProfileError, match="team"):
        parse_profiles(minimal(team=team))


@pytest.mark.parametrize("rate", [0, -1, "fast", None])
def test_bad_pace(rate):
    with pytest.raises(ProfileError, match="pace"):
        parse_profiles(minimal(pace={"dolly": rate}))


def test_negative_break_is_an_error():
    with pytest.raises(ProfileError, match="team_break_minutes"):
        parse_profiles(minimal(team_break_minutes=-5))


def test_unit_without_pace_is_an_error():
    with pytest.raises(ProfileError, match="cage"):
        parse_profiles(minimal(days={"busy": {"cage": 2}}))


def test_invalid_json(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    with pytest.raises(ProfileError, match="not valid JSON"):
        load_profiles(bad)


# --- ranges and pace spread ---------------------------------------------------


def test_range_count_uses_midpoint_for_plan():
    profiles = parse_profiles(minimal(days={"busy": {"dolly": [10, 14]}}))
    meat = profiles.sections["meat"]
    assert meat.days["busy"] == [LoadItem("dolly", 12)]
    assert meat.ranges["busy"] == {"dolly": (10, 14)}


def test_single_count_is_a_zero_width_range():
    meat = parse_profiles(minimal()).sections["meat"]
    assert meat.ranges["busy"] == {"dolly": (4, 4)}
    assert meat.pace_spread == 0


@pytest.mark.parametrize("bad", [[14, 10], [1], [1, 2, 3], [-1, 2], ["a", 2]])
def test_bad_ranges(bad):
    with pytest.raises(ProfileError):
        parse_profiles(minimal(days={"busy": {"dolly": bad}}))


@pytest.mark.parametrize("spread", [-0.1, 1, 1.5, "big", True])
def test_bad_pace_spread(spread):
    with pytest.raises(ProfileError, match="pace_spread"):
        parse_profiles(minimal(pace_spread=spread))


def test_example_file_has_ranges_and_spread():
    profiles = load_profiles(EXAMPLE)
    assert profiles.sections["meat"].ranges["busy"]["dolly"] == (11, 15)
    assert all(0 < s.pace_spread < 1 for s in profiles.sections.values())


def test_overhead_defaults_to_zero_and_loads():
    assert parse_profiles(minimal()).sections["meat"].overhead_hours == 0
    assert parse_profiles(minimal(overhead_hours=2.5)).sections["meat"].overhead_hours == 2.5


@pytest.mark.parametrize("bad", [-1, "lots", True])
def test_bad_overhead(bad):
    with pytest.raises(ProfileError, match="overhead_hours"):
        parse_profiles(minimal(overhead_hours=bad))
