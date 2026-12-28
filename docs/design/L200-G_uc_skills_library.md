# Clean Rooms SDK — L200-G: Unity Catalog skills library

**Matthew Giglia | Field Engineering** · Version 0.2-draft · December 28, 2026 (decisions D13-D19 confirmed) · Parent: [L200-F Genie skills](L200-F_genie_skills.md) · Plans: Build 3 in [docs/plans/INDEX.md](../plans/INDEX.md)

## Goal
Installing the SDK also installs its skills into a Unity Catalog skills library, in a catalog and schema the installer chooses. Anyone with the right Unity Catalog privileges can then use the SDK from Genie One: author a manifest, check a room's status, plan and (after a human approval) apply, run room notebooks, copy results out and answer audit questions. This includes the OQ demonstration rooms.

## Principles (carried over from L200-F)
1. Skills call the SDK and explain its results. They never call clean room, asset or grant APIs directly.
2. Skills never pass the approval gate on anyone's behalf (D1). Approval stays a human action (D13).
3. The SDK runtime contains no agent calls (L100 §5.3). Skills are a layer on top, installed alongside the wheel.
4. Everything a skill needs to know about a deployment (catalog, job ids, volumes, warehouse) is filled in at install time. No skill text hard-codes an environment.
5. Read-only questions are answered from governed tables with SQL, so they work even where actions are not available.

## Platform facts this design depends on
| Fact | Source |
|---|---|
| A skill is a Unity Catalog securable `catalog.schema.skill`, governed with volume privileges | Docs: Govern skills |
| Publish needs `USE CATALOG`, `USE SCHEMA`, `CREATE VOLUME` on the schema; updating needs `WRITE VOLUME` with `READ VOLUME` | Docs: Govern skills |
| Use needs `USE CATALOG`, `USE SCHEMA` and `READ VOLUME` (on the skill, or on the schema) | Docs: Govern skills, Skills in Genie One |
| Only the skill owner or a principal with `MANAGE` can change a skill's grants | Docs: Govern skills |
| The schema must exist, be in a standard (not foreign) catalog and resolve to managed storage | Docs: Govern skills |
| Skills hold text files only; up to 50 files or folders, 3 folders deep | Docs: Skills in Genie One |
| Up to 100 skills can be active in a Genie One chat | Docs: Skills in Genie One |
| Requires the account preview "Enhanced Unity AI Gateway" and the workspace preview "Unity Gateway skills in Genie" | Docs: Skills in Genie One |
| No bundle (DAB) or Terraform resource for skills; publish through the API | Earlier verification (Oct 2026) |
| Publish flow: `create_skill(parent="schemas/<cat>.<sch>", skill_id, Skill(...))`, upload files to `/Skills/<cat>/<sch>/<skill>/...` with the Files API, then `finalize_skill(name="skills/<cat>.<sch>.<skill>")` | Earlier verification on databricks-sdk 0.154.0 |
| The serverless default databricks-sdk lacked `w.ai_gateway` on 2026-12-13, so the publisher must install a newer SDK | Checked 2026-12-13 |
| Skills reach other metastores only through Delta Sharing (read-only) or Marketplace | Docs: Create and share skills |
| Genie Code reads UC skills, but only those the user has switched on (Customizations > Skills; a newly published skill shows as off; per user; no API to switch it on). A Genie Code job task can still load a skill that is off through the Skills MCP `load_skill` tool | Tested 2026-12-20; UC skills listed in Genie Code 2026-12-28 |
| A plain `DROP SCHEMA` (no CASCADE) on a schema that holds only skills succeeds and deletes the skills | Tested 2026-12-22 |

## Action channel (D14)
Genie One reads skills, runs SQL and runs code in a sandbox under the user's permissions (code execution is Beta). The docs do not say whether that sandbox can install the wheel and call workspace APIs, or whether Genie One can start a job. **Decision (D14):** actions that change state or start room work (preflight, plan, apply, run-notebook, copy-out, evidence) use channel A; channel B is allowed only for `validate` and read-only commands (`status`). **P3** steps 6 and 7 confirm this before sessions 36 and 37 start; if P3 shows Genie One cannot start a job, D14 is reopened (channel C).

