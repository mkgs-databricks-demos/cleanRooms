# Session 16: `cleanroom-operator` Genie skill

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-09

## Scope
Write the `cleanroom-operator` skill (L200-F), moved into Build 1 by D2: a `SKILL.md` plus small helper scripts that call only the wheel CLI, never clean room APIs, and never approve on anyone's behalf. Add an offline test that checks the skill (D5 offline check).

## Context
- Read first: `docs/design/L200-F_genie_skills.md`, `docs/plans/INDEX.md` D1, D2, D5, and the CLI contract tables in plans 08, 12, 13, 14, 15 (command names and flags). The skill is interactive tooling at the edge; nothing in `src/cleanroomsdk/` may import it.
- Run tests with `scripts/run_tests.sh`.

## Known issues
- **D1:** run 2 of `cleanroomsdk_deploy` takes job parameter `approved_plan_sha256`, and the principal who starts run 2 is the approver. The skill may start run 2 only when the current user (a) is listed in the manifest's `approval.approvers`, (b) explicitly states they approve the exact `plan_sha256` shown, and (c) is not the plan author when `separation_of_duties` is on. Otherwise it stops and names who can approve. It never writes `approval.json` itself (`cleanroomsdk approve` is run by the approver).
- Exit codes to translate: 0 ok, 10 validation, 20 fixed drift (never "fix" by applying; explain the fixed setting), 30 approval, 40 retryable remote (suggest retry), 50 partial apply (re-run resumes).
- Status board comes from `cleanroomsdk status --json` (session 13).

## Tasks
1. `skills/cleanroom-operator/SKILL.md`: front matter (`name: cleanroom-operator`, description with triggers "deploy / update / status of a clean room"); workflow: validate → preflight → plan (summarize `plan.md`, surface fixed drift) → approval step per D1 → apply/run 2 → verify → evidence → status board; exit-code table; a "Never does" section (write approvals, apply without one, call clean room APIs, edit fixed settings).
2. `skills/cleanroom-operator/scripts/`: thin wrappers (`plan_summary.py`, `status_board.py`, `explain_exit.py`) that shell out to `cleanroomsdk` and format output.
3. `tests/unit/test_operator_skill.py`: parses `SKILL.md` front matter; asserts every `cleanroomsdk <cmd>` it mentions is in the CLI contract list (`validate, preflight, plan, approve, apply, verify, evidence, status, copy-out, run-notebook, collaborator`); asserts scripts import no `databricks.sdk` clean room clients; asserts the "Never does" section names approvals.

## Acceptance Criteria
- [ ] `test_operator_skill.py` passes.
- [ ] No file under `skills/cleanroom-operator/` calls `w.clean_rooms`, `clean_room_assets` or `grants` directly.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `skills/cleanroom-operator/**`
- `tests/unit/test_operator_skill.py`

## Dependencies
- Session 13: `status` command contract.
- Session 14: `copy-out` / `run-notebook` contract.
- Session 07: apply behavior and exit codes.
