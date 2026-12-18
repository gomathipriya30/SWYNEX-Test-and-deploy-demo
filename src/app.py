"""Recruiter dashboard integrated with the application API (SYNTHETIC data only).
Task 03 app with the three QA fixes from Task 04 (D-01, D-02, D-03).

Dashboard pages
  GET  /dashboard                   status summary, filters and the application table
  GET  /dashboard/review/<id>       recruiter review screen for one application
  POST /dashboard/review/<id>       apply a status change from the review screen
API (behaviour carried over from Task 02)
  GET /applications, GET /applications/<id>, POST /applications,
  PATCH /applications/<id>/status   (header X-Actor-Role)

The dashboard and the API share one data store and one status-change function, so the
workflow rules from Task 01 are enforced in exactly one place.
"""
import csv
import json
import re
import sys
from pathlib import Path

from flask import Flask, jsonify, redirect, render_template, request, url_for

ROOT = Path(__file__).resolve().parent.parent
BASELINE_WORKFLOW = ROOT / "baseline" / "workflow.json"
BASELINE_SCHEMA = ROOT / "baseline" / "schema.json"
DEFAULT_DATA = ROOT / "data" / "working" / "practice-data.csv"

FILTER_FIELDS = ("status", "role", "reviewer_role")
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")
ACTION_LABELS = {
    "pending": "Move to pending",
    "open": "Return to open",
    "closed": "Close application",
}


class DataError(Exception):
    """Raised when the input data is missing, empty or invalid."""


