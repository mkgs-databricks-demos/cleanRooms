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

Design references for this session: L200-C; L300 §4; docs/diagrams/mermaid/03_approval_gate.md; docs/plans/INDEX.md decisions D1 and D3.

## Known issues
- **D1 (owner, 2026-12-09):** the main path is the job parameter. Run 2 of `cleanroomsdk_deploy` passes `approved_plan_sha256`; the **triggering principal** of that run is the approver. The gate checks they are in `approval.approvers`, that the value equals the plan's `plan_sha256`, that the live snapshot is unchanged, the TTL (from the plan's `created_at`), separation of duties (`approver != plan.author` when on) and the destructive flag (job parameter `allow_destructive`, default false). On success the gate **writes `approval.json` itself** (`source: "job_parameter"`, `approver`, `job_run_id`) as evidence. `cleanroomsdk approve` stays as the offline path: it writes `approval.json` (`source: "approve_command"`) that run 2 reads when no job parameter is given.
- **D3:** no groups. Approver membership is the manifest's `approval.approvers` list (session 11), compared case-insensitively against the principal's user name or service principal application ID. Drop the SCIM group lookup and `approver_groups` (record `approvers_list_sha256` instead). The L300 §4 "only `cr_approvers_<env>` has WRITE VOLUME" rule becomes: only the listed approvers get WRITE VOLUME on `approvals/` (session 09 grants it).
- How the gate learns the triggering principal: inject `triggering_principal` (the job wrapper reads it from the Jobs API run `creator_user_name` / `run_as` of the current run; session 09 wires it). Unit tests pass it directly.
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `approval/provider.py`: `ApprovalProvider` Protocol with `write(plan, approver, comment, allow_destructive)` and `check(plan, live_sha, policy, triggering_principal) -> GateResult`.
2. `approval/file_provider.py`: approval.json contract exactly as L300 §4; path `/Volumes/<catalog>/cleanrooms/<room>/approvals/<plan_id>/approval.json`; file I/O behind an injectable `FileStore` so tests use a temp dir.
3. Checks in order: approval source present (job param `approved_plan_sha256`, else `approval.json`), hash match, live snapshot unchanged, TTL, approver in `approval.approvers`, separation of duties, destructive flag match. Each failure → ApprovalError (exit 30) with a specific reason code (`missing`, `hash_mismatch`, `stale`, `expired`, `not_an_approver`, `self_approval`, `destructive_not_allowed`).
3a. `record_job_parameter_approval(...)`: write `approval.json` for the job-parameter path after the checks pass.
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
- Session 11: `approval.approvers` in `ResolvedManifest`.
