# Session 06: Diff and deterministic plan

Wave 1-2 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Implement FIELD_CLASS, diff, ordered actions, plan_sha256 and plan.json/plan.md rendering (L200-B, L300 §3.2–§3.3).

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200-B; L300 §3; docs/diagrams/mermaid/02_plan_apply_sequence.md.

## Known issues
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `diff.FIELD_CLASS` single table (FIXED, MUTABLE_ROOM, MUTABLE_ASSET, MUTABLE_GOV, DESTRUCTIVE).
2. `compute_plan(manifest, snapshot, author, allow_destructive) -> Plan` with fixed_drift, ordered actions (phase, asset_rank, type, name), destructive_actions, plan_sha256 per L300 §3.3.
3. `Plan.to_json()` byte-stable; `Plan.to_markdown()` with 'Settings you can't change later' first and destructive actions highlighted.
4. Fixed drift raises FixedDriftError (exit 20) after the plan is rendered.
5. Golden files under `tests/golden/`: create-from-scratch, no-op, add asset, remove asset (destructive, not applied without flag), fixed drift.

## Acceptance Criteria
- [ ] Same inputs → byte-identical plan.json.
- [ ] Golden tests pass.
- [ ] Fixed-field change → exit 20.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/room/diff.py`
- `src/cleanroomsdk/room/plan.py`
- `tests/unit/test_diff.py`
- `tests/golden/**`

## Dependencies
- Session 02
- Session 05
