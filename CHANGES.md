# Changes: original to output (Task 04)

## Original inputs (unchanged)
Stored in `data/original/`: practice-data.csv, data-dictionary.csv, validation-template.csv,
mock-input.json. All data is synthetic. These files were never edited.

## Baseline from earlier tasks (unchanged copies)
- `baseline/workflow.json` and `baseline/schema.json`: Task 01 output, as used by Task 02 and Task 03.
- `baseline/task03_app.py`: the Task 03 app exactly as it was approved. It is the "before" version for the
  QA fixes. The dashboard pages in `src/templates/` and `src/static/style.css` are also unchanged copies
  from Task 03.

## Working copy
`data/working/practice-data.csv` is an identical copy of the original. The app loads this file into
memory. No values were changed, and the app never writes to the file.

## Data issue found (not changed)
`submitted_date` contains placeholders ("Submitted Date 1" to "Submitted Date 5"), but the data dictionary
describes it as ISO date/time. The values were flagged and not replaced.

## Check on the second input
`mock-input.json` and `practice-data.csv` hold the same 24 records. The app uses the CSV.

## What changed from the Task 03 app to the Task 04 app
Only `src/app.py` changed. The three changes come from QA defects (details in `QA-REPORT.md`).

| Defect | Where | Before (Task 03) | After (Task 04) |
|---|---|---|---|
| D-01 | `check_record`, id check | `id_pattern.match(...)` | `id_pattern.fullmatch(...)`, so an id with a trailing newline is refused |
| D-02 | `check_record`, required and enum checks | `str(value).strip()` on required fields | A missing or null value reports "missing". Any other non-text value reports "must be text". The enum check runs only on text |
| D-03 | `change_status` | A role that may not change status got 409 for an undefined transition | After the transition loop, a role that is not allowed in any transition gets 403 with the same message format as before |

The API and dashboard behaviour for valid use is unchanged. The 15 Task 03 tests pass on the new version
(`validation/logs/regression-task03.txt`).

## What was added in Task 04
| File | Purpose |
|---|---|
| `qa/run_qa.py` | The 25 QA tests. Writes the log and `validation/validation-template.csv` |
| `demo.py` | QA gate, local demo deployment and smoke test |
| `tests/regression_task03.py` | The Task 03 test script, with its output redirected to `validation/logs/regression-task03.txt` and `validation/regression-task03.csv`, and a `--no-write` option |
| `QA-REPORT.md` | QA report |

## How the work ran (original to output)
1. Copied the Task 03 project into this folder and kept the app unchanged.
2. Ran the Task 03 tests (15 of 15 passed).
3. Ran the new QA suite on the unchanged app: **21 of 25 passed**, 4 failed
   (`validation/logs/qa-run-before-fixes.txt`). `python demo.py` blocked the deployment.
4. Applied the three fixes to `src/app.py` (`fixes-diff-screenshot.png`).
5. Ran the QA suite again: **25 of 25 passed** (`qa-run-after-fixes.txt`, `qa-run.txt`), the Task 03 tests
   again (15 of 15), and the gate passed.
6. Deployed the demo with `python demo.py` and tried unauthorized and invalid requests against it.

## Outputs produced
- `src/app.py` (fixed), `qa/run_qa.py`, `demo.py`, `tests/regression_task03.py`
- `validation/validation-template.csv` (completed by the QA script, not typed by hand)
- `validation/logs/` run logs and screenshots
- `QA-REPORT.md`, `README.md`, `CHANGES.md`, `requirements.txt`
