# Build 2 wave 2-1 session 21: held-over example notebook and integration-cycle evidence

**Date:** 2026-12-12 · **Branch:** `mg-clean-rooms-sdk-build` · **Mode:** edit · **Run:** 430887185384271 · **Plan:** `docs/plans/21_held_over_examples_and_cycle_evidence.md`

## Changes

### P1-6: `examples/packaged_jar_provider/analyses/score_cohort.ipynb` (new)
* Declares the temporary Java UDF exactly as the manifest's `jar_udfs` entry does: `score`, `LANGUAGE JAVA`, handler `com.provider.Scorer.score`, `/Volumes/creator/study/jars/score-1.4.2.jar`, `environment_version = '4'`.
* Scores each row of the consumer's cohort (`:cohort_table`), keeps only score bands with at least `:min_cell_size` members, and writes one table, `cohort_scores`, to `:cr_output_catalog.:cr_output_schema`. It makes no external calls.
* Stored as an `.ipynb` file, the same format as `examples/demo_oq/analyses/*.ipynb`.

### P1-7: `tests/integration/run_dev_cycle.py` step 7
* Adds a new `--warehouse-id` argument (default empty), which `DevCycle(warehouse_id=...)` passes to `evidence ... --json --warehouse-id <W>`.
* Step 7 records `system_tables` (status and reason for `events.parquet`, `audit.parquet`). When a warehouse id is set, the step fails if either one is not present. `audit.parquet` turned off by `include_audit_logs: false` does not count as missing.
* Without a warehouse id the step behaves as before (system tables skipped). The job parameter in `bundles/room_infra/resources/` belongs to session 22.
* The dry run shows the warehouse id in step 7's command. New tests are in `tests/integration/test_dry_run.py`.

### Evidence coverage: `src/cleanroomsdk/evidence/exporters.py`
The evidence below is from pack `crsdk_demo_20261213/20261212T125714Z-c3a684`.
* **(a) Partner-run task runs.** On the creator side, the three partner_a runs (`overlap`, `read_files`, `jar_greet`) have only `collaborator_alias` and no ids. clean_room_events records them with `TaskRunId-<n>` and `notebook_etag`, which appears on `RUN_NOTEBOOK_STARTED` only. The new `run_events()` and `match_runs_without_ids()` match them on:
  * the same notebook stem;
  * the same etag (`analysis_details.etag`);
  * the same alias when both sides name one;
  * an event id that no task run already has.
  When several events qualify, the one closest to `start_time` wins, and each event is used once. `coverage()` adds the matched ids to `task_run_ids`, lists them under `matched_task_runs` (`matched_by: notebook_name+etag`), and leaves them out of `unmatchable_task_runs`.
* **(b) Audit join, with its cause documented.** All 142 audit rows (service `clean-room`) are management and read API calls such as `getCleanRoomAsset`, `getCleanRoom` and `listCleanRoomNotebookTaskRuns`. None of them has a run id anywhere (`row_run_ids` returns empty; no request_params key contains "run"), so the run-id join cannot match. The new `NO_RUN_ID_SOURCES` explains this. A listed source whose rows carry no run ids now reports `{checked: false, rows, reason}` instead of flagging every task run. Audit rows that do carry ids are still compared, so the existing fixture and golden output are unchanged.
* On the recorded pack the result is:
  * unmatchable: 3 before, 0 after;
  * events `only_in_source`: 3 before, 0 after;
  * audit: 12 flags before, not joinable (with the reason) after.

## Checks
* New `tests/unit/test_evidence_coverage_partner.py` (8 tests, recorded rows): `run_tests.sh` with that file reported 34 passed, exit 0.
* `cleanroomsdk validate -m examples/packaged_jar_provider/cleanroom.yml` with `scripts/example_vars.py packaged_jar_provider` exits 0 on dev, tst and prd.
* P08 path check (`preflight._workspace_exists`) on `score_cohort.ipynb` returns True.
* Full `scripts/run_tests.sh`: 2 failed, 475 passed. Both failures are in `tests/unit/test_schema.py` (`test_schema_version_1_2`, `test_negative_cases_rejected[unknown schema version]`). They come from session 23's uncommitted schema bump in this wave (`cleanroom.schema.json` `x-schema-version` 1.2 -> 1.3), not from this session's files.

## Assumptions
* The `score` UDF signature is `score(features STRING) RETURNS DOUBLE`, fed `to_json(struct(c.*))` of a cohort row. The manifest gives no signature, and the JAR is a placeholder.
* The consumer's cohort table name is a run parameter (`cohort_table`, e.g. `partner_b.cohort.members`). The example has no partner_b collaborator manifest.

## Requests
* **Session 25 (owns `evidence/pack.py`, `tests/golden/**`):** render a source's `reason` in summary.md. It currently prints "not checked (artifact skipped)" for audit. Also render `matched_task_runs`.
* **Session 25 / owner:** the 6 remaining events flags on the recorded pack are `collaborator_job_run_id` values, which events never record (they record task run ids). Matching per task run (any of its ids) would clear them, but it changes the golden `evidence_summary.md` and `test_evidence.py` (`... events.parquet: 112`), which this session does not own.
* **Owner / session 23:** `tests/unit/test_schema.py` (owned by archived session 11) still expects schema version 1.2 and needs updating for 1.3.
* **Session 22:** add a `warehouse_id` job parameter to `cleanroomsdk_integration_dev` and pass it as `--warehouse-id` to `run_dev_cycle.py`.

## Files modified
* `examples/packaged_jar_provider/analyses/score_cohort.ipynb` (new)
* `tests/integration/run_dev_cycle.py`
* `tests/integration/test_dry_run.py`
* `src/cleanroomsdk/evidence/exporters.py`
* `tests/unit/test_evidence_coverage_partner.py` (new)
