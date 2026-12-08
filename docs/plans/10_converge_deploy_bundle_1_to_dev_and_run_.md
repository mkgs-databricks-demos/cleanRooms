# Session 10: Converge: deploy Bundle 1 to dev and run the integration cycle

Wave 1-5 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Deploy bundles/room_infra to dev, run cleanroomsdk_integration_dev, read its output, fix code within owned paths and redeploy until the run succeeds (room created, re-run is a no-op, room deleted).

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L100 §10 Build 1 exit criteria; docs/plans/INDEX.md D5.

## Known issues
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. Deploy, run the integration job, inspect task output and logs.
2. Fix only within owned paths; record anything else as a request.
3. Confirm the room `crsdk_build_*` was deleted even on failure.

## Acceptance Criteria
- [ ] The integration job's latest run in this build succeeded.
- [ ] No `crsdk_build_*` room left behind.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `bundles/room_infra/**`
- `src/cleanroomsdk/**`
- `tests/integration/**`

## Dependencies
- Session 08
- Session 09
