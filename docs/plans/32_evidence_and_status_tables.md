# Session 32: Evidence and status as governed tables

**Build 3, wave 3-1 · mode: edit · depends on: — · owned paths: `src/cleanroomsdk/evidence/tables.py`, `src/cleanroomsdk/evidence/cli.py`, `bundles/room_infra/resources/storage.yml` (evidence schema only), `tests/unit/test_evidence_tables*.py`**

## Why
Evidence packs are files in a volume (`events.parquet`, `audit.parquet`, `task_runs.json`, `status_board.json`, `grants.json`, `summary.md`, ...). Genie One and the `cleanroom-auditor` skill answer from tables with SQL, so the same facts need to be queryable.

## Work
1. `cleanroomsdk evidence --publish-tables` (and a standalone `evidence publish --run-id ...`) loads one pack into Delta tables in `<catalog>.<evidence_schema>` (default `cleanrooms_evidence`): `evidence_runs`, `room_events`, `audit_events`, `task_runs`, `status_board`, `grants`, `assets`, `approvals`, `plans`.
2. Idempotent per `run_id` (replace that run's rows only). Every row carries `room`, `run_id`, `target`, `pack_sha256` so a row can be traced to its hashed artifact.
3. Views for common questions: `v_who_approved`, `v_notebook_runs`, `v_room_status_latest`, `v_outputs_copied`.
4. Table and column comments, so Genie One and Genie Agents understand them.
5. Bundle 1: the `evidence_schema` variable and schema resource; the integration cycle publishes its pack's tables.
6. Backfill command for existing packs (`evidence publish --all --room R`).

## Done when
* Unit tests with a fixture pack: row counts match the files, re-publish is a no-op, comments present.
* `run_tests.sh` passes.

## Owner step after merge
* Backfill the two primary demo room packs (20261212T124215Z-eecb11, 20261212T125714Z-c3a684). Writes tables only; rooms untouched.
