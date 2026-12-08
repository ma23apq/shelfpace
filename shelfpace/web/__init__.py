"""Flask web app.

Two parts:

* **Public demo** (``/``, ``/plan``, ``/simulate``): runs on the made-up
  example profiles, so anyone can try it.
* **Private log** (``/log``): password-protected, for the owner to record
  real mornings from a phone. Real data lives only in the server's SQLite
  file, never in the repository.

Configuration comes from environment variables (see docs/DEPLOY.md):

    SHELFPACE_SECRET_KEY     random string used to sign session cookies
    SHELFPACE_PASSWORD_HASH  from ``python -m shelfpace hash-password``
    SHELFPACE_DB             path to the log database (keep outside the repo)
    SHELFPACE_PROFILES       profile JSON for the demo (default: examples/)
    SHELFPACE_HTTPS          set to 1 when served over HTTPS
"""

from __future__ import annotations

import os
import secrets
import time as _time
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

from flask import (
    Flask,
    Response,
    abort,
    flash,
    g,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash

from shelfpace import __version__
from shelfpace import log as morning_log
from shelfpace.cli import plan_table, simulation_tables
from shelfpace.profiles import ProfileError, load_profiles, parse_clock

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "sections.json"
DEMO_RUNS = 3000
MAX_LOGIN_FAILURES = 5
LOCKOUT_SECONDS = 15 * 60


def create_app(test_config: dict | None = None) -> Flask:
    app = Flask(__name__)
    secret = os.environ.get("SHELFPACE_SECRET_KEY")
    app.config.update(
        SECRET_KEY=secret or secrets.token_hex(32),
        PASSWORD_HASH=os.environ.get("SHELFPACE_PASSWORD_HASH", ""),
        DB_PATH=os.environ.get("SHELFPACE_DB", str(morning_log.DEFAULT_DB)),
        PROFILES_PATH=os.environ.get("SHELFPACE_PROFILES", str(EXAMPLES)),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("SHELFPACE_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
    )
    if test_config:
        app.config.update(test_config)
    if not secret and not app.testing:
        app.logger.warning("SHELFPACE_SECRET_KEY not set: sessions reset on every restart")

    profiles = load_profiles(app.config["PROFILES_PATH"])
    login_failures: dict[str, list[float]] = {}

    # --- helpers ------------------------------------------------------------

    def csrf_token() -> str:
        if "csrf" not in session:
            session["csrf"] = secrets.token_hex(16)
        return session["csrf"]

    @app.context_processor
    def inject():
        return {
            "csrf_token": csrf_token,
            "logged_in": session.get("owner", False),
            "version": __version__,
        }

    @app.before_request
    def check_csrf():
        if request.method == "POST":
            sent = request.form.get("csrf", "")
            if not sent or not secrets.compare_digest(sent, session.get("csrf", "")):
                abort(400, "Form expired. Go back, reload the page and try again.")

    @app.after_request
    def security_headers(response: Response) -> Response:
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    def get_db():
        if "db" not in g:
            g.db = morning_log.connect(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def owner_required(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("owner"):
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)

        return wrapped

    def read_deadlines() -> list:
        raw = [d for d in request.args.getlist("deadline") if d]
        return [parse_clock(d) for d in raw] if raw else profiles.deadlines

    # --- public demo ----------------------------------------------------------

    @app.get("/")
    def home():
        return render_template("home.html", sections=profiles.sections)

    @app.get("/plan")
    def plan():
        day = request.args.get("day", profiles.day_names()[0])
        bbd = request.args.get("breaks_before_deadline") == "1"
        error = table = None
        try:
            deadlines = read_deadlines()
            table = plan_table(profiles, day, deadlines, bbd)
        except (ProfileError, ValueError) as exc:
            error, deadlines = str(exc), profiles.deadlines
        return render_template(
            "plan.html",
            days=profiles.day_names(),
            day=day,
            deadlines=deadlines,
            bbd=bbd,
            table=table,
            error=error,
        )

    @app.get("/simulate")
    def simulate():
        day = request.args.get("day", profiles.day_names()[0])
        bbd = request.args.get("breaks_before_deadline") == "1"
        error = tables = None
        confidence = 0.8
        try:
            deadlines = read_deadlines()
            confidence = float(request.args.get("confidence", 0.8))
            if not 0.5 <= confidence <= 0.99:
                raise ValueError("confidence must be between 0.5 and 0.99")
            tables = simulation_tables(
                profiles, day, deadlines, DEMO_RUNS, confidence, seed=1, breaks_before_deadline=bbd
            )
        except (ProfileError, ValueError) as exc:
            error, deadlines = str(exc), profiles.deadlines
        return render_template(
            "simulate.html",
            days=profiles.day_names(),
            day=day,
            deadlines=deadlines,
            bbd=bbd,
            confidence=confidence,
            runs=DEMO_RUNS,
            tables=tables,
            error=error,
        )

    # --- login --------------------------------------------------------------------

    @app.route("/login", methods=["GET", "POST"])
    def login():
        configured = bool(app.config["PASSWORD_HASH"])
        if request.method == "POST" and configured:
            ip = request.headers.get("X-Real-IP", request.remote_addr or "?")
            now = _time.monotonic()
            recent = [t for t in login_failures.get(ip, []) if now - t < LOCKOUT_SECONDS]
            if len(recent) >= MAX_LOGIN_FAILURES:
                flash("Too many attempts. Try again in 15 minutes.", "error")
            elif check_password_hash(app.config["PASSWORD_HASH"], request.form.get("password", "")):
                login_failures.pop(ip, None)
                session.clear()
                session["owner"] = True
                session.permanent = True
                target = request.args.get("next", "")
                return redirect(target if target.startswith("/log") else url_for("log_page"))
            else:
                recent.append(now)
                flash("Wrong password.", "error")
            login_failures[ip] = recent
        return render_template("login.html", configured=configured)

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"))

    # --- private log ----------------------------------------------------------------

    def units_from_form(section: str) -> dict[str, float]:
        units = {}
        prefix = f"units__{section}__"
        for key, value in request.form.items():
            if key.startswith(prefix) and value.strip():
                try:
                    units[key[len(prefix) :]] = float(value)
                except ValueError as exc:
                    raise morning_log.LogError(f"{key[len(prefix) :]} must be a number") from exc
        return units

    @app.route("/log", methods=["GET", "POST"])
    @owner_required
    def log_page():
        form = request.form if request.method == "POST" else {}
        if request.method == "POST":
            section = request.form.get("section", "")
            try:
                if section not in profiles.sections:
                    raise morning_log.LogError("choose a section")
                morning = morning_log.Morning(
                    date=date.fromisoformat(request.form.get("date", "")),
                    section=section,
                    team_size=int(request.form.get("team", "0") or 0),
                    start=parse_clock(request.form.get("start", "04:00")),
                    finish=parse_clock(request.form.get("finish", "")),
                    team_break_minutes=float(request.form.get("breaks", "0") or 0),
                    units=units_from_form(section),
                    notes=request.form.get("notes", "").strip()[:200],
                )
                morning_log.add_morning(
                    get_db(), morning, replace=request.form.get("replace") == "1"
                )
                session["last_section"] = section
                flash(
                    f"Saved {morning.section} {morning.date}: "
                    f"{morning.observed_work_hours:.2f} person-hours worked",
                    "ok",
                )
                return redirect(url_for("log_page"))
            except (morning_log.LogError, ProfileError, ValueError) as exc:
                flash(str(exc), "error")
        mornings = list(reversed(morning_log.list_mornings(get_db())))
        return render_template(
            "log.html",
            sections=profiles.sections,
            mornings=mornings[:60],
            total=len(mornings),
            form=form or {"section": session.get("last_section", "")},
            today=date.today().isoformat(),
        )

    @app.post("/log/delete")
    @owner_required
    def log_delete():
        try:
            morning_log.delete_morning(
                get_db(), date.fromisoformat(request.form["date"]), request.form["section"]
            )
            flash("Entry deleted.", "ok")
        except (morning_log.LogError, KeyError, ValueError) as exc:
            flash(str(exc), "error")
        return redirect(url_for("log_page"))

    @app.get("/log/export.csv")
    @owner_required
    def log_export():
        import io

        buf = io.StringIO()
        morning_log.export_csv(morning_log.list_mornings(get_db()), buf)
        return Response(
            buf.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": "attachment; filename=shelfpace-mornings.csv"},
        )

    return app
