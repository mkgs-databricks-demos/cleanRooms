# Session 08: CLI wiring for all Build 1 commands

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Wire `preflight`, `plan`, `approve` and `apply` to the modules from sessions 03, 04, 06, 07, and register the Build 1 command groups that other sessions own through the shared `register(subparsers)` contract: `verify` (15), `evidence` + `status` (13), `copy-out` + `run-notebook` (14), `collaborator` (12). Keep `validate` unchanged. No command is stubbed any more.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200 index (shared conventions); L300 §6; `docs/plans/INDEX.md` D1.

**CLI contract (shared with 12, 13, 14, 15).** Each of `cleanroomsdk.kit.cli`, `cleanroomsdk.evidence.cli`, `cleanroomsdk.runs.cli`, `cleanroomsdk.verify.cli` exposes `register(subparsers: argparse._SubParsersAction) -> None`; handlers return `int` exit codes. `cli.py` imports and calls each `register`; it never re-implements those commands. Sessions 12 and 15 run in this same wave, so import their modules lazily inside `main()` and, in unit tests, monkeypatch fake `register` functions. Full command list: `validate, preflight, plan, approve, apply, verify, evidence, status, copy-out, run-notebook, collaborator`.

## Known issues
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `plan` supports `--snapshot <file>` (offline) and live mode; writes plan.json/plan.md to the run folder; exit 20 on fixed drift.
2. `approve --plan-id [--comment] [--allow-destructive]` writes approval.json as the current user (offline path, D1).
3. `apply --plan-id [--approved-plan-sha256 <sha>] [--allow-destructive]` runs the gate then the executor. D1: the job passes `approved_plan_sha256` as a job parameter on run 2 and the gate uses the run's triggering principal; without it the gate reads approval.json; exit 30 when neither approves the plan.
3a. Remove the "Build 2" placeholders in `cli.py` (the `evidence`, `copy-out`, `collaborator`, `verify` stub table) and replace them with the `register` calls.
4. `preflight` writes preflight_report.json/.md.
5. Unit tests for argument parsing and exit-code mapping using monkeypatched module functions.

## Acceptance Criteria
- [ ] CLI tests pass; `cleanroomsdk --help` lists all 11 commands in the contract list (with the real modules installed after the wave integrates).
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
- Sessions 13 and 14 (wave 1-2/1-3): `evidence.cli.register`, `runs.cli.register`.
- Sessions 12 and 15 (same wave): `kit.cli.register`, `verify.cli.register` by contract only.
