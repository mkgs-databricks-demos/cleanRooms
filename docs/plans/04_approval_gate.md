# Session 04: Approval gate

Wave 1-1 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Implement ApprovalProvider and FileApprovalProvider with every gate check from diagram 03 (L200-C, L300 §4).

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200-C; L300 §4; docs/diagrams/mermaid/03_approval_gate.md; docs/plans/INDEX.md (decision D1: two-run model).

## Known issues
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `approval/provider.py`: `ApprovalProvider` Protocol with `write(plan, approver, comment, allow_destructive)` and `check(plan, live_sha, policy, triggering_principal) -> GateResult`.
2. `approval/file_provider.py`: approval.json contract exactly as L300 §4; path `/Volumes/<catalog>/cleanrooms/<room>/approvals/<plan_id>/approval.json`; file I/O behind an injectable `FileStore` so tests use a temp dir.
3. Checks in order: exists (or job param `approved_plan_sha256` from an approver), hash match, live snapshot unchanged, TTL, approver in group (injected membership function), separation of duties, destructive flag match. Each failure → ApprovalError (exit 30) with a specific reason code.
4. dev policy with `required: false` passes without a file and records `approval: not_required`.

## Acceptance Criteria
- [ ] One unit test per rejection reason plus success and not_required.
- [ ] No network in tests.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/approval/**`
- `tests/unit/test_approval.py`

## Dependencies
- Session 01
