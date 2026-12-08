"""Tests for the Flask app. All data here is made up."""

import re

import pytest
from werkzeug.security import generate_password_hash

from shelfpace import log as morning_log
from shelfpace.web import MAX_LOGIN_FAILURES, create_app

PASSWORD = "correct horse battery"


@pytest.fixture
def app(tmp_path):
    return create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "test",
            "PASSWORD_HASH": generate_password_hash(PASSWORD),
            "DB_PATH": str(tmp_path / "private" / "test.db"),
        }
    )


@pytest.fixture
def client(app):
    return app.test_client()


def token(client, path="/login"):
    html = client.get(path).get_data(as_text=True)
    return re.search(r'name="csrf" value="([0-9a-f]+)"', html).group(1)


def login(client, password=PASSWORD):
    return client.post("/login", data={"csrf": token(client), "password": password})


def entry(**overrides):
    data = {
        "section": "meat",
        "date": "2030-01-05",
        "team": "1",
        "start": "04:00",
        "finish": "10:00",
        "breaks": "15",
        "units__meat__dolly": "9",
    }
    data.update(overrides)
    return data


def post_entry(client, **overrides):
    data = entry(**overrides)
    data["csrf"] = token(client, "/log")
    return client.post("/log", data=data, follow_redirects=True)


# --- public demo ------------------------------------------------------------


def test_home_says_data_is_made_up(client):
    html = client.get("/").get_data(as_text=True)
    assert "made-up example data" in html
    assert "not affiliated with any retailer" in html


def test_plan_page_shows_table(client):
    html = client.get("/plan?day=busy").get_data(as_text=True)
    assert "Need by 06:30" in html
    assert "TOTAL" in html and ">19<" in html


def test_plan_custom_deadline(client):
    html = client.get("/plan?day=quiet&deadline=09:30").get_data(as_text=True)
    assert "Need by 09:30" in html and "Need by 06:30" not in html


def test_plan_unknown_day_shows_error_not_crash(client):
    r = client.get("/plan?day=sunday")
    assert r.status_code == 200
    assert "no section has a day called" in r.get_data(as_text=True)


def test_plan_bad_deadline_shows_error(client):
    r = client.get("/plan?day=busy&deadline=99:99")
    assert r.status_code == 200
    assert "expected a time" in r.get_data(as_text=True)


def test_simulate_page_is_repeatable(client):
    first = client.get("/simulate?day=quiet").get_data(as_text=True)
    second = client.get("/simulate?day=quiet").get_data(as_text=True)
    assert "Chance the usual team has finished by" in first
    assert first == second


def test_simulate_rejects_silly_confidence(client):
    html = client.get("/simulate?day=quiet&confidence=0.1").get_data(as_text=True)
    assert "confidence must be between" in html


def test_security_headers(client):
    r = client.get("/")
    assert r.headers["X-Frame-Options"] == "DENY"
    assert r.headers["X-Content-Type-Options"] == "nosniff"


# --- login ----------------------------------------------------------------------


def test_log_requires_login(client):
    r = client.get("/log")
    assert r.status_code == 302 and "/login" in r.headers["Location"]
    assert client.get("/log/export.csv").status_code == 302


def test_wrong_password(client):
    r = login(client, "nope")
    assert "Wrong password" in r.get_data(as_text=True)
    assert client.get("/log").status_code == 302


def test_right_password_then_logout(client):
    r = login(client)
    assert r.status_code == 302 and r.headers["Location"].endswith("/log")
    assert client.get("/log").status_code == 200
    client.post("/logout", data={"csrf": token(client, "/log")})
    assert client.get("/log").status_code == 302


def test_login_next_only_goes_to_log_pages(client):
    data = {"csrf": token(client), "password": PASSWORD}
    r = client.post("/login?next=https://evil.example", data=data)
    assert r.headers["Location"].endswith("/log")


def test_lockout_after_repeated_failures(client):
    for _ in range(MAX_LOGIN_FAILURES):
        login(client, "nope")
    r = login(client)  # right password, but locked out
    assert "Too many attempts" in r.get_data(as_text=True)
    assert client.get("/log").status_code == 302


def test_login_page_when_not_configured(tmp_path):
    app = create_app({"TESTING": True, "PASSWORD_HASH": "", "DB_PATH": str(tmp_path / "x.db")})
    html = app.test_client().get("/login").get_data(as_text=True)
    assert "not set up" in html


def test_post_without_csrf_is_rejected(client):
    assert client.post("/login", data={"password": PASSWORD}).status_code == 400


def test_post_with_wrong_csrf_is_rejected(client):
    token(client)
    r = client.post("/login", data={"csrf": "0" * 32, "password": PASSWORD})
    assert r.status_code == 400


# --- private log ----------------------------------------------------------------


def test_add_entry_saves_to_database(app, client):
    login(client)
    html = post_entry(client).get_data(as_text=True)
    assert "5.75 person-hours" in html
    conn = morning_log.connect(app.config["DB_PATH"])
    [saved] = morning_log.list_mornings(conn)
    conn.close()
    assert saved.units == {"dolly": 9}
    assert saved.team_size == 1


def test_only_chosen_sections_units_are_saved(app, client):
    login(client)
    post_entry(client, units__chilled__cage="99")
    conn = morning_log.connect(app.config["DB_PATH"])
    [saved] = morning_log.list_mornings(conn)
    conn.close()
    assert saved.units == {"dolly": 9}


def test_form_remembers_last_section(client):
    login(client)
    post_entry(client, section="meat")
    html = client.get("/log").get_data(as_text=True)
    assert '<option value="meat" selected>' in html


def test_duplicate_shows_error_and_keeps_input(client):
    login(client)
    post_entry(client)
    html = post_entry(client, notes="second try").get_data(as_text=True)
    assert "already has an entry" in html
    assert 'value="second try"' in html


def test_replace(app, client):
    login(client)
    post_entry(client)
    post_entry(client, finish="11:00", replace="1")
    conn = morning_log.connect(app.config["DB_PATH"])
    [saved] = morning_log.list_mornings(conn)
    conn.close()
    assert saved.finish.hour == 11


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"section": ""}, "choose a section"),
        ({"section": "bakery"}, "choose a section"),
        ({"finish": "03:00"}, "after start"),
        ({"team": "0"}, "team size"),
        ({"date": "not-a-date"}, "Invalid isoformat"),
        ({"units__meat__dolly": "lots"}, "must be a number"),
    ],
)
def test_bad_entries_show_errors(client, overrides, message):
    login(client)
    html = post_entry(client, **overrides).get_data(as_text=True)
    assert message in html


def test_notes_are_trimmed_to_200_characters(app, client):
    login(client)
    post_entry(client, notes="x" * 500)
    conn = morning_log.connect(app.config["DB_PATH"])
    [saved] = morning_log.list_mornings(conn)
    conn.close()
    assert len(saved.notes) == 200


def test_delete_entry(client):
    login(client)
    post_entry(client)
    data = {"csrf": token(client, "/log"), "date": "2030-01-05", "section": "meat"}
    html = client.post("/log/delete", data=data, follow_redirects=True).get_data(as_text=True)
    assert "Entry deleted" in html and "Nothing logged yet" in html


def test_export_csv(client):
    login(client)
    post_entry(client)
    r = client.get("/log/export.csv")
    assert r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    assert r.get_data(as_text=True).splitlines()[1].startswith("2030-01-05,Sat,meat")


def test_log_page_escapes_notes(client):
    login(client)
    post_entry(client, notes="<script>alert(1)</script>")
    html = client.get("/log").get_data(as_text=True)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
