# Session 16 (wave 1-4): `cleanroom-operator` Genie skill

Run 118816615249171 (job 728432313155127, task w1-4_session) · mode edit · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Scope
Write `skills/cleanroom-operator` (SKILL.md plus helper scripts that call only the wheel CLI; D1 approval rules; never approves) and the offline test `tests/unit/test_operator_skill.py`.

## Changes
* `skills/cleanroom-operator/SKILL.md` (new)
  * Front matter: `name: cleanroom-operator`; the description carries the triggers "deploy / update / status of a clean room".
  * "Commands you may run" lists the 11 contract commands: validate, preflight, plan, approve (the approver runs it), apply, verify, evidence, status, copy-out, run-notebook, collaborator (explain only). The only other action allowed is starting `cleanroomsdk_deploy` run 2.
  * Workflow: validate → preflight → plan (summary and fixed drift) → approval (D1) → apply / run 2 → verify → evidence → status board. Optional steps: run-notebook and copy-out.
  * D1 rules:
    * Policy `required: false` skips the gate.
    * Otherwise the skill starts run 2 with `approved_plan_sha256` only when all three hold: the user is in `approval.approvers`; the user explicitly approves the exact `plan_sha256`; and the user is not the plan `author` when `separation_of_duties` is on.
    * If any condition fails, the skill stops and names who can approve.
    * It never writes `approval.json` and never runs `approve` for someone else.
  * Exit-code table for 0, 10, 20, 30, 40 and 50. Exit 20 is never "fixed" by applying; exit 50 resumes.
  * "Never does" section: approvals, apply without approval, direct clean room / asset / grant APIs, fixed settings, permissions and secrets.
* `skills/cleanroom-operator/scripts/plan_summary.py`, `status_board.py`, `explain_exit.py` (new): standard library only. They shell out to `cleanroomsdk` (or read a saved JSON file) and format the output. The plan and status exit codes pass through.
* `tests/unit/test_operator_skill.py` (new, 11 tests). It checks:
  * the front matter and triggers
  * that every `cleanroomsdk <cmd>` in SKILL.md and the scripts is in the CLI contract, and that the commands table lists exactly the contract
  * forbidden patterns (`w.clean_rooms`, `.clean_rooms.`, `clean_room_assets`, `clean_room_task_runs`, `.grants.`, `databricks.sdk`, `WorkspaceClient`, `GRANT ... ON CLEAN ROOM`) in every skill file
  * that the scripts import only the standard library
  * that "Never does" names approvals and approval.json
  * that the D1 terms are present
  * that `src/` never references the skill
  * that the exit codes match `cleanroomsdk.errors.ExitCode` and the SKILL.md table
  * the plan_summary and status_board rendering, plus the subprocess argv, which must start with `cleanroomsdk` (monkeypatched)

## Decisions and assumptions
* `cleanroomsdk plan --json` output shape (session 08, same wave) is unknown. `plan_summary.py` accepts a plan dict, `{"plan": {...}}`, or `{"plan_json"|"plan_path": <file>}`, and also reads a `plan.json` file directly (the session 06 `Plan.to_dict` shape).
* `cleanroomsdk status --json` is a JSON list of `CollaboratorStatus.as_dict()` rows (session 13 `board_to_json`). The flags `--room --manifest --catalog` are required.
* Run 2 is started through the job `cleanroomsdk_deploy` in `bundles/room_infra` (session 09). The SKILL.md does not hard-code a CLI invocation for it, because the job id and the resource key are resolved at deploy time.

## Checks
* `scripts/run_tests.sh tests/unit/test_operator_skill.py -k operator`: 11 passed.
* `scripts/run_tests.sh` (whole wave working tree): exit 0, 346 passed. An earlier run in this session reported 21 failed and 324 passed. Every failure line I could see was in `tests/unit/test_cli.py` (session 08) with `module 'cleanroomsdk.verify.cli' has no attribute 'register'`: session 15 was still writing in parallel. I did not see all 21 failure lines. The rerun passed.
* Acceptance grep: no `w.clean_rooms`, `clean_room_assets` or `.grants.` under `skills/cleanroom-operator/`.
* `bundle validate`: not applicable (no YAML touched). No live API calls.

## Requests for other sessions
None.

## Files modified
`skills/cleanroom-operator/SKILL.md`, `skills/cleanroom-operator/scripts/{plan_summary,status_board,explain_exit}.py`, `tests/unit/test_operator_skill.py` (all new).
