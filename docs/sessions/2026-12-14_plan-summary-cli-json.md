# plan_summary.py reads the CLI's plan JSON

* Date: 2026-12-14 (UTC) · interactive Genie Code session (live demo setup with the cleanroom-operator skill) · branch `mg-genie-plan-summary-cli-json` · result: pass
* Goal: make `skills/cleanroom-operator/scripts/plan_summary.py -- <plan args>` work on the real `cleanroomsdk plan --json` output.

## Problems and root causes

| Problem | Root cause | Resolution |
|---|---|---|
| `plan_summary.py -- <plan args>` crashed with `TypeError: 'int' object is not iterable` | `cleanroomsdk plan --json` (`src/cleanroomsdk/cli.py`, `cmd_plan` payload) prints `actions` as a count plus `plan_dir`; `_extract_plan` accepted any dict with `actions` and `plan_sha256` as a full plan | `_extract_plan` treats a dict as a plan only when `actions` is a list; for the CLI payload it reads `<plan_dir>/plan.json` and fails closed if its `plan_sha256` differs from the CLI's |
| The create-room action was listed under `phase -` | Phase 0 is falsy, so `a.get("phase") or "-"` hid it | Only `None` or an empty string show as `-` |
| The existing test did not catch it | `test_plan_summary_runs_only_the_wheel_cli` mocks the CLI with a full plan, not the real payload | New test `test_plan_summary_reads_plan_json_from_cli_payload` uses the CLI payload shape and a phase-0 action |

## Changes

| File | What |
|---|---|
| `skills/cleanroom-operator/scripts/plan_summary.py` | `_extract_plan` reads `plan_dir/plan.json` with a sha256 match check; phase 0 rendered as `0` |
| `tests/unit/test_operator_skill.py` | `test_plan_summary_reads_plan_json_from_cli_payload` |
| `docs/sessions/` | This summary and the INDEX entry |

## Decisions

* The CLI payload is left unchanged (other callers read it); the script adapts to it.
* A mismatch between the CLI `plan_sha256` and `plan.json` is an error, so an approver is never shown a different plan than the one they must quote.

## Verification

* Full suite on a fresh copy (`-m "not integration" tests/unit tests/contract tests/integration`): 531 passed (530 before plus the new test).
* Real plan: the script on a CLI-shaped payload pointing at plan `2026-12-14T03-17-02Z_b26a89` (room `crsdk_demo_<yyyymmdd>_live`, dev) printed phase 0 (create room), phase 2 (7 assets), phase 3 (output catalog) and the full `plan_sha256`. No new plan was created and nothing was applied.
* Test-run note: run pytest once per fresh copy, or with `PYTHONDONTWRITEBYTECODE=1`; a leftover `skills/**/__pycache__` makes `test_no_direct_clean_room_or_grant_api_calls` fail on the `.pyc` bytes.
