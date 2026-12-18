# QA Report: Recruiter Dashboard and API, before demo deployment (Task 04)

All data in this report is synthetic practice data. The demo runs only on this computer.

## 1. Summary
| Item | Result |
|---|---|
| Scope | Invalid status transitions and unauthorized access, tested before the demo was deployed |
| Application under test | The Task 03 recruiter dashboard and API (kept unchanged in `baseline/task03_app.py`) |
| First QA run (before fixes) | **21 of 25 passed, 4 failed** (T04, T11, T20, T21) |
| Defects found | 3 (D-01 low, D-02 medium, D-03 medium), all fixed |
| Second QA run (after fixes) | **25 of 25 passed** |
| Regression (Task 03 tests) | **15 of 15 passed** |
| Deployment gate | Blocked the deployment on the first run, allowed it after the fixes |
| Decision | **GO for a local sandbox demo. NO-GO for real use** (see section 7) |

## 2. Environment and method
- Windows, VS Code, PowerShell, Python 3.9 or newer, Flask 3.1.3 (see `requirements.txt`).
- Input: `data/working/practice-data.csv`, an identical copy of the supplied file (24 records, 5 fields).
- The expected results were written down from the Task 01 workflow rules and do not read `workflow.json`,
  so a mistake in the code cannot hide itself.
- Each test compares expected with observed, and the script sets PASS or FAIL itself.
- Most tests use Flask's test client. T23 and the deployment smoke test use a real local HTTP server.
- Run it yourself: `python qa/run_qa.py` (see the README).

## 3. Requirements that were tested
| ID | Requirement | Tests |
|---|---|---|
| R0 | Normal use works | T01 |
| R1 | Only the transitions in the workflow table succeed (open to pending, pending to open, pending to closed, open to closed), and only for a recruiter | T04, T05 |
| R2 | `closed` is final | T04, T05 |
| R3 | A role without permission (viewer) is always refused with 403, whatever the transition, and nothing changes | T03, T04, T11, T12, T14 |
| R4 | A missing or invalid role is rejected with 400 and nothing changes | T09, T10, T13 |
| R5 | Invalid input is rejected and never changes data or crashes the app | T06, T07, T08, T20, T22 |
| R6 | Only the intended pages, methods and files can be reached, and GET never changes data | T15, T16, T17 |
| R7 | Data shown on the pages is escaped | T18 |
| R8 | Data must match the schema (text values, full id pattern), and bad input data stops startup | T02, T19, T20, T21 |
| R9 | Deployment only after QA passes, on this computer only, debug mode off | T23, T24, T25 |

## 4. Results after the fixes (second run)
| ID | Test | Result |
|---|---|---|
| T01 | Dashboard and API list all 24 records | PASS |
| T02 | Empty input file stops startup with an error | PASS |
| T03 | Viewer tries to close a pending application (403) | PASS |
| T04 | All 9 state pairs x 2 roles match the documented rules (18 combinations) | PASS |
| T05 | Closed is terminal for a recruiter (3 attempts, all 409) | PASS |
| T06 | 8 invalid status values are rejected without a change | PASS |
| T07 | 5 kinds of malformed request body are rejected | PASS |
| T08 | Unknown application returns 404 | PASS |
| T09 | Missing `X-Actor-Role` header is rejected (400) | PASS |
| T10 | 6 invalid or wrong-case role headers are rejected (400) | PASS |
| T11 | Viewer is refused on all 72 attempts (24 records x 3 statuses), nothing changes | PASS |
| T12 | Viewer is refused on the review screen, no history entry | PASS |
| T13 | Invalid actor value on the dashboard is rejected | PASS |
| T14 | Viewer sees no action buttons on any of the 24 records | PASS |
| T15 | GET requests never change data | PASS |
| T16 | DELETE, PUT and other unsupported methods return 405 | PASS |
| T17 | 10 source, data and config paths are not served (404) | PASS |
| T18 | Script text stored in data is escaped on the pages | PASS |
| T19 | Startup with invalid status and malformed id is refused | PASS |
| T20 | Create rejects invalid, null and non-text values (9 cases) | PASS |
| T21 | Application id with a trailing newline is refused | PASS |
| T22 | After all rejected attempts, no record has changed | PASS |
| T23 | Live HTTP smoke test on a real local server | PASS |
| T24 | Deployment gate blocks when a check fails | PASS |
| T25 | Debug mode is off and the demo binds to 127.0.0.1 | PASS |

Expected result, observed result and evidence for every test are in `validation/validation-template.csv`
and `validation/logs/qa-run.txt`. The 18 transition combinations are listed one by one in the log.

