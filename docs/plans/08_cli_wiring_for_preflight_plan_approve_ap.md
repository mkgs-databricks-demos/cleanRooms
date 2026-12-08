# Session 08: CLI wiring for preflight, plan, approve, apply

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Wire the preflight, plan, approve and apply commands to the modules from sessions 03, 04, 06, 07. Keep validate unchanged; leave Build 2 commands stubbed.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200 index (shared conventions); L300 §6.

## Known issues
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `plan` supports `--snapshot <file>` (offline) and live mode; writes plan.json/plan.md to the run folder; exit 20 on fixed drift.
2. `approve --plan-id` writes approval.json as the current user.
3. `apply --plan-id` runs the gate then the executor; exits 30 when approval is missing (two-run model, D1).
4. `preflight` writes preflight_report.json/.md.
5. Unit tests for argument parsing and exit-code mapping using monkeypatched module functions.

## Acceptance Criteria
- [ ] CLI tests pass; `cleanroomsdk --help` lists all commands.
- [ ] Existing validate tests still pass.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/cli.py`
- `tests/unit/test_cli.py`

## Dependencies
- Session 03
- Session 04
- Session 06
- Session 07
