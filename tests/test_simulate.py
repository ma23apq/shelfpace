import random

import pytest

from shelfpace.calculator import LoadItem, workload_hours
from shelfpace.simulate import (
    chance_of_finishing,
    people_for_confidence,
    percentile,
    simulate_section,
)

PACE = {"dolly": 2.0, "cage": 1.0}


def sim(ranges, spread=0.0, team=1, breaks=0, runs=2000, seed=7):
    return simulate_section(
        "test",
        ranges,
        PACE,
        team=team,
        team_break_minutes=breaks,
        pace_spread=spread,
        runs=runs,
        rng=random.Random(seed),
    )


# --- no uncertainty matches the plain calculator ----------------------------


def test_fixed_counts_and_no_spread_match_calculator():
    result = sim({"dolly": (10, 10), "cage": (3, 3)}, runs=50)
    expected = workload_hours([LoadItem("dolly", 10), LoadItem("cage", 3)], PACE)
    assert all(w == pytest.approx(expected) for w in result.work)


def test_finish_includes_breaks_shared_across_team():
    result = sim({"dolly": (8, 8)}, team=2, breaks=30, runs=5)
    # 4 h work / 2 people + 15 min each
    assert result.finish[0] == pytest.approx(2.25)
    assert result.break_hours_per_person == pytest.approx(0.25)


# --- sampling ---------------------------------------------------------------


def test_same_seed_gives_same_results():
    assert sim({"dolly": (10, 14)}, spread=0.2).work == sim({"dolly": (10, 14)}, spread=0.2).work


def test_different_seed_gives_different_results():
    a = sim({"dolly": (10, 14)}, spread=0.2, seed=1).work
    b = sim({"dolly": (10, 14)}, spread=0.2, seed=2).work
    assert a != b


def test_whole_number_ranges_draw_whole_numbers():
    result = sim({"dolly": (10, 14)}, runs=500)
    # pace 2.0, so work * 2 is the dolly count
    counts = {round(w * 2, 9) for w in result.work}
    assert counts == {10, 11, 12, 13, 14}


def test_work_stays_inside_bounds():
    spread = 0.2
    result = sim({"dolly": (10, 14)}, spread=spread)
    low = 10 / 2.0 / (1 + spread)
    high = 14 / 2.0 / (1 - spread)
    assert all(low - 1e-9 <= w <= high + 1e-9 for w in result.work)


def test_median_is_near_the_middle():
    result = sim({"dolly": (10, 14)}, spread=0.1, runs=5000)
    assert percentile(result.work, 0.5) == pytest.approx(6.0, rel=0.05)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"runs": 0},
        {"team": 0},
        {"pace_spread": 1.0},
        {"pace_spread": -0.1},
        {"team_break_minutes": -1},
    ],
)
def test_simulate_rejects_bad_settings(kwargs):
    args = {"name": "x", "ranges": {"dolly": (1, 2)}, "pace": PACE, "team": 1}
    args.update(kwargs)
    with pytest.raises(ValueError):
        simulate_section(**args)


def test_simulate_rejects_unknown_unit():
    with pytest.raises(KeyError):
        simulate_section("x", {"pallet": (1, 2)}, PACE, team=1)


# --- percentile -------------------------------------------------------------


@pytest.mark.parametrize("p, expected", [(0, 1), (0.1, 1), (0.5, 5), (0.9, 9), (1, 10)])
def test_percentile_nearest_rank(p, expected):
    assert percentile(list(range(10, 0, -1)), p) == expected


def test_percentile_rejects_empty_and_bad_p():
    with pytest.raises(ValueError):
        percentile([], 0.5)
    with pytest.raises(ValueError):
        percentile([1], 1.5)


# --- chance and people ------------------------------------------------------


def test_chance_of_finishing_counts_share():
    work = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10]
    assert chance_of_finishing(work, people=2, hours=2.5) == pytest.approx(0.5)


def test_more_people_never_lowers_the_chance():
    result = sim({"dolly": (10, 14)}, spread=0.2)
    chances = [chance_of_finishing(result.work, k, 2.5) for k in range(1, 6)]
    assert chances == sorted(chances)
    assert chances[-1] == 1.0


def test_people_for_confidence_rises_with_confidence():
    result = sim({"dolly": (10, 14)}, spread=0.2)
    needs = [people_for_confidence(result.work, 2.5, c) for c in (0.5, 0.8, 0.95)]
    assert needs == sorted(needs)


def test_people_for_confidence_achieves_the_confidence():
    result = sim({"dolly": (10, 14)}, spread=0.2)
    k = people_for_confidence(result.work, 2.5, 0.8)
    assert chance_of_finishing(result.work, k, 2.5) >= 0.8
    if k > 1:
        assert chance_of_finishing(result.work, k - 1, 2.5) < 0.8


@pytest.mark.parametrize("confidence", [0, 1.1])
def test_people_for_confidence_rejects_bad_confidence(confidence):
    with pytest.raises(ValueError):
        people_for_confidence([1.0], 2.5, confidence)


# --- fixed overhead -----------------------------------------------------------


def test_overhead_added_to_every_run_unscaled():
    with_overhead = simulate_section(
        "x",
        {"dolly": (10, 14)},
        PACE,
        team=1,
        pace_spread=0.2,
        runs=500,
        rng=random.Random(3),
        overhead_hours=2,
    )
    without = simulate_section(
        "x",
        {"dolly": (10, 14)},
        PACE,
        team=1,
        pace_spread=0.2,
        runs=500,
        rng=random.Random(3),
    )
    assert all(
        a == pytest.approx(b + 2) for a, b in zip(with_overhead.work, without.work, strict=True)
    )


def test_simulate_rejects_negative_overhead():
    with pytest.raises(ValueError):
        simulate_section("x", {"dolly": (1, 2)}, PACE, team=1, overhead_hours=-1)
