# Task 04: Test and Deploy Demo (synthetic practice data)

## Purpose
QA of the recruiter dashboard and API from Task 03, with a focus on **invalid status transitions** and
**unauthorized access**, followed by a **QA-gated local demo deployment**. The deliverables are the QA
report (`QA-REPORT.md`) and the working demo. All data is synthetic.

## Result in short
- 25 QA tests. The first run found **3 defects** (21 of 25 passed), they were fixed, and the second run
  passed **25 of 25**.
- The 15 Task 03 tests still pass (regression).
- `python demo.py` refuses to deploy if any check fails. It blocked on the first run and deployed after
  the fixes.
- Read `QA-REPORT.md` for the findings, the risks that were accepted, and the go/no-go decision.

## Tools
- VS Code and PowerShell (Windows)
- Python 3.9 or newer
- Flask (see `requirements.txt`)
- A web browser

## Setup
From the project root folder:

```
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activate script, run
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once and try again.

## Run
| Command | What it does |
|---|---|
| `python demo.py` | Runs the QA gate, starts the demo and smoke-tests it. Open `http://127.0.0.1:5000/dashboard`. Stop with `Ctrl+C` |
| `python demo.py --check-only` | Runs the QA gate only |
| `python demo.py --simulate-failure` | Adds a failing check to show that deployment is blocked |
| `python demo.py --port 5001` | Uses another port |
| `python qa/run_qa.py` | Runs the 25 QA tests and writes `validation/logs/qa-run.txt` and `validation/validation-template.csv` |
| `python qa/run_qa.py --label NAME` | Writes `validation/logs/qa-run-NAME.txt` only |
| `python tests/regression_task03.py` | Runs the 15 Task 03 tests (expected: `Summary: 15/15 passed`) |

The expected last line of the QA run is `Summary: 25/25 passed`.

## What is tested
| Area | Tests |
|---|---|
| Normal use, empty input, one constraint violation (the template cases) | T01, T02, T03 |
| Invalid transitions: all 9 state pairs x 2 roles, closed is final, invalid status values, malformed bodies, unknown application | T04 to T08 |
| Unauthorized access: missing or invalid role, viewer refused on 72 attempts, dashboard actor, no buttons for viewers, GET never changes data, unsupported methods, files not served, escaping | T09 to T18 |
| Invalid data values: startup with bad data, create with null or non-text values, id with a newline | T19 to T21 |
| No side effects after all rejected attempts | T22 |
| Deployment: live HTTP smoke test, gate blocks on failure, debug off and local address only | T23 to T25 |

## How the deployment gate works
1. `demo.py` runs the Task 03 tests and the QA tests as separate processes.
2. If either fails, it prints `DEPLOYMENT BLOCKED` and stops.
3. If both pass, it starts the app on `127.0.0.1` (this computer only) with debug off.
4. It then sends 4 read-only requests to the running demo as a smoke test.

No real account, cloud service or production system is used.

## Project structure
```
SWYNEX-Test-and-deploy-demo/
├── baseline/                    output of earlier tasks, copied unchanged
│   ├── workflow.json            Task 01 states and permitted transitions
│   ├── schema.json              Task 01 record schema
│   └── task03_app.py            the Task 03 app before the QA fixes
├── data/
│   ├── original/                supplied inputs, never edited
│   │   ├── practice-data.csv
│   │   ├── data-dictionary.csv
│   │   ├── validation-template.csv
│   │   └── mock-input.json
│   └── working/
│       └── practice-data.csv    working copy that the app loads
├── src/
│   ├── app.py                   the app with the three QA fixes
│   ├── templates/               dashboard pages
│   └── static/style.css
├── qa/
│   └── run_qa.py                the 25 QA tests
├── tests/
│   └── regression_task03.py     the 15 Task 03 tests
├── demo.py                      QA gate and demo deployment
├── validation/
│   ├── validation-template.csv  completed QA results (25 tests)
│   ├── regression-task03.csv    regression results (15 tests)
│   └── logs/                    run logs and screenshots (see Evidence)
├── QA-REPORT.md                 findings, defects, risks, decision
├── CHANGES.md                   original-to-output workflow
├── requirements.txt
└── README.md
```

## Inputs (all synthetic)
- `data/original/practice-data.csv`: 24 records, 5 fields (`application_id`, `role`, `status`,
  `submitted_date`, `reviewer_role`). Status counts: open 9, pending 10, closed 5.
- `data/original/data-dictionary.csv`: field meanings.
- `data/original/mock-input.json`: the same 24 records as JSON. The app reads the CSV; I checked that the
  JSON and CSV contain identical records.
- `baseline/`: my Task 01 and Task 03 output, reused as the starting point.
- The tests create small synthetic inputs in memory or in temporary files (for example an empty file and
  rows with an invalid status). Nothing is written into `data/`.

## Assumptions
- The expected results come from the Task 01 workflow: open, pending and closed; only a recruiter can change
  status; a viewer is read-only; closed is final.
- An unauthorized role is always answered with 403, whatever the transition (authorization before business
  rules).
- "Deployment" means a local sandbox demo. The working conditions forbid real accounts and production systems.
- Creating an application is not restricted by role (it stands for a candidate submission).

## Limitations
- The role (`X-Actor-Role` header, `actor` value in the address) is not real authentication. Anyone who can
  reach the demo can claim to be a recruiter. This is why the demo is bound to 127.0.0.1 and is not for real use.
- Data is kept in memory. Changes and the review history are lost when the server stops, and the CSV file is
  never modified.
- No CSRF protection, no database, Flask's development server only.
- `submitted_date` holds placeholders such as "Submitted Date 1", although the data dictionary says ISO
  date/time. I flagged this and did not change the data, so dates are not format-checked.
- The QA suite tests the behaviour I could specify from the Task 01 workflow. It is not a penetration test.

## Validation results
| ID | Case | Result |
|---|---|---|
| T01 | Dashboard and API list all 24 records | PASS |
| T02 | Empty input file stops startup | PASS |
| T03 | Viewer cannot close a pending application (403) | PASS |
| T04 | 18 state pair and role combinations match the rules | PASS |
| T05 to T08 | Closed is final, invalid status, malformed body, unknown id | PASS |
| T09 to T18 | Unauthorized access cases (10 tests) | PASS |
| T19 to T21 | Invalid data values (3 tests) | PASS |
| T22 | No record changed after all rejected attempts | PASS |
| T23 to T25 | Live smoke test, gate blocks on failure, debug off and local only | PASS |

Before the fixes, T04, T11, T20 and T21 failed (21 of 25 passed). See `QA-REPORT.md` section 5.

## Evidence
In `validation/` and `validation/logs/`:
- `validation-template.csv`: expected, observed, PASS or FAIL and evidence for all 25 tests
- `qa-run.txt`: the final QA run, `qa-run-before-fixes.txt` and `qa-run-after-fixes.txt`: the two runs
- `regression-task03.txt`: the 15 Task 03 tests
- `qa-before-fixes-screenshot.png`: the 4 failures, `demo-blocked-before-fixes-screenshot.png`: the gate blocking
- `fixes-diff-screenshot.png`: what changed from the Task 03 app
- `qa-after-fixes-screenshot.png`: 25 tests passing, `qa-transition-matrix-screenshot.png`: the 18 combinations
- `demo-gate-passed-screenshot.png`, `demo-deployed-screenshot.png`: the gate passing and the demo running
- `demo-dashboard-screenshot.png`, `demo-viewer-readonly-screenshot.png`: the running demo
- `demo-attacks-refused-screenshot.png`: unauthorized and invalid requests refused on the running demo
