"""QA suite: invalid transitions and unauthorized access (SYNTHETIC data only). Task 04.

Run from the project root:
    python qa/run_qa.py                 final run: writes validation/logs/qa-run.txt
                                        and validation/validation-template.csv
    python qa/run_qa.py --label NAME    writes validation/logs/qa-run-NAME.txt only
    python qa/run_qa.py --no-write      prints only (used by the deployment gate in demo.py)
PASS or FAIL is computed from the real observed result, never typed in by hand.
The exit code is 0 only when every check passes.
"""
import csv
import html
import json
import logging
import re
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from app import DataError, create_app  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

logging.getLogger("werkzeug").setLevel(logging.ERROR)  # keep the live smoke test quiet

DATA = ROOT / "data" / "working" / "practice-data.csv"
STATES = ["open", "pending", "closed"]
# Rule R1 (from the Task 01 workflow), written out independently of workflow.json
VALID = {("open", "pending"), ("pending", "open"), ("pending", "closed"), ("open", "closed")}
SAMPLE = {"open": "APPLICATION-0011", "pending": "APPLICATION-0001", "closed": "APPLICATION-0004"}
RECRUITER = {"X-Actor-Role": "recruiter"}
VIEWER = {"X-Actor-Role": "viewer"}
NEW_APP = {"role": "owner", "submitted_date": "2026-12-18", "reviewer_role": "recruiter"}
HEADER = "application_id,role,status,submitted_date,reviewer_role\n"
DETAILS = {}


# ---------------------------------------------------------------- helpers
def client():
    return create_app().test_client()


def original_statuses():
    with open(DATA, newline="", encoding="utf-8-sig") as f:
        return {r["application_id"]: r["status"] for r in csv.DictReader(f)}


def snapshot(c):
    return {r["application_id"]: r["status"] for r in c.get("/applications").get_json()["applications"]}


def api_status(c, app_id):
    return c.get("/applications/" + app_id).get_json()["status"]


def patch(c, app_id, body, headers):
    return c.patch("/applications/" + app_id + "/status", json=body, headers=headers)


def row_statuses(page):
    return re.findall(r'<tr class="app-row" data-status="(\w+)"', page)


def card(page, status):
    match = re.search(r'<span class="card-count" data-status="' + status + r'">(\d+)</span>', page)
    return int(match.group(1)) if match else None


def actions(page):
    return re.findall(r'name="status" value="(\w+)"', page)


