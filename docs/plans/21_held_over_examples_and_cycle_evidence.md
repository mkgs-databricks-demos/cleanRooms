# Session 21: Held-over example notebook and integration-cycle evidence

**Build 2, wave 2-1 · mode: edit · depends on: —**

## Inputs
* `docs/sessions/2026-12-11_build1-premerge-fixes.md` (held-over P1-6, P1-7).
* `docs/sessions/2026-12-12_demo-prep.md` (wave 2-0 findings on evidence coverage).

## Work
1. **P1-6:** add the missing `examples/packaged_jar_provider/analyses/score_cohort.ipynb`. It declares the `score` JAR UDF exactly as the manifest's `jar_udfs` entry does, scores the consumer's cohort and writes one table to `cr_output_catalog.cr_output_schema`. No external calls.
2. **P1-7:** `tests/integration/run_dev_cycle.py` step 7 passes `--warehouse-id` to `evidence` (new `--warehouse-id` argument, job parameter in `bundles/room_infra/resources/` stays owned by session 22), so `events.parquet` and `audit.parquet` are present in every cycle.
3. **Evidence coverage follow-ups from wave 2-0:** in `src/cleanroomsdk/evidence/exporters.py`, (a) match partner-run task runs, whose creator-side `task_runs` entries have no ids, by notebook name and etag against the run events; (b) find out why audit rows never match and fix the join or document the reason in `summary.md`.

## Done when
* `cleanroomsdk validate` passes for `examples/packaged_jar_provider` on dev, tst and prd, and preflight P08 finds the notebook.
* Unit tests cover (a) and (b) with recorded rows; `scripts/run_tests.sh` exits 0.
