"""Demo deployment with a QA gate (local sandbox only, SYNTHETIC data).

    python demo.py                      run the QA gate, then start the demo
    python demo.py --check-only         run the QA gate only
    python demo.py --simulate-failure   add a failing check to show that deployment is blocked
    python demo.py --port 5001          use another port

The demo is deployed only if every gate check passes. It binds to 127.0.0.1 (this computer only),
runs with debug mode off, and uses no real accounts or production systems.
"""
import argparse
import json
import logging
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEMO_HOST = "127.0.0.1"
GATE_CHECKS = [
    ("Regression: 15 Task 03 dashboard tests", [sys.executable, "tests/regression_task03.py", "--no-write"]),
    ("QA suite: invalid transitions and unauthorized access", [sys.executable, "qa/run_qa.py", "--no-write"]),
]
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def run_gate(checks, cwd=ROOT, out=print):
    """Run each check as a separate process. Returns (deploy_allowed, results)."""
    results = []
    for name, command in checks:
        proc = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True)
        text = (proc.stdout.strip() or proc.stderr.strip()).splitlines()
        summary_lines = [line for line in text if line.startswith("Summary")]
        summary = summary_lines[-1] if summary_lines else (text[-1] if text else "no output")
        failed_lines = [line for line in text if line.startswith("Failed:")]
        if failed_lines:
            summary += " (" + failed_lines[-1] + ")"
        if proc.returncode != 0 and not summary_lines:
            summary = "check exited with code %d: %s" % (proc.returncode, summary)
        ok = proc.returncode == 0
        out("  [%s] %s - %s" % ("PASS" if ok else "FAIL", name, summary))
        results.append((name, ok))
    return all(ok for _, ok in results), results


def get(url):
    try:
        with _OPENER.open(urllib.request.Request(url), timeout=5) as response:
            return response.status, response.read().decode("utf-8")
    except urllib.error.HTTPError as err:
        return err.code, ""


def smoke_test(base):
    """Read-only checks against the running demo. No data is changed."""
    code, page = get(base + "/dashboard")
    yield "GET /dashboard returns 200", code == 200 and "Recruiter Dashboard" in page
    code, body = get(base + "/applications")
    yield "GET /applications returns the records", code == 200 and json.loads(body)["count"] > 0
    request = urllib.request.Request(base + "/applications/APPLICATION-0002/status", method="PATCH",
                                     data=b'{"status": "closed"}',
                                     headers={"Content-Type": "application/json", "X-Actor-Role": "viewer"})
    try:
        _OPENER.open(request, timeout=5)
        code = 200
    except urllib.error.HTTPError as err:
        code = err.code
    yield "Viewer status change is refused (403)", code == 403
    yield "GET /console is not available (404)", get(base + "/console")[0] == 404


def main(argv=None):
    parser = argparse.ArgumentParser(description="QA-gated local demo deployment")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--check-only", action="store_true")
    parser.add_argument("--simulate-failure", action="store_true")
    args = parser.parse_args(argv)

    print("Demo deployment (local sandbox only, synthetic data)")
    print("Step 1: QA gate")
    checks = list(GATE_CHECKS)
    if args.simulate_failure:
        checks.append(("Simulated failing check", [sys.executable, "-c",
                       "import sys; print('simulated failure'); sys.exit(1)"]))
    allowed, _ = run_gate(checks)
    if not allowed:
        print("DEPLOYMENT BLOCKED: fix the failing checks and run again.")
        return 1
    print("QA gate passed.")
    if args.check_only:
        return 0

    sys.path.insert(0, str(ROOT / "src"))
    from app import DataError, create_app
    from werkzeug.serving import make_server

    try:
        app = create_app()
    except DataError as exc:
        print("Cannot start: " + str(exc))
        return 1
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    try:
        server = make_server(DEMO_HOST, args.port, app, threaded=True)
    except (OSError, SystemExit):
        print("Port %d is already in use. Stop the other server (Ctrl+C) or use --port 5001." % args.port)
        return 1
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = "http://%s:%d" % (DEMO_HOST, args.port)

    print("Step 2: smoke test of the running demo")
    smoke_ok = True
    for name, ok in smoke_test(base):
        print("  [%s] %s" % ("PASS" if ok else "FAIL", name))
        smoke_ok = smoke_ok and ok
    if not smoke_ok:
        print("DEPLOYMENT FAILED: smoke test did not pass.")
        server.shutdown()
        return 1
    print("Demo is running at %s/dashboard (this computer only). Press Ctrl+C to stop." % base)
    try:
        while True:
            time.sleep(0.5)
    except KeyboardInterrupt:
        server.shutdown()
        print("Demo stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
