from pathlib import Path

from shelfpace.cli import main

EXAMPLE = str(Path(__file__).resolve().parent.parent / "examples" / "sections.json")


def run(capsys, *args):
    code = main(["plan", EXAMPLE, *args])
    out, err = capsys.readouterr()
    return code, out, err


def row(out, name):
    return next(line.split() for line in out.splitlines() if line.startswith(name))


def test_busy_day_table(capsys):
    code, out, _ = run(capsys, "--day", "busy")
    assert code == 0
    assert "Need by 06:30" in out and "Need by 08:00" in out
    # meat: 2 h overhead + 13 dollies / 2.5 = 7.2 h; 1 person + 20 min break -> 11:32
    assert row(out, "meat") == ["meat", "7.2", "1", "11:32", "3", "3", "2"]
    assert row(out, "TOTAL")[1:] == ["43.2", "6", "12:15", "19", "16", "12"]


def test_quiet_day_needs_fewer_people(capsys):
    _, busy, _ = run(capsys, "--day", "busy")
    _, quiet, _ = run(capsys, "--day", "quiet")
    assert int(row(quiet, "TOTAL")[4]) < int(row(busy, "TOTAL")[4])


def test_custom_deadline(capsys):
    code, out, _ = run(capsys, "--day", "busy", "--deadline", "09:30")
    assert code == 0
    assert "Need by 09:30" in out
    assert "Need by 06:30" not in out


def test_breaks_before_deadline_never_needs_fewer_people(capsys):
    _, normal, _ = run(capsys, "--day", "busy")
    _, early, _ = run(capsys, "--day", "busy", "--breaks-before-deadline")
    assert int(row(early, "TOTAL")[4]) >= int(row(normal, "TOTAL")[4])


def test_unknown_day_is_a_clean_error(capsys):
    code, out, err = run(capsys, "--day", "sunday")
    assert code == 2
    assert out == ""
    assert "sunday" in err and "busy" in err


def test_missing_file_is_a_clean_error(capsys):
    code = main(["plan", "does-not-exist.json", "--day", "busy"])
    _, err = capsys.readouterr()
    assert code == 2
    assert err.startswith("error:")


# --- simulate -----------------------------------------------------------------


def sim(capsys, *args):
    code = main(["simulate", EXAMPLE, "--runs", "2000", "--seed", "1", *args])
    out, err = capsys.readouterr()
    return code, out, err


def test_simulate_busy_day(capsys):
    code, out, _ = sim(capsys, "--day", "busy")
    assert code == 0
    assert "Finish P90" in out
    assert "Chance the usual team" in out
    total = row(out, "TOTAL")
    # needing more people for an earlier deadline
    assert int(total[5]) >= int(total[6]) >= int(total[7])


def test_simulate_is_repeatable_with_seed(capsys):
    _, first, _ = sim(capsys, "--day", "quiet")
    _, second, _ = sim(capsys, "--day", "quiet")
    assert first == second


def test_simulate_needs_at_least_the_plain_plan_at_high_confidence(capsys):
    _, plan_out, _ = run(capsys, "--day", "busy")
    _, sim_out, _ = sim(capsys, "--day", "busy", "--confidence", "0.95")
    assert int(row(sim_out, "TOTAL")[5]) >= int(row(plan_out, "TOTAL")[4])


def test_simulate_quiet_day_has_some_chance(capsys):
    _, out, _ = sim(capsys, "--day", "quiet")
    chances = [line.split() for line in out.splitlines() if line.startswith("chilled")][-1]
    assert chances[-1] != "0%"


def test_simulate_bad_confidence_is_a_clean_error(capsys):
    code, _, err = sim(capsys, "--day", "busy", "--confidence", "2")
    assert code == 2
    assert "confidence" in err
