# Session 04 (wave 1-1): Approval gate

Run 118816615249171 · job 728432313155127 · branch `mg-clean-rooms-sdk-build` · mode `edit` · 2026-12-09

## Scope
Implement `ApprovalProvider` and `FileApprovalProvider` with every gate check from diagram 03 (L200-C, L300 §4), updated for D1 (job-parameter approval) and D3 (principal lists, no groups).

## Changes
- `src/cleanroomsdk/approval/provider.py`: `ApprovalProvider` Protocol (`write(plan, approver, comment, allow_destructive)`, `check(plan, live_sha, policy, triggering_principal, *, approved_plan_sha256, allow_destructive, job_run_id, now) -> GateResult`), `GatePolicy` (resolved `ApprovalPolicy` + `approvers`; `from_manifest(m)`, case-insensitive `is_approver`), `GateResult`, `ApprovalRejected(ApprovalError)` with `reason` in `REASONS`, exit 30.
- `src/cleanroomsdk/approval/file_provider.py`: `FileStore` Protocol, `LocalFileStore` (temp-dir root for tests), `VolumeFileStore` (Files API on an injected `WorkspaceClient`; not exercised in unit tests), `approval_path()`, `approvers_list_sha256()`, `build_approval_record()`, `record_job_parameter_approval()`, `FileApprovalProvider`.
- `src/cleanroomsdk/approval/__init__.py`: public exports.
- `tests/unit/test_approval.py`: 24 tests, autouse fixture blocks sockets.

## Gate behaviour (in order)
1. Not required (`required: false`, dev) -> `GateResult(approval="not_required")`, nothing written.
2. Source: job parameter `approved_plan_sha256` (approver = triggering principal) wins; else `approval.json` -> `missing` when absent, unparseable or `approval_version != 1`.
3. `hash_mismatch`: approved sha != `plan.plan_sha256` (case-insensitive), or approval.json is for another `plan_id`.
4. `stale`: `live_sha` != `plan.live_snapshot_sha256` (fails closed if the plan has none).
5. `expired`: TTL from `plan.created_at` (job parameter, D1) or `approved_at` (file, L300 §4); fails closed if unparseable; skipped when `ttl_hours` is None.
6. `not_an_approver`: approver not in `approval.approvers` (user name or SP application ID, case-insensitive).
7. `self_approval`: `separation_of_duties` on and approver == `plan.author` (fails closed if author missing).
8. `destructive_not_allowed`: plan has destructive actions, was computed with `allow_destructive=true`, and the approval does not allow them.
9. On pass via job parameter, the gate writes `approval.json` (`source: "job_parameter"`, `job_run_id`). Rejections write nothing.

## Decisions
- **Diagram 03 vs plan 04 on destructive actions:** diagram 03 applies non-destructive actions only when destructive ones are not allowed; plan 04 adds the `destructive_not_allowed` rejection. Both kept: a plan computed without `allow_destructive` passes with `GateResult.skipped_destructive` (apply logs them as skipped); a plan computed with `allow_destructive=true` whose approval does not allow destruction is rejected.
- approval.json drops L300 `approver_groups` and records `approvers_list_sha256`, `source`, and `job_run_id` (D1/D3).
- `check()` accepts either a `GatePolicy` or the manifest's `ApprovalPolicy`; with the latter it uses the provider's `approvers=` (pass `m.approvers`). `GatePolicy.from_manifest(m)` is the simplest call for session 08/09.

## Assumptions (Plan object from session 06, next wave)
The gate reads these plan fields, by attribute or dict key: `plan_id`, `plan_sha256`, `live_snapshot_sha256`, `author`, `created_at` (ISO-8601 UTC or datetime), `room`, `target`, `allow_destructive`, `destructive_actions`. Session 06 should expose them under these names; if they are named differently, `plan_field()` in `approval/provider.py` is the single adapter point.

## For later sessions
- 07 (apply): take `GateResult.skipped_destructive` and log those actions as `skipped`; apply only when `result.approved`.
- 08 (CLI): `approve` -> `FileApprovalProvider(VolumeFileStore(w), catalog, approvers=m.approvers).write(plan, w.current_user.me().user_name, comment, allow_destructive)`; `apply` -> `.check(plan, live_sha, GatePolicy.from_manifest(m), triggering_principal, approved_plan_sha256=..., allow_destructive=..., job_run_id=...)`; map `ApprovalRejected` to exit 30.
- 09 (bundle): pass the run's `creator_user_name` as `triggering_principal`; approvers need WRITE VOLUME on `approvals/` and the run-as identity READ only. Note: on the job-parameter path the gate itself writes approval.json, so the run-as identity does need WRITE on `approvals/<plan_id>/` (or the evidence copy goes to `evidence/`). This conflicts with the L300 "run-as has READ only" rule; it is flagged for session 09 and the owner to settle.

## Checks
- `scripts/run_tests.sh`: exit 0, 211 passed (whole suite, including files from other wave 1-1 sessions in the working tree).
- `scripts/run_tests.sh -k approval`: all 24 `test_approval.py` tests passed (31 selected in total, including other files' approval tests).
- No network: sockets are blocked in the tests, and there are no HTTP imports in `approval/`.
- `bundle validate`: not applicable (no YAML touched).

## Files modified
- `src/cleanroomsdk/approval/__init__.py`, `src/cleanroomsdk/approval/provider.py`, `src/cleanroomsdk/approval/file_provider.py`, `tests/unit/test_approval.py` (all new).
