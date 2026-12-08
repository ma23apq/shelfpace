from datetime import time

import pytest

from shelfpace.calculator import (
    LoadItem,
    available_hours,
    finish_time,
    people_needed,
    plan_section,
    required_pace_factor,
    workload_hours,
)

# Made-up example numbers, not real store data.
PACE = {"dolly": 2.0, "cage": 1.5, "pallet": 0.5}


# --- workload_hours -------------------------------------------------------


def test_workload_single_type():
    assert workload_hours([LoadItem("dolly", 10)], PACE) == pytest.approx(5.0)


def test_workload_mixed_types_add_up():
    items = [LoadItem("dolly", 4), LoadItem("cage", 3), LoadItem("pallet", 1)]
    # 4/2 + 3/1.5 + 1/0.5 = 2 + 2 + 2
    assert workload_hours(items, PACE) == pytest.approx(6.0)


def test_workload_empty_delivery_is_zero():
    assert workload_hours([], PACE) == 0


def test_workload_unknown_type_raises():
    with pytest.raises(KeyError, match="trolley"):
        workload_hours([LoadItem("trolley", 1)], PACE)


@pytest.mark.parametrize("bad_pace", [0, -1])
def test_workload_rejects_non_positive_pace(bad_pace):
    with pytest.raises(ValueError):
        workload_hours([LoadItem("dolly", 1)], {"dolly": bad_pace})


def test_load_item_rejects_negative_count():
    with pytest.raises(ValueError):
        LoadItem("dolly", -1)


def test_load_item_rejects_empty_type():
    with pytest.raises(ValueError):
        LoadItem("", 1)


# --- available_hours ------------------------------------------------------


def test_available_hours_simple():
    assert available_hours(time(4, 0), time(6, 30)) == pytest.approx(2.5)


def test_available_hours_minus_break():
    assert available_hours(time(4, 0), time(6, 30), break_minutes=15) == pytest.approx(2.25)


def test_available_hours_deadline_before_start_raises():
    with pytest.raises(ValueError):
        available_hours(time(6, 30), time(4, 0))


def test_available_hours_break_too_long_raises():
    with pytest.raises(ValueError):
        available_hours(time(4, 0), time(4, 30), break_minutes=30)


# --- people_needed --------------------------------------------------------


@pytest.mark.parametrize(
    "work, hours, expected",
    [
        (5.0, 2.5, 2),  # exact
        (5.1, 2.5, 3),  # just over rounds up
        (0.0, 2.5, 0),  # nothing to do
        (0.1, 2.5, 1),  # tiny job still needs someone
    ],
)
def test_people_needed_rounds_up(work, hours, expected):
    assert people_needed(work, hours) == expected


def test_people_needed_ignores_float_noise():
    # 0.1 * 3 / 0.1 is 3.0000000000000004 in floating point
    assert people_needed(0.1 * 3, 0.1) == 3


def test_people_needed_rejects_zero_hours():
    with pytest.raises(ValueError):
        people_needed(1, 0)


# --- finish_time ----------------------------------------------------------


def test_finish_time_one_person():
    assert finish_time(time(4, 0), workload=7, people=1) == time(11, 0)


def test_finish_time_more_people_finish_sooner():
    assert finish_time(time(4, 0), workload=7, people=2) == time(7, 30)


def test_finish_time_includes_break():
    assert finish_time(time(4, 0), workload=2, people=1, team_break_minutes=15) == time(6, 15)


def test_finish_time_team_break_is_shared():
    # 2 people, 4 h of work, 15 + 45 = 60 break minutes -> (4 + 1) / 2 = 2.5 h
    assert finish_time(time(4, 0), workload=4, people=2, team_break_minutes=60) == time(6, 30)


def test_finish_time_rejects_negative_break():
    with pytest.raises(ValueError):
        finish_time(time(4, 0), workload=1, people=1, team_break_minutes=-5)