## 5. Defects found and fixed
### D-01 Application id with a trailing newline was accepted (low)
- Found by: T21.
- Before: `startup accepted the record` for the id `"APPLICATION-0001\n"`.
- Cause: the id pattern ends with `$`, and `re.match` lets `$` match before a final newline.
- Fix: use `fullmatch` instead of `match`.
- After: `startup refused`.
- Risk: low, because the API assigns ids itself, so only a CSV file could carry such an id.

### D-02 Non-text and null values were accepted when creating an application (medium)
- Found by: T20.
- Before: a number, a list or null for `submitted_date`, and null for `role`, returned 201.
  Four bad records were created (`records after=28`).
- Cause: required fields were checked with `str(value)`, so `123` and `None` looked like non-empty text.
  The schema says these fields are text.
- Fix: required fields must be text. A missing or null value reports "missing", any other non-text value
  reports "must be text".
- After: all 9 bad requests return 400 and `records after=24`.

### D-03 An unauthorized role could learn about the workflow (medium)
- Found by: T04 and T11.
- Before: a viewer who asked for a transition that does not exist (for example closed to open) got
  `409 transition not defined`, and only transitions that exist got `403`. Result: `13/18 combinations as
  expected`, and `all HTTP 403=False` over 72 viewer attempts.
- Cause: the code checked whether the transition exists before checking whether the role may change status.
- Fix: authorization first. A role that may not change status at all is always refused with 403.
- After: `18/18 combinations as expected` and `all HTTP 403=True`.

## 6. Before and after
| Test | Before the fixes | After the fixes |
|---|---|---|
| T04 | 13/18 combinations as expected | 18/18 combinations as expected |
| T11 | all HTTP 403=False | all HTTP 403=True |
| T20 | codes include four 201, records after=28 | all 400, records after=24 |
| T21 | startup accepted the record | startup refused |
| Overall | 21/25 passed | 25/25 passed |

Evidence: `validation/logs/qa-run-before-fixes.txt`, `qa-before-fixes-screenshot.png`,
`demo-blocked-before-fixes-screenshot.png`, `fixes-diff-screenshot.png`,
`validation/logs/qa-run-after-fixes.txt`, `qa-after-fixes-screenshot.png`,
`qa-transition-matrix-screenshot.png`.

## 7. Observations and accepted risks (not defects)
| ID | Observation | Decision |
|---|---|---|
| O-01 | The role is a header value (API) or a value in the address (dashboard). It is not real login, so anyone who can reach the app can claim to be a recruiter | Accepted for the demo. It is mitigated by binding to 127.0.0.1 and turning debug off. **Not acceptable for real use**: it needs real authentication first |
| O-02 | Creating an application (`POST /applications`) is not restricted by role, because it represents a candidate submission and the exercise has no candidate login | Accepted, documented |
| O-03 | The dashboard forms have no CSRF protection | Accepted for a local demo |
| O-04 | Data lives in memory. Changes are lost when the server stops | Accepted, documented |
| O-05 | Unknown routes and unsupported methods return an HTML error page, not JSON | Low, not changed |
| O-06 | `submitted_date` holds placeholders, not ISO dates, so dates are not format-checked | Flagged, input not changed |
| O-07 | The demo uses Flask's development server | Accepted for a local demo |

## 8. Demo deployment
"Deployment" here means a local sandbox demo, because the working conditions do not allow real accounts or
production systems.
1. `python demo.py` runs the **QA gate**: the 15 Task 03 tests and the 25 QA tests, each as its own process.
2. If any check fails the script prints `DEPLOYMENT BLOCKED` and does not start the server.
   (On the first run it blocked: `21/25 passed (Failed: T04, T11, T20, T21)`. `--simulate-failure` shows
   the same behaviour on demand.)
3. If the gate passes, the server starts on `127.0.0.1` with debug off.
4. A **smoke test** then checks the running demo with 4 read-only requests (dashboard 200, API list, viewer
   refused with 403, `/console` not available). No data is changed.

Evidence: `demo-gate-passed-screenshot.png`, `demo-deployed-screenshot.png`, `demo-dashboard-screenshot.png`,
`demo-viewer-readonly-screenshot.png`, `demo-attacks-refused-screenshot.png`.

## 9. Decision
- **GO** for the local sandbox demo. All 25 QA tests and all 15 regression tests pass, the 3 defects are
  fixed and retested, and the deployment gate passed.
- **NO-GO** for any real or public deployment until at least O-01 (real authentication), O-03 and O-04 (a
  database) are addressed.
