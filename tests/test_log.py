"""Tests for the local morning log. All data here is made up."""

import csv
import io
import sqlite3
from datetime import date, time

import pytest

from shelfpace import log
from shelfpace.log import LogError, Morning


def morning(**overrides):
    values = {
        "date": date(2030, 1, 5),
        "section": "meat",
        "team_size": 1,
        "start": time(4, 0),
        "finish": time(10, 0),
        "team_break_minutes": 15,
        "units": {"dolly": 9},
        "notes": "",
    }
    values.update(overrides)
    return Morning(**values)


@pytest.fixture
def conn(tmp_path):
    c = log.connect(tmp_path / "private" / "test.db")
    yield c
    c.close()


# --- Morning validation and derived values ------------------------------------


def test_observed_work_hours():
    # 3 people x 6 h - 45 min of breaks = 17.25 person-hours
    m = morning(team_size=3, team_break_minutes=45)
    assert m.elapsed_hours == pytest.approx(6.0)
    assert m.observed_work_hours == pytest.approx(17.25)


@pytest.mark.parametrize(
    "overrides",
    [
        {"section": " "},
        {"team_size": 0},
        {"team_size": True},
        {"team_break_minutes": -1},
        {"finish": time(4, 0)},
        {"finish": time(3, 0)},
        {"finish": time(4, 30), "team_break_minutes": 30},
        {"units": {"dolly": -1}},
        {"units": {"": 2}},
    ],
)
def test_invalid_mornings_are_rejected(overrides):
    with pytest.raises(LogError):
        morning(**overrides)


# --- database ---------------------------------------------------------------


def test_connect_creates_folder_and_schema(tmp_path):
    path = tmp_path / "a" / "b" / "log.db"
    c = log.connect(path)
    assert path.exists()
    assert c.execute("PRAGMA user_version").fetchone()[0] == log.SCHEMA_VERSION
    c.close()


def test_connect_refuses_newer_schema(tmp_path):
    path = tmp_path / "log.db"
    raw = sqlite3.connect(path)
    raw.execute("PRAGMA user_version = 99")
    raw.close()
    with pytest.raises(LogError, match="newer"):
        log.connect(path)


def test_round_trip(conn):
    m = morning(units={"dolly": 9, "box": 2.5}, notes="made-up")
    log.add_morning(conn, m)
    assert log.list_mornings(conn) == [m]


def test_data_survives_reconnect(tmp_path):
    path = tmp_path / "log.db"
    c = log.connect(path)
    log.add_morning(c, morning())
    c.close()
    c = log.connect(path)
    assert len(log.list_mornings(c)) == 1
    c.close()


def test_duplicate_date_and_section_is_refused(conn):
    log.add_morning(conn, morning())
    with pytest.raises(LogError, match="already has an entry"):
        log.add_morning(conn, morning(finish=time(11, 0)))


def test_replace_overwrites_including_units(conn):
    log.add_morning(conn, morning(units={"dolly": 9, "box": 1}))
    log.add_morning(conn, morning(finish=time(11, 0), units={"dolly": 12}), replace=True)
    [saved] = log.list_mornings(conn)
    assert saved.finish == time(11, 0)
    assert saved.units == {"dolly": 12}
    orphans = conn.execute(
        "SELECT COUNT(*) FROM morning_units WHERE morning_id NOT IN (SELECT id FROM mornings)"
    ).fetchone()[0]
    assert orphans == 0


def test_same_date_different_sections_allowed(conn):
    log.add_morning(conn, morning(section="meat"))
    log.add_morning(conn, morning(section="chilled", team_size=3, units={"cage": 15}))
    assert len(log.list_mornings(conn)) == 2


def test_list_is_sorted_and_filterable(conn):
    log.add_morning(conn, morning(date=date(2030, 1, 6)))
    log.add_morning(conn, morning(date=date(2030, 1, 5)))
    log.add_morning(conn, morning(date=date(2030, 1, 5), section="chilled", team_size=3))
    assert [m.date.day for m in log.list_mornings(conn)] == [5, 5, 6]
    assert len(log.list_mornings(conn, section="meat")) == 2
    assert len(log.list_mornings(conn, since=date(2030, 1, 6))) == 1


def test_delete(conn):
    log.add_morning(conn, morning())
    log.delete_morning(conn, date(2030, 1, 5), "meat")
    assert log.list_mornings(conn) == []
    with pytest.raises(LogError, match="no entry"):
        log.delete_morning(conn, date(2030, 1, 5), "meat")


def test_schema_has_no_person_columns(conn):
    """Data policy: team level only. Guard against someone adding name columns."""
    columns = {
        row[1].lower()
        for table in ("mornings", "morning_units")
        for row in conn.execute(f"PRAGMA table_info({table})")
    }
    for banned in ("name", "colleague", "employee", "staff_id", "person"):
        assert not any(banned in c for c in columns)


# --- CSV export ---------------------------------------------------------------


def test_export_csv_is_wide_and_fills_missing_units_with_zero():
    mornings = [
        morning(units={"dolly": 9}),
        morning(section="chilled", team_size=3, units={"cage": 15}),
    ]
    buf = io.StringIO()
    assert log.export_csv(mornings, buf) == 2
    rows = list(csv.DictReader(io.StringIO(buf.getvalue())))
    assert rows[0]["units_dolly"] == "9" and rows[0]["units_cage"] == "0"
    assert rows[1]["units_cage"] == "15"
    assert rows[0]["weekday"] == "Sat"
    assert rows[0]["observed_work_hours"] == "5.75"


def test_export_empty_writes_header_only():
    buf = io.StringIO()
    assert log.export_csv([], buf) == 0
    assert buf.getvalue().startswith("date,weekday,section")
