# Session 36: `cleanroom-author` and `cleanroom-operator` skills, and the ops job

**Build 3, wave 3-2 · mode: edit · depends on: 31, 32, 33; manual prerequisite P3 (action channel D14) · owned paths: `skills/templates/cleanroom-author/**`, `skills/templates/cleanroom-operator/**`, `bundles/room_infra/resources/cleanroomsdk_ops.job.yml`, `bundles/room_infra/src/ops_task.py`, `tests/unit/test_skill_author*.py`, `tests/unit/test_skill_operator*.py`**

## Work
1. `cleanroom-author` (new): interviews the user (room type, region and residency zone, egress, partners, assets, outputs), writes `cleanroom.yml`, runs `cleanroomsdk validate --json`, explains every fixed setting and rule A01–A15 in plain language, and points to the example seeds (`examples/demo_oq/seed`) for test data. Never plans or applies.
2. `cleanroom-operator` (port of `skills/cleanroom-operator` to `templates/`, rewritten for the D14 channel):
   * Resolves a room from the registry (session 31) by name, so "status of the demo room" needs no variables.
   * Status and history from the session 32 tables (SQL); preflight and plan through the channel; summarizes `plan.md`, destructive actions, fixed drift and the `plan_sha256`.
   * D13: never approves or triggers run 2. Tells the user who may approve (manifest approvers, separation of duties) and how.
   * After an approval exists, starts apply through the channel and reports the result and exit code.
3. Ops job `cleanroomsdk_ops` (channel A only): one parameterized wheel task (`command` in `status`, `preflight`, `plan`, `verify`, `evidence`, `run-notebook`, `copy-out`; `room`; extra arguments) so a skill can run SDK commands as a job. `apply` stays in `cleanroomsdk_deploy` (approval gate). The command list is an allow-list in `ops_task.py`.
4. Both skills: allowed-command tables and forbidden-API checks, as `tests/unit/test_operator_skill.py` does today.

## Done when
* Rendered skills pass `validate_skill` and their command and forbidden-pattern tests; the ops task rejects any command outside its allow-list; `bundle validate --strict` passes; `run_tests.sh` passes.
