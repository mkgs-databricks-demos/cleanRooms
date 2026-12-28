# Session 36: `cleanroom-author` and `cleanroom-operator` skills, and the ops job

**Build 3, wave 3-2 · mode: edit · depends on: 31, 32, 33; manual prerequisite P3 (confirms action channel D14) · owned paths: `skills/templates/cleanroom-author/**`, `skills/templates/cleanroom-operator/**`, `bundles/room_infra/resources/cleanroomsdk_ops.job.yml`, `bundles/room_infra/src/ops_task.py`, `tests/unit/test_skill_author*.py`, `tests/unit/test_skill_operator*.py`, `skills/cleanroom-operator/**` (removal), `tests/unit/test_operator_skill.py`, `skills/README.md`, `docs/demo/LIVE_SCRIPT.md`, `docs/demo/GENIE_LIVE_SCRIPT.md` (skill references only)**

Decisions applied (L200-G): D13, D14, D18, D19.

## Work
1. `cleanroom-author` (new): interviews the user (room type, region and residency zone, egress, partners, assets, outputs), writes `cleanroom.yml`, runs `cleanroomsdk validate --json`, explains every fixed setting and rule A01–A15 in plain language, and points to the example seeds (`examples/demo_oq/seed`) for test data. Never plans or applies.
2. `cleanroom-operator` (port of `skills/cleanroom-operator` to `templates/`, rewritten for D14: channel A for preflight, plan and apply; channel B only for `validate` and `status`):
   * Resolves a room from the registry (session 31) by name, so "status of the demo room" needs no variables.
   * Status and history from the session 32 tables (SQL); preflight and plan through the channel; summarizes `plan.md`, destructive actions, fixed drift and the `plan_sha256`.
   * D13: never approves or triggers run 2. Tells the user who may approve (manifest approvers, separation of duties) and how.
   * After an approval exists, starts apply through the channel and reports the result and exit code.
3. Ops job `cleanroomsdk_ops` (channel A only): one parameterized wheel task (`command` in `status`, `preflight`, `plan`, `verify`, `evidence`, `run-notebook`, `copy-out`; `room`; extra arguments) so a skill can run SDK commands as a job. `apply` stays in `cleanroomsdk_deploy` (approval gate). The command list is an allow-list in `ops_task.py`. Because the job runs as its run-as identity (D14), `ops_task.py` first checks that the user who started the run has a role for that room in the registry (session 31) that allows the command, and exits with a clear error otherwise.
4. Both skills: allowed-command tables and forbidden-API checks, as `tests/unit/test_operator_skill.py` does today.
5. Version lock (D19): before any action, compare the deployed wheel version (from the ops or deploy job's wheel, or `cleanroomsdk --version` in channel B) with `skill_manifest.json`; on a mismatch stop and tell the user to republish. Read-only answers continue with a warning.
6. Naming (D18): remove `skills/cleanroom-operator/` once the template replaces it; move its checks in `tests/unit/test_operator_skill.py` to the rendered template (or delete the file if session 33 already ported them); update `skills/README.md` (operator and collaborator now published as UC skills, `cleanroomsdk-builder` stays workspace-only) and the skill references in the two demo scripts.

## Done when
* Rendered skills pass `validate_skill` and their command and forbidden-pattern tests; the ops task rejects any command outside its allow-list and any user without a room role; a version-mismatch test stops an action and only warns on a status question; `bundle validate --strict` passes; `run_tests.sh` passes.