| Channel | Used when P3 shows | How actions run |
|---|---|---|
| A. Job (chosen for actions) | Genie One can start a job | Skills start `cleanroomsdk_deploy` (and a new `cleanroomsdk_ops` job for status, run-notebook, copy-out) with parameters; results come back from the run output and the tables in session 32. The job runs as its run-as identity, so the ops task checks that the user who started the run may act on that room (registry, session 31) before it runs any command |
| B. Sandbox (read-only and `validate` only) | The sandbox can install the wheel and reach the workspace | Skills run `cleanroomsdk validate` and `status` in the sandbox under the user's own permissions |
| C. App tools (fallback only) | Neither A nor B | A small Databricks App exposes a fixed set of SDK operations as MCP tools that Genie One connects to (separate plan; not in Build 3 scope) |
| Read-only fallback | Always | SQL over the session 32 tables; actions hand off to Genie Code, the job UI or the CLI |

## Skill set
| Skill | For | Does | Never does | Reads | Acts through |
|---|---|---|---|---|---|
| `cleanroom-author` | Room owners | Interviews the user, writes `cleanroom.yml`, runs `validate`, explains every fixed setting | Plan, apply | `cleanroom.schema.json`, examples | `validate` only |
| `cleanroom-operator` | Room owners | Preflight, plan, summarizes `plan.md`, starts apply once an approval exists, explains exit codes, status board | Write or imply approvals; apply without one | Registry, status table | Channel A (B for `validate`, `status`) |
| `cleanroom-runner` | Runners | Runs an approved room notebook, waits, copies outputs to the governed schema, explains results and suppression | Change room definition or approvals | Registry, task runs | Channel A |
| `cleanroom-auditor` | Reviewers, QA, auditors | Answers "who approved what", "what ran, when, by whom", "show evidence for run X", drafts a validation summary | Change anything | Evidence tables (session 32) | SQL only |
| `cleanroom-collaborator` | Partners | Walks a partner through the seed, kit preflight, plan, apply and notebook review | Approve analyses for them | Kit, seed README | Partner's own channel; shared with them by Delta Sharing |

`skills/cleanroomsdk-builder` stays a development skill (workspace only, never published).

## Installation
* `cleanroomsdk skills publish --catalog C --schema S [--reader P ...] [--dry-run]` renders the skill templates for one deployment and publishes them. Idempotent: an unchanged skill is skipped, a changed one is updated in place.
* Bundle 1 (`bundles/room_infra`) gets variables `skills_catalog`, `skills_schema`, `skills_readers`, `publish_skills` and a job `cleanroomsdk_skills_publish` that runs after every deploy, so the library always matches the deployed wheel.
* Genie Code uses the same UC skills (each user switches them on once). A workspace copy in `${workspace.file_path}/skills/` is written only when `skills_workspace_copy=true` (default `false`) (D17).
* Each published skill carries `skill_manifest.json`: SDK version, wheel sha256, render inputs (non-secret), source commit and file hashes. Before an action, a skill compares the deployed wheel version with its manifest and stops on a mismatch; read-only questions continue with a warning (D19).
* The skills schema resource (when the bundle creates it) has `prevent_destroy: true`, because dropping the schema deletes the skills.

## Render inputs (filled in at publish time)
| Placeholder | Example (dev) |
|---|---|
| `{{catalog}}` | `hls_fde_dev` |
| `{{skills_fqn}}` | `hls_fde_dev.cleanroomsdk_skills` |
| `{{state_volume}}` | `/Volumes/hls_fde_dev/cleanrooms` |
| `{{evidence_schema}}` | `hls_fde_dev.cleanrooms_evidence` |
| `{{deploy_job_id}}`, `{{ops_job_id}}` | from the bundle |
| `{{warehouse_id}}` | `24087b85239cacac` |
| `{{wheel_path}}`, `{{sdk_version}}` | from the bundle artifact |
| `{{target}}` | `dev` |

