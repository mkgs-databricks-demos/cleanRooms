# Session 13 (wave 1-3): Evidence pack and collaborator status board

Run 118816615249171 (job 728432313155127, task w1-3_session) · mode edit · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Scope
Implement evidence (every L200-E artifact, immutable per run, summary.md with hashes, system tables skipped with reason when unreadable) and the collaborator status board, plus the evidence CLI register() contract (evidence, status). No live API calls.

## Changes
* `src/cleanroomsdk/evidence/store.py`: `EvidenceStore` protocol (`dir_exists`, `read_bytes`, `write_bytes` that never overwrites), `LocalEvidenceStore` (tests), `VolumeEvidenceStore` (Files API, `overwrite=False`; not exercised in unit tests). Added because session 04's `FileStore` is text-only with no existence check, and session 02 did not build a volumes util (see its summary).
* `src/cleanroomsdk/evidence/exporters.py`: `Artifact(name, data, status, reason)` and one exporter per L200-E artifact (`ARTIFACT_NAMES`, 16 names). Reads go through `util.retry`. System tables go through an injected `sql(stmt) -> list[dict]`; a missing executor, an unreadable table (any exception) or no parquet encoder gives `skipped: <reason>`. SQL literals (central_clean_room_id, room name) are validated against `^[A-Za-z0-9_.:\-]+$` before interpolation. `coverage()` cross-checks task runs against events/audit.
* `src/cleanroomsdk/evidence/pack.py`: `collect_artifacts`, `render_summary`, `write_pack(ctx, manifest, room, run_id, *, store, ...) -> PackResult` writing to `ctx.evidence_path(run_id)`. If the folder exists it raises `EvidenceExistsError` (exit 10) before any read or write. `summary.md` is written last.
* `src/cleanroomsdk/evidence/status.py`: `CollaboratorStatus`, `board_from` (pure), `status_board(w, manifest, room)`, `board_to_json`, `board_to_markdown`.
* `src/cleanroomsdk/evidence/cli.py`: `register(subparsers)` adds `evidence` (`--room --manifest --catalog [--run-id] [--plan-id] [--include-audit/--no-include-audit] [--warehouse-id] [--json] [--var] [--target]`) and `status` (`--room --manifest --catalog [--json]`). Handlers return int exit codes. Includes `warehouse_dict_executor` (rows as dicts; the runs executor returns lists without column names).
* `src/cleanroomsdk/evidence/__init__.py`: exports.
* `tests/unit/test_evidence.py` (17 tests) and `tests/golden/evidence_summary.md` (hashes and byte counts masked).

## Decisions
* **Joined rule** (plan known issue): the API exposes no join state for remote collaborators, so a collaborator counts as joined when the room holds at least one asset with `owner_collaborator_alias == alias`. `joined: false` means "not observed". The creator has joined when the room exists.
* **CSP_MISMATCH**: taken from the room's `access_restricted`, which reports the local metastore only, so it is set on the `local_collaborator_alias` row.
* **Pending reviews**: notebooks owned by another alias whose `review_state` is not APPROVED and that the alias has not approved in `notebook.reviews`.
* **Coverage rule**: run ids are values of keys ending in `run_id` (any depth); a task run's ids come from `collaborator_job_run_info`. summary.md flags ids in task_runs.json missing from a source and vice versa; skipped sources are listed as "not checked".
* **Inputs not produced by evidence** are read from the run folder when present: `runs/<run_id>/preflight_report.{json,md}` and `runs/<run_id>/verify_report.json`. Plan/approval come from `--plan-id` (`plans/<id>/plan.json`, `approvals/<id>/approval.json`) or the caller. With the dev policy and no approval, approval.json is `skipped: approval not required (dev policy)`.
* Task runs use `clean_room_task_runs.list_clean_room_task_runs_handler` (notebook and JAR, L300 §5) when present, else `list`. Confirmed present in databricks-sdk 0.174.0.
* Parquet uses pyarrow when importable (not a declared dependency); without it the parquet artifacts are skipped with a reason.

## Checks
* `scripts/run_tests.sh` (whole suite, wave working tree): exit 0, 311 passed.
* `scripts/run_tests.sh tests/unit/test_evidence.py -rA`: 17 of 17 test_evidence tests PASSED, 0 failed. The golden test compares against the committed file without regeneration.
* Acceptance: every L200-E artifact name appears in summary.md as present (with sha256) or `skipped: <reason>` (`test_summary_lists_every_artifact_with_hash`). No network: sockets blocked by an autouse fixture, fakes only.
* `bundle validate`: not applicable (no YAML touched). No live APIs called.

## Requests for other sessions
* Session 11 / owner (normal): `manifest/loader.py` `_JSON_LITERAL` does not match integers, so `--var partner_a_workspace_id=7474657291520070` stays a string and fails schema A01. Every CLI using `--var` is affected. My CLI test injects the loaded manifest instead.
* Session 15 (verify): write `verify_report.json` to `runs/<run_id>/verify_report.json` so evidence picks it up.
* Session 08 (CLI): call `evidence.cli.register(subparsers)`; preflight/plan should write `preflight_report.{json,md}` to `runs/<run_id>/` if they should appear in the pack.
* Session 09 (bundle): the run-as identity needs WRITE on `evidence/` and READ on `runs/`, `plans/`, `approvals/`, plus SELECT on `system.access.clean_room_events` / `system.access.audit` (optional) and a warehouse id for the system-table extract.

## Files modified
`src/cleanroomsdk/evidence/{__init__,store,exporters,pack,status,cli}.py`, `tests/unit/test_evidence.py`, `tests/golden/evidence_summary.md` (all new).
