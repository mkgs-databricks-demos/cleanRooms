# Session 21 (wave 2-1) re-validation, build run 598033224056625

**Mode:** edit · **Status:** pass (already completed)

## Context
Session 21 finished with `status: pass` in build run 430887185384271 (summary `docs/sessions/2026-12-12_w2-1-21-held-over-examples-evidence.md`); its files were committed in `bf50cbb wave(2-1): 21, 22` and re-validated in run 859924645062431 (`docs/sessions/2026-12-12_w2-1-21-revalidation.md`). That run's wave gate failed on `test_kit` reading the gitignored `bundles/collaborator_kit/.databricks` cache; the monitor fixed it in `cf72a5c`, and this fresh run was started. Wave 2-1 sync: pulled `08b1914 -> cf72a5c` (1 commit, `tests/unit/test_kit.py`). Branch check: Git folder on `mg-clean-rooms-sdk-build`.

## What this run did
No source changes. `git status` shows no changes in session 21's owned paths (`examples/packaged_jar_provider/**`, `tests/integration/**`, `src/cleanroomsdk/evidence/exporters.py`, `tests/unit/test_evidence_run_ids.py`, `tests/unit/test_evidence_coverage_partner.py`). The only uncommitted changes in the tree belong to session 23 (`src/cleanroomsdk/manifest/**`, `tests/unit/test_manifest_1_3.py`).

| Check | Result |
| --- | --- |
| `scripts/run_tests.sh` run from build_root (now in place, after `cf72a5c`; includes session 23's uncommitted schema 1.3 edits) | pass, exit 0, 477 passed |
| `pytest tests/unit/test_evidence_coverage_partner.py tests/unit/test_evidence_run_ids.py tests/integration` (copy of tracked + untracked files) | pass, 19 passed |
| `cleanroomsdk validate -m examples/packaged_jar_provider/cleanroom.yml` with `scripts/example_vars.py packaged_jar_provider` vars on dev, tst, prd | pass, exit 0 on all three |
| `examples/packaged_jar_provider/analyses/score_cohort.ipynb` present and valid notebook JSON | pass, 4 cells |

## Requests still open
* To session 25: render coverage `sources[].reason` and `matched_task_runs` in `summary.md` (carried over from run 430887185384271).

## Files modified
None (only this summary and `.build-status/598033224056625/21.json`).
