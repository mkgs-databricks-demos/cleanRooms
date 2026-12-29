# P3: Genie One and Unity Catalog skills spike (owner, interactive)

**Build 3 manual prerequisite for wave 3-2 (sessions 36, 37) · owner: the project owner · about 1 hour · design: [L200-G](../design/L200-G_uc_skills_library.md)**

Confirms the action channel decided on 2026-12-28 (D14: channel A for actions, channel B only for `validate` and read-only commands). Nothing here touches a `crsdk_demo_*` room.

## Steps
1. Previews: confirm "Enhanced Unity AI Gateway" (account) and "Unity Gateway skills in Genie" (workspace) are on.
2. Scratch schema: create `<catalog>.crsdk_skills_spike` with managed storage.
3. Publish: with databricks-sdk 0.154.0 or later, publish a two-file test skill (`SKILL.md` plus one script) with the create, upload, finalize flow in L200-G. Record the SDK version.
4. Read as a consumer: grant `READ VOLUME` on the skill plus `USE CATALOG`/`USE SCHEMA` to a second principal; confirm Genie One loads it for that principal and not for a principal without the grant.
5. SQL: in Genie One, have the skill run a read-only query on a demo evidence file loaded as a scratch table.
6. Sandbox (channel B): have the skill install the cleanroomsdk wheel from the bundle artifact path and run `cleanroomsdk validate --json` and `cleanroomsdk status --json` for `crsdk_demo_<yyyymmdd>`. Record whether install, workspace API calls and volume reads work.
7. Job (channel A): have the skill start a harmless job (for example `cleanroomsdk_deploy` with an invalid manifest so it stops at preflight, or a one-task scratch job) and read its result.
8. Genie Code: already known (2026-12-20, 2026-12-28): Genie Code loads UC skills the user has switched on (D17: no workspace copy by default). Confirm that the second principal from step 4 can switch the test skill on and load it, and that a principal without `READ VOLUME` cannot.
9. Delta Sharing: add the skill to a scratch share and confirm a recipient on another metastore can install it read-only (needed for `cleanroom-collaborator`).
10. Clean up the scratch schema, skill, share and job.

## Record
Write `docs/sessions/<date>_p3-genie-one-skills-spike.md` with each step's result, the chosen channel (A, B, C, or read-only only), and any limits found (file count, file types, rate limits, sandbox time limits).

## Decides
* Confirms D14 (step 7 must pass; if Genie One cannot start a job, D14 is reopened) and D17 (step 8), and decides whether plan 37's collaborator skill ships in Build 3 (needs step 9).