def read_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_records(path):
    """Read the CSV. A missing or empty file is an error, never a silent pass."""
    p = Path(path)
    if not p.exists() or p.stat().st_size == 0:
        raise DataError(f"Input missing or empty: {p.name}")
    with open(p, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise DataError(f"Input has a header but no records: {p.name}")
    return rows


def create_app(data_file=DEFAULT_DATA):
    workflow = read_json(BASELINE_WORKFLOW)
    schema = read_json(BASELINE_SCHEMA)
    props = schema["properties"]
    required = schema["required"]
    id_pattern = re.compile(props["application_id"]["pattern"])
    statuses = props["status"]["enum"]
    actor_roles = props["reviewer_role"]["enum"]

    def check_record(rec):
        """Return a list of problems (empty list = valid)."""
        errors = []
        for field in required:
            value = rec.get(field)
            if value is None or (isinstance(value, str) and not value.strip()):
                errors.append(f"missing {field}")
            elif not isinstance(value, str):
                errors.append(f"{field} must be text")  # QA fix D-02: no numbers, lists or null
        for field in rec:
            if field not in props:
                errors.append(f"unknown field {field}")
        for field in ("role", "status", "reviewer_role"):
            value = rec.get(field)
            if isinstance(value, str) and value and value not in props[field]["enum"]:
                errors.append(f"invalid {field}={value}")
        app_id = rec.get("application_id")
        if isinstance(app_id, str) and app_id and not id_pattern.fullmatch(app_id):
            errors.append(f"bad application_id {app_id}")  # QA fix D-01: fullmatch, not match
        return errors

    # Load the synthetic practice records into memory (no database).
    store, history = {}, {}
    for i, row in enumerate(load_records(data_file), start=1):
        problems = check_record(row)
        if problems:
            raise DataError(f"row {i}: " + "; ".join(problems))
        if row["application_id"] in store:
            raise DataError(f"row {i}: duplicate {row['application_id']}")
        store[row["application_id"]] = row
        history[row["application_id"]] = []

    def next_id():
        numbers = [int(key.split("-")[1]) for key in store]
        return f"APPLICATION-{max(numbers) + 1:04d}"

    def allowed_next(current, actor):
        """Statuses this actor may move an application to from the current status."""
        return [t["to"] for t in workflow["transitions"]
                if t["from"] == current and actor in t["allowed_roles"]]

    def change_status(application_id, new_status, actor):
        """Shared by the API and the dashboard. Returns (record, error_message, http_code)."""
        rec = store.get(application_id)
        if rec is None:
            return None, f"{application_id} not found", 404
        if new_status not in statuses:
            return None, f"invalid status={new_status}", 400
        current = rec["status"]
        for t in workflow["transitions"]:
            if t["from"] == current and t["to"] == new_status:
                if actor not in t["allowed_roles"]:
                    return None, f"role '{actor}' not permitted for {current}->{new_status}", 403
                rec["status"] = new_status
                history[application_id].append({"from": current, "to": new_status, "by": actor})
                return rec, None, 200
        # QA fix D-03: authorization comes before business rules. A role that may not change
        # status at all is always refused with 403, so it learns nothing about the workflow.
        if not any(actor in t["allowed_roles"] for t in workflow["transitions"]):
            return None, f"role '{actor}' not permitted for {current}->{new_status}", 403
        return None, f"transition {current}->{new_status} not defined", 409

    def api_error(message, code, details=None):
        body = {"error": message}
        if details:
            body["details"] = details
        return jsonify(body), code

    app = Flask(__name__)
    app.jinja_env.globals["is_iso_date"] = lambda value: bool(ISO_DATE.match(str(value)))

    # ------------------------------------------------------------------ API
    @app.get("/applications")
    def list_applications():
        items = list(store.values())
        for field in FILTER_FIELDS:
            value = request.args.get(field)
            if value is not None:
                if value not in props[field]["enum"]:
                    return api_error(f"invalid filter {field}={value}", 400)
                items = [r for r in items if r[field] == value]
        return jsonify({"count": len(items), "applications": items})

    @app.get("/applications/<application_id>")
    def get_application(application_id):
        rec = store.get(application_id)
        if rec is None:
            return api_error(f"{application_id} not found", 404)
        return jsonify(rec)

    @app.post("/applications")
    def create_application():
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or not body:
            return api_error("Request body must be a non-empty JSON object", 400)
        if "application_id" in body:
            return api_error("application_id is assigned by the server", 400)
        rec = dict(body)
        rec.setdefault("status", "open")
        rec["application_id"] = next_id()
        problems = check_record(rec)
        if problems:
            return api_error("validation failed", 400, problems)
        if rec["status"] != "open":
            return api_error("new applications must start with status 'open'", 400)
        store[rec["application_id"]] = rec
        history[rec["application_id"]] = []
        return jsonify(rec), 201

    @app.patch("/applications/<application_id>/status")
    def api_change_status(application_id):
        if application_id not in store:
            return api_error(f"{application_id} not found", 404)
        actor = request.headers.get("X-Actor-Role")
        if actor not in actor_roles:
            return api_error(f"header X-Actor-Role must be one of: {', '.join(actor_roles)}", 400)
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or "status" not in body:
            return api_error('body must be JSON like {"status": "pending"}', 400)
        rec, message, code = change_status(application_id, body["status"], actor)
        if message:
            return api_error(message, code)
        return jsonify(rec)

    # ------------------------------------------------------------ dashboard
    def render(template, code=200, **ctx):
        ctx.setdefault("actor", "recruiter")
        ctx.setdefault("errors", [])
        ctx.setdefault("notice", None)
        ctx.setdefault("switch", {r: url_for("dashboard", actor=r) for r in actor_roles})
        ctx["actor_roles"] = actor_roles
        return render_template(template, **ctx), code

    def read_actor():
        """The 'Viewing as' role comes from the query string or the form (default recruiter)."""
        actor = request.values.get("actor", "recruiter")
        if actor not in actor_roles:
            return "recruiter", f"invalid actor={actor}"
        return actor, None

    def review_page(rec, actor, code=200, **extra):
        options = [(s, ACTION_LABELS[s]) for s in allowed_next(rec["status"], actor)]
        reason = None
        if not options:
            if rec["status"] == "closed":
                reason = "This application is closed. Closed is a final state, so no further changes are possible."
            else:
                reason = f"Role '{actor}' has read-only access and cannot change the status."
        switch = {r: url_for("review", application_id=rec["application_id"], actor=r) for r in actor_roles}
        return render("review.html", code, rec=rec, actor=actor, options=options, reason=reason,
                      history=history[rec["application_id"]], switch=switch, **extra)

    def not_found_page(application_id, actor):
        return render("error.html", 404, actor=actor, title="Application not found",
                      message=f"{application_id} not found")

    @app.get("/")
    def home():
        return redirect(url_for("dashboard"))

    @app.get("/dashboard")
    def dashboard():
        actor, problem = read_actor()
        errors = [problem] if problem else []
        active = {}
        for field in FILTER_FIELDS:
            value = request.args.get(field, "").strip()
            if value:
                if value not in props[field]["enum"]:
                    errors.append(f"invalid filter {field}={value}")
                else:
                    active[field] = value
        items = [] if errors else [r for r in store.values()
                                   if all(r[f] == v for f, v in active.items())]
        counts = {s: sum(1 for r in store.values() if r["status"] == s) for s in statuses}
        switch = {r: url_for("dashboard", actor=r, **active) for r in actor_roles}
        return render("dashboard.html", 400 if errors else 200, actor=actor, errors=errors,
                      items=items, counts=counts, total=len(store), active=active,
                      statuses=statuses, roles=props["role"]["enum"], switch=switch)

    @app.get("/dashboard/review/<application_id>")
    def review(application_id):
        actor, problem = read_actor()
        rec = store.get(application_id)
        if rec is None:
            return not_found_page(application_id, actor)
        notice = "Status updated." if request.args.get("updated") == "1" else None
        return review_page(rec, actor, 400 if problem else 200,
                           errors=[problem] if problem else [], notice=notice)

    @app.post("/dashboard/review/<application_id>")
    def review_update(application_id):
        actor, problem = read_actor()
        rec = store.get(application_id)
        if rec is None:
            return not_found_page(application_id, actor)
        if problem:
            return review_page(rec, actor, 400, errors=[problem])
        _, message, code = change_status(application_id, request.form.get("status", ""), actor)
        if message:
            return review_page(rec, actor, code, errors=[message])
        return redirect(url_for("review", application_id=application_id, actor=actor, updated=1),
                        code=303)

    return app


if __name__ == "__main__":
    try:
        application = create_app()
    except DataError as exc:
        print(f"Cannot start: {exc}")
        sys.exit(1)
    application.run(host="127.0.0.1", port=5000, debug=False)
