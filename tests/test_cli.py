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


# --- log ----------------------------------------------------------------------


def log_cmd(capsys, db, *args):
    code = main(["log", "--db", str(db), *args])
    out, err = capsys.readouterr()
    return code, out, err


ADD = ["add", "--section", "meat", "--date", "2030-01-05", "--team", "1", "--finish", "10:00"]


def test_log_add_list_export_delete(capsys, tmp_path):
    db = tmp_path / "log.db"
    code, out, _ = log_cmd(capsys, db, *ADD, "--break", "15", "--units", "dolly=9")
    assert code == 0 and "5.75 person-hours" in out

    code, out, _ = log_cmd(capsys, db, "list")
    assert code == 0 and "dolly=9" in out and "Sat" in out

    csv_path = tmp_path / "out.csv"
    code, out, _ = log_cmd(capsys, db, "export", str(csv_path))
    assert code == 0 and "Wrote 1" in out
    assert csv_path.read_text().startswith("date,weekday")

    code, _, _ = log_cmd(capsys, db, "delete", "--section", "meat", "--date", "2030-01-05")
    assert code == 0
    _, out, _ = log_cmd(capsys, db, "list")
    assert "No mornings" in out


def test_log_duplicate_then_replace(capsys, tmp_path):
    db = tmp_path / "log.db"
    log_cmd(capsys, db, *ADD, "--units", "dolly=9")
    code, _, err = log_cmd(capsys, db, *ADD, "--units", "dolly=10")
    assert code == 2 and "already has an entry" in err
    code, _, _ = log_cmd(capsys, db, *ADD, "--units", "dolly=10", "--replace")
    assert code == 0


def test_log_export_to_screen(capsys, tmp_path):
    db = tmp_path / "log.db"
    log_cmd(capsys, db, *ADD, "--units", "dolly=9")
    code, out, _ = log_cmd(capsys, db, "export", "-")
    assert code == 0 and out.splitlines()[1].startswith("2030-01-05,Sat,meat")


def test_log_bad_units_are_clean_errors(capsys, tmp_path):
    db = tmp_path / "log.db"
    for bad in ("dolly", "dolly=lots", "=3"):
        code, _, err = log_cmd(capsys, db, *ADD, "--units", bad)
        assert code == 2 and err.startswith("error:")


def test_log_finish_before_start_is_clean_error(capsys, tmp_path):
    code, _, err = log_cmd(capsys, tmp_path / "log.db", *ADD[:-1], "03:00")
    assert code == 2 and "after start" in err


def test_default_db_folder_is_git_ignored():
    gitignore = (Path(__file__).resolve().parent.parent / ".gitignore").read_text()
    assert "data/private/" in gitignore and "*.db" in gitignore


# --- hash-password --------------------------------------------------------------


def test_hash_password_prints_a_checkable_hash(capsys, monkeypatch):
    from werkzeug.security import check_password_hash

    monkeypatch.setattr("getpass.getpass", lambda prompt="": "correct horse battery")
    assert main(["hash-password"]) == 0
    printed = capsys.readouterr().out.strip()
    assert check_password_hash(printed, "correct horse battery")


def test_hash_password_rejects_short(capsys, monkeypatch):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "short")
    assert main(["hash-password"]) == 2
    assert "12 characters" in capsys.readouterr().err


def test_hash_password_rejects_mismatch(capsys, monkeypatch):
    answers = iter(["correct horse battery", "something else entirely"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert main(["hash-password"]) == 2
    assert "did not match" in capsys.readouterr().err