Rendering fails on any placeholder left unfilled, and on any value that looks like a secret.

## Privileges
| Who | Needs |
|---|---|
| Installer (deploy identity) | `USE CATALOG`, `USE SCHEMA`, `CREATE VOLUME` on the skills schema; becomes owner of each skill (so it can grant `READ VOLUME`) (D16) |
| Skill managers (optional `skills_managers`) | `MANAGE` on each skill, granted by the publisher, so a person can fix grants without the deploy identity (D16) |
| Every skill user | `USE CATALOG`, `USE SCHEMA` on the skills schema; `READ VOLUME` on each skill (granted by the publisher to `skills_readers`) |
| Auditor users | `SELECT` on the evidence schema |
| Operator and runner users | `CAN_MANAGE_RUN` on the deploy and ops jobs (channel A), and a role for the room in the registry (checked by the ops task); for channel B read-only commands, the clean room read privileges the CLI needs; runners also `EXECUTE CLEAN ROOM TASK` on the room |
| Approvers | Unchanged (D1): a separate principal triggers run 2 |
| Partners | A Delta Sharing recipient for the collaborator skill share |

Grants outside the skill objects themselves (catalog, schema, jobs, rooms) stay owner-only steps, as in Builds 1 and 2.

## Decisions (confirmed by the owner 2026-12-28)
| # | Decision | Decided |
|---|---|---|
| D13 | Approval in skills | No skill approves or triggers run 2. The operator skill tells the approver what to check (plan summary, actions, manifest approvers, separation of duties) and where to approve (run 2 in the job UI). Not chosen: letting a skill start run 2 for a listed approver, which would make separation of duties depend on the skill's identity check and split "who approved" across two records. |
| D14 | Action channel | Channel A (jobs) for every action that changes state or starts room work; channel B (sandbox) only for `validate` and read-only commands; read-only SQL always available; channel C only if P3 shows A is not possible (then D14 is reopened). The ops task checks the starting user's room role before running a command. P3 steps 6 and 7 confirm before sessions 36 and 37. |
| D15 | Skills location | `skills_catalog` and `skills_schema` are required variables with no default outside dev; dev uses `hls_fde_dev.cleanroomsdk_skills`. The bundle creates the schema only when `create_skills_schema=true`, and then with `prevent_destroy: true`. Not the `cleanrooms` state schema (keeps skill `READ VOLUME` grants apart from run-record volumes). |
| D16 | Skill owner | The deploy identity (dev: the deploying user; tst/prd: the bundle run-as identity; with D20 option A, the tst owner is the user). Optional `skills_managers` principals get `MANAGE` on each skill so a person can fix grants. No ownership transfer. |
| D17 | Genie Code | Genie Code uses the published UC skills (each user switches them on once). The workspace copy is optional (`skills_workspace_copy`, default `false`) for places where switching them on is a hurdle; both at once show two skills with the same name. |
| D18 | Naming | `cleanroom-*` (`cleanroom-author`, `-operator`, `-runner`, `-auditor`, `-collaborator`); skill ids follow the UC skill name rules checked by the renderer. The repo's workspace skills `skills/cleanroom-operator` and `skills/cleanroom-collaborator` are removed when sessions 36 and 37 port them; `skills/cleanroomsdk-builder` stays workspace-only. |
| D19 | Version lock | Each skill compares the deployed wheel version with its `skill_manifest.json`. On a mismatch it stops before any action and tells the user to republish; read-only questions (status, evidence SQL) continue with a warning. The auditor skill (SQL only) always warns, never stops. |

## Testing
* Offline: render every skill with fixture inputs; check text-only, file and depth limits, front matter, no unfilled placeholders, no forbidden API calls (as `tests/unit/test_operator_skill.py` does today), allowed commands per skill.
* Live (dev): publish to a scratch schema, read each skill back as a principal with only `READ VOLUME`, republish unchanged (no-op), change one file (update), then remove the scratch skills.
* Acceptance (owner, interactive): in Genie One, the scripted questions in plan 38 against the demo room.
