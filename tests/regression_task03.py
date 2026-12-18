"""Regression: the 15 Task 03 dashboard tests, re-run in Task 04 (SYNTHETIC data only).

Run from the project root:   python tests/regression_task03.py   (add --no-write to print only)
Writes:  validation/logs/regression-task03.txt
         validation/regression-task03.csv
PASS or FAIL is computed from the real observed result, never typed in by hand.
"""
import csv
import html
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from app import DataError, create_app  # noqa: E402

LOG_FILE = ROOT / "validation" / "logs" / "regression-task03.txt"
CSV_FILE = ROOT / "validation" / "regression-task03.csv"
EVIDENCE = "validation/logs/regression-task03.txt"


def client():
    return create_app().test_client()


def row_statuses(page):
    return re.findall(r'<tr class="app-row" data-status="(\w+)"', page)


def card(page, status):
    match = re.search(rf'<span class="card-count" data-status="{status}">(\d+)</span>', page)
    return int(match.group(1)) if match else None


def error_text(page):
    match = re.search(r'<div class="notice notice-error" role="alert">(.*?)</div>', page, re.S)
    return html.unescape(match.group(1).strip()) if match else None


def actions(page):
    return re.findall(r'name="status" value="(\w+)"', page)


def startup_error(content):
    """Try to start the app with a temporary CSV; return the DataError text."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "input.csv"
        if content is not None:
            path.write_text(content, encoding="utf-8")
        try:
            create_app(path)
        except DataError as exc:
            return f"startup refused: {exc}"
    return "no error raised"


def post_change(c, app_id, status, actor):
    return c.post(f"/dashboard/review/{app_id}", data={"status": status, "actor": actor})


def t01():
    r = client().get("/dashboard")
    p = r.get_data(as_text=True)
    obs = (f"HTTP {r.status_code}, rows={len(row_statuses(p))}, "
           f"open={card(p, 'open')}, pending={card(p, 'pending')}, closed={card(p, 'closed')}")
    exp = "HTTP 200, rows=24, open=9, pending=10, closed=5"
    return exp, obs, obs == exp


def t02():
    obs = startup_error("")
    exp = "startup refused: Input missing or empty: input.csv"
    return exp, obs, obs == exp


def t03():
    c = client()
    r = post_change(c, "APPLICATION-0002", "closed", "viewer")
    after = c.get("/applications/APPLICATION-0002").get_json()["status"]
    obs = f"HTTP {r.status_code}, message: {error_text(r.get_data(as_text=True))}, status after: {after}"
    exp = "HTTP 403, message: role 'viewer' not permitted for pending->closed, status after: pending"
    return exp, obs, obs == exp


def t04():
    r = client().get("/dashboard?status=pending")
    shown = row_statuses(r.get_data(as_text=True))
    obs = f"HTTP {r.status_code}, rows={len(shown)}, statuses={sorted(set(shown))}"
    exp = "HTTP 200, rows=10, statuses=['pending']"
    return exp, obs, obs == exp


def t05():
    r = client().get("/dashboard?status=open&reviewer_role=viewer")
    shown = row_statuses(r.get_data(as_text=True))
    obs = f"HTTP {r.status_code}, rows={len(shown)}"
    exp = "HTTP 200, rows=3"
    return exp, obs, obs == exp


def t06():
    r = client().get("/dashboard?status=closed&role=agent&reviewer_role=recruiter")
    p = r.get_data(as_text=True)
    empty_shown = 'id="empty-state"' in p
    obs = f"HTTP {r.status_code}, rows={len(row_statuses(p))}, empty state shown={empty_shown}"
    exp = "HTTP 200, rows=0, empty state shown=True"
    return exp, obs, obs == exp


def t07():
    r = client().get("/dashboard?status=archived")
    p = r.get_data(as_text=True)
    obs = f"HTTP {r.status_code}, message: {error_text(p)}, rows={len(row_statuses(p))}"
    exp = "HTTP 400, message: invalid filter status=archived, rows=0"
    return exp, obs, obs == exp


def t08():
    r = client().get("/dashboard/review/APPLICATION-0011?actor=recruiter")
    obs = f"HTTP {r.status_code}, actions={actions(r.get_data(as_text=True))}"
    exp = "HTTP 200, actions=['pending', 'closed']"
    return exp, obs, obs == exp


def t09():
    r = client().get("/dashboard/review/APPLICATION-0011?actor=viewer")
    p = r.get_data(as_text=True)
    notice_shown = 'id="no-actions"' in p
    obs = f"HTTP {r.status_code}, actions={actions(p)}, read-only notice shown={notice_shown}"
    exp = "HTTP 200, actions=[], read-only notice shown=True"
    return exp, obs, obs == exp


def t10():
    c = client()
    r = post_change(c, "APPLICATION-0011", "pending", "recruiter")
    location = r.headers.get("Location", "")
    p = c.get("/dashboard").get_data(as_text=True)
    page = c.get(location).get_data(as_text=True)
    redirected = "/dashboard/review/APPLICATION-0011" in location
    entries = page.count('class="history-item"')
    obs = (f"HTTP {r.status_code}, redirects to review page={redirected}, "
           f"dashboard open={card(p, 'open')}, pending={card(p, 'pending')}, "
           f"history entries={entries}")
    exp = ("HTTP 303, redirects to review page=True, dashboard open=8, pending=11, history entries=1")
    return exp, obs, obs == exp


def t11():
    c = client()
    page = c.get("/dashboard/review/APPLICATION-0004?actor=recruiter").get_data(as_text=True)
    r = post_change(c, "APPLICATION-0004", "open", "recruiter")
    obs = (f"actions={actions(page)}, POST HTTP {r.status_code}, "
           f"message: {error_text(r.get_data(as_text=True))}")
    exp = "actions=[], POST HTTP 409, message: transition closed->open not defined"
    return exp, obs, obs == exp


def t12():
    r = client().get("/dashboard/review/APPLICATION-9999")
    p = r.get_data(as_text=True)
    obs = f"HTTP {r.status_code}, page shows message={'APPLICATION-9999 not found' in p}"
    exp = "HTTP 404, page shows message=True"
    return exp, obs, obs == exp


def t13():
    c = client()
    api = c.patch("/applications/APPLICATION-0016/status", json={"status": "closed"},
                  headers={"X-Actor-Role": "recruiter"})
    p = c.get("/dashboard?status=closed").get_data(as_text=True)
    obs = f"API HTTP {api.status_code}, dashboard closed rows={len(row_statuses(p))}, closed card={card(p, 'closed')}"
    exp = "API HTTP 200, dashboard closed rows=6, closed card=6"
    return exp, obs, obs == exp


def t14():
    c = client()
    r = c.post("/applications", json={"role": "owner", "submitted_date": "2026-12-17",
                                      "reviewer_role": "recruiter"})
    p = c.get("/dashboard").get_data(as_text=True)
    obs = (f"API HTTP {r.status_code}, id={r.get_json().get('application_id')}, "
           f"dashboard total={card(p, 'all')}, open={card(p, 'open')}")
    exp = "API HTTP 201, id=APPLICATION-0025, dashboard total=25, open=10"
    return exp, obs, obs == exp


def t15():
    header = "application_id,role,status,submitted_date,reviewer_role\n"
    obs = startup_error(header + "BAD-ID,owner,archived,Submitted Date 1,recruiter\n")
    exp = "startup refused: row 1: invalid status=archived; bad application_id BAD-ID"
    return exp, obs, obs == exp


TESTS = [
    ("T01", "Normal input", "Dashboard lists all records with status summary", t01),
    ("T02", "Missing or empty input", "Empty input file stops startup with an error", t02),
    ("T03", "Constraint violation", "Viewer tries to close an application from the review screen", t03),
    ("T04", "Status filter", "Filter status=pending", t04),
    ("T05", "Status filter", "Combined filters status=open and reviewer_role=viewer", t05),
    ("T06", "Status filter", "Filters that match nothing show the empty state", t06),
    ("T07", "Invalid data values", "Filter with an invalid status value", t07),
    ("T08", "Review screen", "Recruiter sees the allowed actions for an open application", t08),
    ("T09", "Review screen", "Viewer sees a read-only review screen", t09),
    ("T10", "Review screen", "Recruiter moves an application to pending from the review screen", t10),
    ("T11", "Constraint violation", "Closed application offers no actions and cannot be reopened", t11),
    ("T12", "Missing record", "Review screen for an unknown application", t12),
    ("T13", "Integration", "A status change made through the API appears on the dashboard", t13),
    ("T14", "Integration", "An application created through the API appears on the dashboard", t14),
    ("T15", "Invalid data values", "Startup with invalid status and malformed id", t15),
]


def main():
    rows, lines = [], ["Regression: Task 03 dashboard tests (synthetic data)", ""]
    for test_id, case, what, func in TESTS:
        try:
            expected, observed, ok = func()
        except Exception as exc:  # a crash is a failed test, not a pass
            expected, observed, ok = "no crash", f"{type(exc).__name__}: {exc}", False
        status = "PASS" if ok else "FAIL"
        rows.append([test_id, f"{case}: {what}", expected, observed, status, EVIDENCE])
        lines += [f"{test_id} {status} | {case}: {what}", f"    expected: {expected}", f"    observed: {observed}"]
    passed = sum(1 for r in rows if r[4] == "PASS")
    lines += ["", f"Summary: {passed}/{len(rows)} passed"]

    if "--no-write" not in sys.argv:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        LOG_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
        with open(CSV_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"])
            writer.writerows(rows)
    print("\n".join(lines))
    sys.exit(0 if passed == len(rows) else 1)


if __name__ == "__main__":
    main()