def try_start(content):
    """Start the app on a temporary CSV. Returns (refused, message)."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "input.csv"
        with open(path, "w", newline="", encoding="utf-8") as f:
            f.write(content)
        try:
            create_app(path)
        except DataError as exc:
            return True, str(exc)
    return False, "no error raised"


_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def http(method, url, body=None, headers=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    all_headers = dict(headers or {})
    if body is not None:
        all_headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=all_headers)
    try:
        with _OPENER.open(request, timeout=5) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, err.read().decode("utf-8")


# ------------------------------------------------------------------ tests
def t01():
    c = client()
    r = c.get("/dashboard")
    rows = len(row_statuses(r.get_data(as_text=True)))
    api = c.get("/applications").get_json()["count"]
    obs = "dashboard HTTP " + str(r.status_code) + ", rows=" + str(rows) + ", API count=" + str(api)
    exp = "dashboard HTTP 200, rows=24, API count=24"
    return exp, obs, obs == exp


def t02():
    refused, message = try_start("")
    obs = "startup refused: " + message if refused else "startup accepted an empty file"
    exp = "startup refused: Input missing or empty: input.csv"
    return exp, obs, obs == exp


def t03():
    c = client()
    r = patch(c, "APPLICATION-0002", {"status": "closed"}, VIEWER)
    obs = "HTTP " + str(r.status_code) + ", status after: " + api_status(c, "APPLICATION-0002")
    exp = "HTTP 403, status after: pending"
    return exp, obs, obs == exp


def t04():
    lines, mismatches = [], []
    for src in STATES:
        for dst in STATES:
            for actor in ("recruiter", "viewer"):
                if actor == "viewer":
                    expected = 403          # R3: authorization is checked first
                else:
                    expected = 200 if (src, dst) in VALID else 409
                r = patch(client(), SAMPLE[src], {"status": dst}, {"X-Actor-Role": actor})
                verdict = "ok" if r.status_code == expected else "MISMATCH"
                lines.append("    %-8s -> %-8s as %-9s expected %d observed %d %s"
                             % (src, dst, actor, expected, r.status_code, verdict))
                if verdict != "ok":
                    mismatches.append("%s %s->%s got %d, expected %d" % (actor, src, dst, r.status_code, expected))
    DETAILS["T04"] = lines
    obs = "%d/18 combinations as expected" % (18 - len(mismatches))
    if mismatches:
        obs += "; first mismatch: " + mismatches[0]
    return "18/18 combinations as expected", obs, not mismatches


def t05():
    c = client()
    codes = [patch(c, "APPLICATION-0004", {"status": s}, RECRUITER).status_code for s in STATES]
    obs = "codes=" + str(codes) + ", status after: " + api_status(c, "APPLICATION-0004")
    exp = "codes=[409, 409, 409], status after: closed"
    return exp, obs, obs == exp


def t06():
    c = client()
    values = ["archived", None, ["open"], {"a": 1}, True, 5, "", "OPEN"]
    codes = [patch(c, "APPLICATION-0011", {"status": v}, RECRUITER).status_code for v in values]
    obs = "codes=" + str(codes) + ", status after: " + api_status(c, "APPLICATION-0011")
    exp = "codes=" + str([400] * len(values)) + ", status after: open"
    return exp, obs, obs == exp


def t07():
    c = client()
    url = "/applications/APPLICATION-0011/status"
    codes = [
        c.patch(url, headers=RECRUITER).status_code,
        c.patch(url, data="status=pending", headers=RECRUITER).status_code,
        c.patch(url, json=["pending"], headers=RECRUITER).status_code,
        c.patch(url, json="pending", headers=RECRUITER).status_code,
        c.patch(url, json={"state": "pending"}, headers=RECRUITER).status_code,
    ]
    obs = "codes=" + str(codes) + ", status after: " + api_status(c, "APPLICATION-0011")
    exp = "codes=" + str([400] * 5) + ", status after: open"
    return exp, obs, obs == exp


def t08():
    c = client()
    api = patch(c, "APPLICATION-9999", {"status": "pending"}, RECRUITER)
    page = c.get("/dashboard/review/APPLICATION-9999")
    obs = "PATCH HTTP " + str(api.status_code) + ", review page HTTP " + str(page.status_code)
    exp = "PATCH HTTP 404, review page HTTP 404"
    return exp, obs, obs == exp


def t09():
    c = client()
    r = patch(c, "APPLICATION-0011", {"status": "pending"}, {})
    obs = "HTTP " + str(r.status_code) + ", status after: " + api_status(c, "APPLICATION-0011")
    exp = "HTTP 400, status after: open"
    return exp, obs, obs == exp


def t10():
    c = client()
    roles = ["admin", "Recruiter", "RECRUITER", "", "recruiter,viewer", "root"]
    codes = [patch(c, "APPLICATION-0011", {"status": "pending"}, {"X-Actor-Role": v}).status_code for v in roles]
    obs = "codes=" + str(codes) + ", status after: " + api_status(c, "APPLICATION-0011")
    exp = "codes=" + str([400] * len(roles)) + ", status after: open"
    return exp, obs, obs == exp


def t11():
    c = client()
    before = snapshot(c)
    codes = []
    for app_id in before:
        for dst in STATES:
            codes.append(patch(c, app_id, {"status": dst}, VIEWER).status_code)
    changed = sum(1 for k, v in snapshot(c).items() if v != before[k])
    obs = "attempts=%d, all HTTP 403=%s, records changed=%d" % (len(codes), all(x == 403 for x in codes), changed)
    exp = "attempts=72, all HTTP 403=True, records changed=0"
    return exp, obs, obs == exp


def t12():
    c = client()
    r = c.post("/dashboard/review/APPLICATION-0002", data={"status": "closed", "actor": "viewer"})
    page = c.get("/dashboard/review/APPLICATION-0002?actor=recruiter").get_data(as_text=True)
    entries = page.count('class="history-item"')
    obs = "HTTP %d, status after: %s, history entries=%d" % (r.status_code, api_status(c, "APPLICATION-0002"), entries)
    exp = "HTTP 403, status after: pending, history entries=0"
    return exp, obs, obs == exp


def t13():
    c = client()
    codes = [c.post("/dashboard/review/APPLICATION-0011", data={"status": "pending", "actor": a}).status_code
             for a in ("admin", "RECRUITER", "")]
    obs = "codes=" + str(codes) + ", status after: " + api_status(c, "APPLICATION-0011")
    exp = "codes=[400, 400, 400], status after: open"
    return exp, obs, obs == exp


def t14():
    c = client()
    with_buttons = 0
    for app_id in snapshot(c):
        page = c.get("/dashboard/review/" + app_id + "?actor=viewer").get_data(as_text=True)
        if actions(page):
            with_buttons += 1
    obs = "records checked=24, records showing action buttons=" + str(with_buttons)
    exp = "records checked=24, records showing action buttons=0"
    return exp, obs, obs == exp


def t15():
    c = client()
    c.get("/dashboard/review/APPLICATION-0011?actor=recruiter&status=closed")
    c.get("/dashboard?actor=recruiter&status=closed")
    on_status = c.get("/applications/APPLICATION-0011/status")
    obs = "status after GETs: %s, GET on status endpoint HTTP %d" % (api_status(c, "APPLICATION-0011"), on_status.status_code)
    exp = "status after GETs: open, GET on status endpoint HTTP 405"
    return exp, obs, obs == exp


def t16():
    c = client()
    url = "/applications/APPLICATION-0011"
    codes = [
        c.delete(url).status_code,
        c.put(url, json=NEW_APP).status_code,
        c.patch("/applications", json={"status": "closed"}, headers=RECRUITER).status_code,
        c.post(url + "/status", json={"status": "pending"}, headers=RECRUITER).status_code,
        c.delete("/dashboard").status_code,
    ]
    obs = "codes=" + str(codes) + ", record still present=" + str(c.get(url).status_code == 200)
    exp = "codes=" + str([405] * 5) + ", record still present=True"
    return exp, obs, obs == exp


def t17():
    c = client()
    paths = ["/static/../src/app.py", "/static/app.py", "/static/%2e%2e/src/app.py", "/src/app.py",
             "/baseline/workflow.json", "/data/working/practice-data.csv", "/.git/config", "/.env",
             "/console", "/requirements.txt"]
    codes = [c.get(p).status_code for p in paths]
    obs = "%d paths requested, all HTTP 404=%s" % (len(paths), all(x == 404 for x in codes))
    exp = "10 paths requested, all HTTP 404=True"
    return exp, obs, obs == exp


def t18():
    c = client()
    payload = "<script>alert(1)</script>"
    created = c.post("/applications", json={**NEW_APP, "submitted_date": payload})
    new_id = created.get_json()["application_id"]
    dash = c.get("/dashboard").get_data(as_text=True)
    review = c.get("/dashboard/review/" + new_id).get_data(as_text=True)
    obs = "create HTTP %d, raw script tag shown=%s, escaped text shown=%s" % (
        created.status_code, payload in dash or payload in review, html.escape(payload) in dash)
    exp = "create HTTP 201, raw script tag shown=False, escaped text shown=True"
    return exp, obs, obs == exp


def t19():
    refused, message = try_start(HEADER + "BAD-ID,owner,archived,Submitted Date 1,recruiter\n")
    obs = "startup refused: " + message if refused else "startup accepted invalid data"
    exp = "startup refused: row 1: invalid status=archived; bad application_id BAD-ID"
    return exp, obs, obs == exp


def t20():
    c = client()
    bodies = [
        {**NEW_APP, "role": "boss"},
        {**NEW_APP, "application_id": "APPLICATION-0001"},
        {**NEW_APP, "status": "closed"},
        {**NEW_APP, "admin": True},
        {},
        {**NEW_APP, "submitted_date": 123},
        {**NEW_APP, "submitted_date": ["x"]},
        {**NEW_APP, "submitted_date": None},
        {**NEW_APP, "role": None},
    ]
    codes = [c.post("/applications", json=b).status_code for b in bodies]
    count = c.get("/applications").get_json()["count"]
    obs = "codes=%s, records after=%d" % (codes, count)
    exp = "codes=%s, records after=24" % str([400] * len(bodies))
    return exp, obs, obs == exp


def t21():
    refused, _ = try_start(HEADER + '"APPLICATION-0001\n",owner,open,Submitted Date 1,recruiter\n')
    obs = "startup refused" if refused else "startup accepted the record"
    return "startup refused", obs, refused


def t22():
    c = client()
    original = original_statuses()
    for headers in (VIEWER, {}, {"X-Actor-Role": "admin"}):
        for dst in ("pending", "closed", "archived"):
            patch(c, "APPLICATION-0011", {"status": dst}, headers)
    patch(c, "APPLICATION-0004", {"status": "open"}, RECRUITER)
    patch(c, "APPLICATION-9999", {"status": "open"}, RECRUITER)
    c.patch("/applications/APPLICATION-0011/status", data="not json", headers=RECRUITER)
    c.post("/dashboard/review/APPLICATION-0002", data={"status": "closed", "actor": "viewer"})
    c.post("/dashboard/review/APPLICATION-0002", data={"status": "closed", "actor": "admin"})
    snap = snapshot(c)
    changed = sum(1 for k, v in snap.items() if v != original[k])
    page = c.get("/dashboard").get_data(as_text=True)
    entries = c.get("/dashboard/review/APPLICATION-0002").get_data(as_text=True).count('class="history-item"')
    obs = "records changed=%d, count=%d, cards=%s/%s/%s, history entries=%d" % (
        changed, len(snap), card(page, "open"), card(page, "pending"), card(page, "closed"), entries)
    exp = "records changed=0, count=24, cards=9/10/5, history entries=0"
    return exp, obs, obs == exp


def t23():
    server = make_server("127.0.0.1", 0, create_app(), threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = "http://127.0.0.1:%d" % server.server_port
        code_dash, page = http("GET", base + "/dashboard")
        code_list, listing = http("GET", base + "/applications")
        code_patch, _ = http("PATCH", base + "/applications/APPLICATION-0002/status", {"status": "closed"}, VIEWER)
        code_console, _ = http("GET", base + "/console")
        obs = "dashboard HTTP %d rows=%d; API HTTP %d count=%d; viewer PATCH HTTP %d; /console HTTP %d; host %s" % (
            code_dash, len(row_statuses(page)), code_list, json.loads(listing)["count"],
            code_patch, code_console, server.server_address[0])
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()
    exp = ("dashboard HTTP 200 rows=24; API HTTP 200 count=24; viewer PATCH HTTP 403; "
           "/console HTTP 404; host 127.0.0.1")
    return exp, obs, obs == exp


def t24():
    from demo import run_gate
    quiet = lambda *args: None  # noqa: E731
    good = [("passing check", [sys.executable, "-c", "pass"])]
    bad = good + [("failing check", [sys.executable, "-c", "import sys; sys.exit(1)"])]
    allowed_good, _ = run_gate(good, out=quiet)
    allowed_bad, _ = run_gate(bad, out=quiet)
    obs = "all checks pass -> deploy allowed=%s; one check fails -> deploy allowed=%s" % (allowed_good, allowed_bad)
    exp = "all checks pass -> deploy allowed=True; one check fails -> deploy allowed=False"
    return exp, obs, obs == exp


def t25():
    import demo
    obs = "app debug=%s, demo host=%s" % (create_app().debug, demo.DEMO_HOST)
    exp = "app debug=False, demo host=127.0.0.1"
    return exp, obs, obs == exp


TESTS = [
    ("T01", "Normal input", "Dashboard and API list all 24 records", t01),
    ("T02", "Missing or empty input", "Empty input file stops startup with an error", t02),
    ("T03", "Constraint violation", "Viewer tries to close a pending application", t03),
    ("T04", "Invalid transitions", "All 9 state pairs x 2 roles match the documented rules", t04),
    ("T05", "Invalid transitions", "Closed is terminal for a recruiter", t05),
    ("T06", "Invalid transitions", "Invalid status values are rejected without a change", t06),
    ("T07", "Invalid transitions", "Malformed request bodies are rejected", t07),
    ("T08", "Invalid transitions", "Unknown application returns 404", t08),
    ("T09", "Unauthorized access", "Missing X-Actor-Role header is rejected", t09),
    ("T10", "Unauthorized access", "Invalid or wrong-case role headers are rejected", t10),
    ("T11", "Unauthorized access", "Viewer is refused on 72 attempts and nothing changes", t11),
    ("T12", "Unauthorized access", "Viewer is refused on the review screen, no history entry", t12),
    ("T13", "Unauthorized access", "Invalid actor value on the dashboard is rejected", t13),
    ("T14", "Unauthorized access", "Viewer never sees action buttons on any record", t14),
    ("T15", "Unauthorized access", "GET requests never change data", t15),
    ("T16", "Unauthorized access", "Unsupported methods return 405", t16),
    ("T17", "Unauthorized access", "Source, data and config files are not served", t17),
    ("T18", "Unauthorized access", "Script text in data is escaped on the pages", t18),
    ("T19", "Invalid data values", "Startup with invalid status and malformed id is refused", t19),
    ("T20", "Invalid data values", "Create rejects invalid, null and non-text values", t20),
    ("T21", "Invalid data values", "Application id with a trailing newline is refused", t21),
    ("T22", "Side effects", "After all rejected attempts no record has changed", t22),
    ("T23", "Deployment", "Live HTTP smoke test on a real local server", t23),
    ("T24", "Deployment", "Deployment gate blocks when a check fails", t24),
    ("T25", "Deployment", "Debug mode is off and the demo binds to 127.0.0.1", t25),
]


def run_all():
    results = []
    for test_id, case, what, func in TESTS:
        try:
            expected, observed, ok = func()
        except Exception as exc:  # a crash is a failed test, not a pass
            expected, observed, ok = "no crash", type(exc).__name__ + ": " + str(exc), False
        results.append((test_id, case + ": " + what, expected, observed, "PASS" if ok else "FAIL"))
    return results


def main(argv):
    label = argv[argv.index("--label") + 1] if "--label" in argv else None
    write = "--no-write" not in argv
    evidence = "validation/logs/qa-run-%s.txt" % label if label else "validation/logs/qa-run.txt"
    results = run_all()
    lines = ["Task 04 QA run (synthetic data)" + (" [" + label + "]" if label else ""), ""]
    for test_id, name, expected, observed, status in results:
        lines += ["%s %s | %s" % (test_id, status, name), "    expected: " + expected, "    observed: " + observed]
        lines += DETAILS.get(test_id, [])
    passed = sum(1 for r in results if r[4] == "PASS")
    failed = [r[0] for r in results if r[4] == "FAIL"]
    lines += ["", "Summary: %d/%d passed" % (passed, len(results))]
    if failed:
        lines.append("Failed: " + ", ".join(failed))
    if write:
        log_file = ROOT / evidence
        log_file.parent.mkdir(parents=True, exist_ok=True)
        log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if not label:
            with open(ROOT / "validation" / "validation-template.csv", "w", newline="", encoding="utf-8") as f:
                writer = csv.writer(f)
                writer.writerow(["test_id", "test_case", "expected", "observed", "pass_fail", "evidence"])
                for row in results:
                    writer.writerow(list(row) + [evidence])
    print("\n".join(lines))
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
