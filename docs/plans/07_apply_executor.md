# Session 07: Apply executor

Wave 1-3 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Implement the ordered, idempotent apply executor with staleness check, retries, run_record and resume (L200-B, L300 §2, §3.4). Unit tests with a fake client only.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200-B; L300 §2, §3.4. (The collaborator kit moved to session 12; do not create `src/cleanroomsdk/kit/`.)

## Known issues
- S2 run 3: grants on `CLEAN_ROOM` work through `grants.update` (verified with `EXECUTE_CLEAN_ROOM_TASK` to `account users`, grant + revoke). `SHOW GRANTS ON CLEAN ROOM` is **not valid SQL**, so drop the SQL fallback; use the Grants API only.
- **D4 (probe 2026-12-09):** `create_output_catalog` on the dev workspace fails with `BadRequest: Cannot create 1 Catalog(s) in Metastore ... (estimated count: 5000, limit: 5000)`. Governance must classify exactly that error as `skipped_quota` (recorded in `run_record.json`, not a failure, no exit 50) and expose it on the apply result (`apply_result.output_catalog_status`) so the integration cycle's no-op re-plan can ignore the still-pending output catalog action. Any other output catalog error is a failure; `NOT_ELIGIBLE` still fails.
- Session 12 reuses `apply_plan` on the partner-side room: keep it independent of creator-only assumptions (take the room name from the plan, not the manifest).
- Restricted egress with an FQDN allowlist (`RESTRICTED_ACCESS`, `pypi.org`) is accepted on create.
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `apply_plan(ctx, plan, approval_result, w)`: staleness pre-check (exit 30); per-action convergence check → `skipped_converged`; execute via SDK; append run_record.json entries.
2. `assets.py`: create/update/delete + poll status (30 s, 10-minute ceiling; PERMISSION_DENIED → fail with hint).
3. `governance.py`: output catalog (fail on NOT_ELIGIBLE; `skipped_quota` on the catalog-limit error), auto-approval rules CRUD, grants via `grants.update(CLEAN_ROOM)` only (no SQL fallback).
4. create_room: create_and_wait (20 min) then fixed-field assertion; CSP_MISMATCH marks collaborators blocked.
5. Use `util/retry.retry` (from session 02) for every SDK call.
6. Failure after ≥1 success → PartialApplyError (exit 50); re-run resumes.
7. Export small, documented helpers that sessions 12 and 15 reuse: `assets.add_asset`, `assets.remove_asset`, `assets.wait_active`, `governance.apply_grants`.

## Acceptance Criteria
- [ ] Fake-client tests: fresh create, re-run all skipped_converged, mid-run failure then resume, stale snapshot exit 30, output catalog quota error → `skipped_quota` with exit 0.
- [ ] No network.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/room/apply.py`
- `src/cleanroomsdk/assets.py`
- `src/cleanroomsdk/governance.py`
- `tests/unit/test_apply.py`

## Dependencies
- Session 04
- Session 06
