# Session 21 (wave 2-1) re-validation, build run `<run-id>`

**Mode:** edit · **Status:** pass (already completed)

## Context
Session 21 finished with `status: pass` in build run `<run-id>` (summary `docs/sessions/2026-12-12_w2-1-21-held-over-examples-evidence.md`), and its files were committed in the wave commit `bf50cbb wave(2-1): 21, 22`. That run's wave gate failed only because session 23 was blocked (`tests/unit/test_schema.py` pinned schema 1.2). The owner fixed that in `bfde2d4`, and the external review agent started this fresh run. Wave 2-1 sync: up to date at `bfde2d4`.

## What this run did
No source changes. Session 21's owned paths have no uncommitted changes (`git status` clean for `examples/packaged_jar_provider/**`, `tests/integration/**`, `src/cleanroomsdk/evidence/exporters.py`, `tests/unit/test_evidence_*`). Re-ran the plan's Done-when checks:

| Check | Result |
| --- | --- |
| `scripts/run_tests.sh` on a copy of the working tree (tracked + untracked, gitignored files left out; includes session 23's in-progress schema 1.3 edits) | pass, 477 passed |
| `scripts/run_tests.sh` on a copy of committed HEAD `bfde2d4` | 1 failed, 451 passed: `tests/unit/test_schema.py::test_schema_version_1_3` (HEAD's schema is still 1.2 until session 23's changes are committed). Not session 21's code |
| `pytest tests/unit/test_evidence_coverage_partner.py tests/integration` | pass, 16 passed |
| `cleanroomsdk validate -m examples/packaged_jar_provider/cleanroom.yml` with `scripts/example_vars.py packaged_jar_provider` vars on dev, tst, prd | pass, exit 0 on all three |
| `examples/packaged_jar_provider/analyses/score_cohort.ipynb` present and valid JSON (P08 notebook path) | pass, 4 cells |

The tests ran on copies under `/tmp` because an in-place run fails `test_kit` on the gitignored `bundles/collaborator_kit/.databricks` cache.

## Requests from the earlier run that are still open
* To session 25: render coverage `sources[].reason` and `matched_task_runs` in `summary.md`; think about matching per task run in the golden summary.
* To session 22 (done in `bf50cbb`, per wave commit): `warehouse_id` job parameter passed as `--warehouse-id` to `run_dev_cycle.py`.

## Files modified
None (only this summary and `.build-status/<run-id>/21.json`).
