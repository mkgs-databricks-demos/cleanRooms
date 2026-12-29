# 2026-12-28: confirm Build 3 decisions D13-D19 (interactive)

Branch `mg-genie-project-memory-refresh`. Docs only; no code or bundle YAML changed.

## Problem
L200-G (Build 3, Unity Catalog skills library) listed seven decisions as "to confirm". Build 3 cannot start until they are settled, and two proposals were out of date:
* D17 assumed Genie Code cannot read UC skills. It now can, but only skills each user has switched on (UC skills listed in Genie Code on 2026-12-28).
* D15 did not account for a plain `DROP SCHEMA` deleting the skills in it (tested 2026-12-22).

## Method
For each decision: the open question, the choices, a recommendation with pros and cons. The owner agreed with every recommendation.

## Decisions (owner, 2026-12-28)
| # | Decided | Change from the 2026-12-13 proposal |
|---|---|---|
| D13 | No skill approves or triggers run 2; the operator skill says what to check and where to approve | None |
| D14 | Channel A (jobs) for every state-changing action; channel B (sandbox) only for `validate` and `status`; read-only SQL always; C only if P3 shows A is impossible | Picked now instead of after P3; P3 confirms. Added: the ops task checks that the user who started the run has a role for the room (registry) |
| D15 | `skills_catalog`/`skills_schema` required outside dev; dev ``<catalog>`.cleanroomsdk_skills`; bundle-created schema only with `create_skills_schema=true` | Added `prevent_destroy: true` on that schema; not the `cleanrooms` state schema |
| D16 | The deploy identity owns the skills | Added optional `skills_managers` (`MANAGE`, `--manager`); no ownership transfer; with D20 option A the tst owner is the user |
| D17 | Genie Code uses the published UC skills | Workspace copy is now optional (`skills_workspace_copy`, default `false`) |
| D18 | `cleanroom-*` names | Old workspace `skills/cleanroom-operator` and `skills/cleanroom-collaborator` removed in sessions 36 and 37 |
| D19 | Version lock on `skill_manifest.json` | Stops only before actions; read-only questions warn; the auditor always warns |

The ops-task room-role check (D14) was part of the recommendation's reasoning, not a separate choice; flagged to the owner.

## Files modified
* `docs/design/L200-G_uc_skills_library.md` (v0.2-draft): decisions table, platform facts, channel section, skill table, installation, privileges.
* `docs/plans/INDEX.md` (Build 3 decisions line), `34_skills_publish_cli.md`, `35_bundle_skills_install.md`, `36_author_and_operator_skills.md`, `37_runner_auditor_collaborator_skills.md`, `38_converge_build_3.md`, `P3_genie_one_skills_spike.md`.
* `README.md`, `skills/README.md`, `docs/README.md`, `PROJECT_MEMORY.md`.

## Checks
* 536 tests pass (fresh copy, unit + contract + offline integration).
* Trial merge of the branch onto `main` (`04b0ac1`, PR #11): no conflicts.

## Still open
* P3: Genie One can start a job (else D14 is reopened); a second user can switch on and load a UC skill (D17).
* Before the build: retarget the build job and add the Build 3 waves to `waves.json` (it still lists Build 2 waves and the old `skills/cleanroom-operator` paths).
