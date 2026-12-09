# Session 07 (wave 1-3): Apply executor

Run 118816615249171 (job 728432313155127, task w1-3_session) · mode edit · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Scope
Implement the ordered, idempotent apply executor with staleness check, retries, run_record and resume (L200-B, L300 §2, §3.4). Unit tests with a fake client only.

## Changes
* `src/cleanroomsdk/room/apply.py` (new)
  * `apply_plan(ctx, plan, approval_result, w=None, *, manifest=None, desired_assets=None, notebook_exporter=None, resume_from=None, store=None, snapshot_reader=None, retry_opts=None, poll_opts=None, now=utc_now_iso) -> ApplyResult`.
  * Gate: `approval_result` must be a passed `GateResult` (`approved` / `not_required`) whose `plan_sha256` matches, otherwise exit 30 (`ApprovalError` / `ApprovalRejected("hash_mismatch")`). Plans with fixed drift raise exit 20. A `plan.json` dict/str is loaded with `Plan.from_*` (verify on, so an edited plan is rejected).
  * Staleness pre-check: `LiveSnapshot.read` hash must equal `plan.live_snapshot_sha256`, otherwise `ApprovalRejected("stale")` (exit 30) after writing the record. On resume (`resume_from` = previous run_record.json of the same plan), that run's `live_snapshot_sha256_after` is also accepted.
  * Actions run in `seq` order. Each re-reads its target: converged -> `skipped_converged`. Destructive actions in a plan without `allow_destructive` (or listed in `GateResult.skipped_destructive`) -> `skipped_destructive`. Output catalog quota -> `skipped_quota`.
  * create_room: retry-safe `create_and_wait` (20 min; a retried attempt first re-reads the room), then re-read and assert `plan.fixed_settings` (same comparison rules as the diff) -> exit 20 on mismatch. `access_restricted = CSP_MISMATCH` sets `ApplyResult.blocked_collaborators` (non-local collaborator aliases) plus a warning.
  * room update sends only the fields that still differ.
  * `run_record.json` at `<ctx.run_dir>/run_record.json` is rewritten after every action: per action `seq, op, type, name, status, started_at, ended_at, sdk_request_id, destructive, error, detail`; top level `status, exit_code, approval, resumed_from, live_snapshot_sha256_before/after, output_catalog_status, blocked_collaborators, warnings, counts`.
  * Failure stops execution (remaining actions `not_run`). At least one `applied` action -> `PartialApplyError` (exit 50). None -> the action's typed `CleanRoomSdkError` exit code, else `RemoteError` (exit 40).
  * `ApplyResult.output_catalog_status`: `created | exists | skipped_quota | failed | not_run | not_planned`.
* `src/cleanroomsdk/assets.py` (new): `get_asset`, `add_asset` (skip if it exists, then wait), `update_asset(live_name=...)`, `remove_asset` (absent -> converged), `wait_active` (30 s / 600 s, injectable sleep/clock; `PERMISSION_DENIED` -> `AssetPermissionDenied` with a fix hint; timeout -> `RemoteError`).
* `src/cleanroomsdk/governance.py` (new): `is_catalog_quota_error`, `create_output_catalog` -> `OutputCatalogResult` (`converged | applied | skipped_quota`; `NOT_ELIGIBLE` raises `GovernanceError`; other errors re-raise), `list_rules` / `add_rule` / `delete_rule` (idempotent, keyed like the diff), `read_grants` / `apply_grants(w, room, principal, add=, remove=)` via `w.grants.update(securable_type="CLEAN_ROOM")` only (no SQL fallback).
* `tests/unit/test_apply.py` (new): 25 tests over an in-memory `FakeWorkspace` that returns real SDK dataclasses; sockets blocked.

## Decisions and assumptions
* The plan stores only the comparable asset fields, so asset bodies come from `builders.build_assets(manifest, exporter)` or the caller's `desired_assets` (session 12 can pass partner-side bodies; the room name always comes from the plan). Default exporter: `w.workspace.export(path, format=HTML)`.
* `apply.py` imports `_asset_view`, `_collaborators_match`, `_fold` and `live_fixed_settings` from `room/diff.py` (session 06) so the converge check and post-create assertion use exactly the diff's rules. These are private names; a rename in diff.py would break apply.
* `sdk_request_id` is best effort: taken from SDK errors when present, `None` on success (the SDK does not expose it on responses).
* Resume works through `live_snapshot_sha256_after`, re-read at the end of every run. If that re-read fails, a warning is recorded and the resume needs a fresh plan.
* The post-create compliance assertion (L300 §2.1) is not enforced: spike run 5 shows the room reports `{is_enabled: false}` (inherited) and preflight P07 owns compliance. Only CSP_MISMATCH is handled here.
* Run record is written via `VolumeFileStore` (session 04) by default; any object with `write_text(path, text)` works.

## Checks
* `scripts/run_tests.sh tests/unit/test_apply.py`: exit 0; `--collect-only` collects 25 tests in test_apply.py.
* `scripts/run_tests.sh` (whole wave working tree): 310 passed, 1 failed. The failure is `tests/unit/test_evidence.py::test_cli_evidence_and_status_exit_codes` (session 13, running in parallel, untracked `src/cleanroomsdk/evidence/`; stderr `A01 schema validation failed after variable resolution`). Not in session 07 scope.
* Acceptance criteria covered: fresh create (all applied, re-plan no-op), re-run with resume all `skipped_converged` with no mutating calls, mid-run failure exit 50 then resume converges, stale snapshot exit 30 with no mutating calls, output catalog quota -> `skipped_quota` exit 0 (re-plan shows only the pending output catalog action). Also: NOT_ELIGIBLE / other output catalog errors fail, retries, exit 40 without success, PERMISSION_DENIED hint, PENDING polling and timeout, destructive skip/allow, room update, gate required, edited plan rejected, fixed drift 20, post-create mismatch 20, CSP_MISMATCH.
* No network: sockets blocked in tests; no live API calls or rooms created in this session. No YAML touched, so no `bundle validate`.

## Requests for other sessions
* Session 13: `test_cli_evidence_and_status_exit_codes` fails in the full suite (see above).
* Session 08 (CLI `apply`): call `apply_plan(ctx, Plan.from_json(text), gate_result, w, manifest=m, resume_from=<previous run_record.json if --resume>)`; exit code = `err.exit_code` for `CleanRoomSdkError`, 0 on return.
* Session 09 (integration cycle): read `ApplyResult.output_catalog_status` (or `run_record.json`) to ignore the pending output catalog action only when it is `skipped_quota`.
* Sessions 12 / 15: reuse `assets.add_asset/remove_asset/wait_active`, `governance.apply_grants/create_output_catalog`, and `apply_plan(..., desired_assets=...)`.

## Files modified
* `src/cleanroomsdk/room/apply.py`, `src/cleanroomsdk/assets.py`, `src/cleanroomsdk/governance.py`, `tests/unit/test_apply.py` (all new)