def test_finish_time_rejects_zero_people():
    with pytest.raises(ValueError):
        finish_time(time(4, 0), workload=1, people=0)


def test_finish_time_rejects_past_midnight():
    with pytest.raises(ValueError):
        finish_time(time(4, 0), workload=30, people=1)


# --- required_pace_factor -------------------------------------------------


def test_pace_factor_exactly_enough():
    assert required_pace_factor(5, people=2, hours=2.5) == pytest.approx(1.0)


def test_pace_factor_understaffed():
    # 1 person, 7 hours of work, 2.5 hours available -> 2.8x usual pace
    assert required_pace_factor(7, people=1, hours=2.5) == pytest.approx(2.8)


# --- plan_section (integration) -------------------------------------------


def test_plan_section_worked_example():
    """Made-up 'busy day' section: 1 person, work takes ~7 h, opens 6:30."""
    plan = plan_section(
        items=[LoadItem("dolly", 14)],
        pace=PACE,
        start=time(4, 0),
        deadline=time(6, 30),
        current_team=1,
    )
    assert plan.workload_hours == pytest.approx(7.0)
    assert plan.available_hours == pytest.approx(2.5)
    assert plan.people_needed == 3
    assert plan.finish_with_current_team == time(11, 0)
    assert plan.pace_factor_with_current_team == pytest.approx(2.8)


def test_plan_section_breaks_after_deadline_do_not_reduce_time():
    plan = plan_section(
        items=[LoadItem("dolly", 10)],
        pace=PACE,
        start=time(4, 0),
        deadline=time(6, 30),
        current_team=2,
        team_break_minutes=30,
    )
    assert plan.available_hours == pytest.approx(2.5)
    assert plan.people_needed == 2
    # (5 h work + 0.5 h breaks) / 2 people = 2.75 h -> 06:45
    assert plan.finish_with_current_team == time(6, 45)


def test_plan_section_breaks_before_deadline_reduce_time():
    plan = plan_section(
        items=[LoadItem("dolly", 10)],
        pace=PACE,
        start=time(4, 0),
        deadline=time(6, 30),
        current_team=2,
        team_break_minutes=30,
        breaks_before_deadline=True,
    )
    # 15 min average per person -> 2.25 h each; 5 / 2.25 = 2.2 -> 3 people
    assert plan.available_hours == pytest.approx(2.25)
    assert plan.people_needed == 3


def test_plan_section_rejects_empty_team():
    with pytest.raises(ValueError):
        plan_section([LoadItem("dolly", 1)], PACE, time(4, 0), time(6, 30), current_team=0)


# --- fixed overhead -------------------------------------------------------


def test_overhead_is_added_to_workload():
    assert workload_hours([LoadItem("dolly", 10)], PACE, overhead_hours=2) == pytest.approx(7.0)


def test_overhead_alone_is_work():
    assert workload_hours([], PACE, overhead_hours=1.5) == pytest.approx(1.5)


def test_overhead_rejects_negative():
    with pytest.raises(ValueError):
        workload_hours([], PACE, overhead_hours=-1)


def test_overhead_matters_more_on_small_deliveries():
    """Same overhead, small vs big delivery: overhead is a bigger share when quiet."""
    quiet = workload_hours([LoadItem("dolly", 4)], PACE, overhead_hours=2)
    busy = workload_hours([LoadItem("dolly", 12)], PACE, overhead_hours=2)
    assert 2 / quiet > 2 / busy


def test_plan_section_with_overhead():
    plan = plan_section(
        items=[LoadItem("dolly", 6)],
        pace=PACE,
        start=time(4, 0),
        deadline=time(6, 30),
        current_team=1,
        overhead_hours=2,
    )
    # 2 h overhead + 3 h shelving = 5 h; 5 / 2.5 = 2 people; 1 person done 09:00
    assert plan.workload_hours == pytest.approx(5.0)
    assert plan.people_needed == 2
    assert plan.finish_with_current_team == time(9, 0)
