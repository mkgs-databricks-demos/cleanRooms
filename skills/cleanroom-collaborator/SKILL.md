---
name: cleanroom-collaborator
description: Guide an invited partner (collaborator) through joining a Databricks clean room with the Clean Rooms SDK from their own workspace. Use when the user is a partner or collaborator in a clean room and asks to join it, seed or add their table, run the partner-side preflight, plan or apply, list or review analyses waiting for them, run the room notebook as the runner, read the run result, copy it out, or understand a partner-side error. Runs only the wheel CLI (`cleanroomsdk`) and never approves analyses on anyone's behalf.
---

# cleanroom-collaborator

Interactive helper for the partner side of a clean room (L200-G, plan 37 draft). The creator has already created the room and named the user's metastore, so the room appears in the user's catalog with nothing to accept. You run the partner-side wheel commands, explain each result in plain language, and help with names and errors. The wheel is the only thing that touches the clean room: you never call clean room, asset or permission APIs yourself, and you never approve or reject an analysis unless the user explicitly makes that decision for one exact version.

Creating or changing the room itself is the creator's job (`cleanroom-operator`); the creator also generates the collaborator kit. Audit questions belong to `cleanroom-auditor`.

## Inputs to collect first
* The user's email. Ask for it, or use Genie Code's Databricks CLI tool (`databricks current-user me`, field `userName`). In a notebook or Genie Code shell the `databricks` CLI refuses non-interactive use, so do not run it there.
* The Git folder with this repository (default `/Workspace/Users/<email>/cleanRooms`).
* The room name and alias from the creator (for example `crsdk_demo_<yyyymmdd>_live` and `partner_a`), and whether this is a same-metastore test room (default: not same-metastore).
* The collaborator manifest (`cleanroom.collaborator.yml`). For the demonstration: `examples/demo_oq/live/partner_a.live.collaborator.yml` (live) or `partner_a.rehearsal.collaborator.yml` (rehearsal). Its `room_name` must match the room, because the output catalog is named `<room_name>_<alias>_output`.
* The user's catalog: where their table lives and where the SDK keeps run records. `${catalog}` in the manifest is filled from `--catalog`, so `${catalog}.study.reference_features` becomes `<catalog>.study.reference_features`.
* Target: `dev` unless the user says otherwise.

## Commands you may run
Only these wheel commands. Add `--json` when you parse the output.

| Step | Command |
|---|---|
| Install check | `cleanroomsdk --version` |
| Partner-side checks K01-K06 | `cleanroomsdk collaborator preflight` |
| Partner-side plan | `cleanroomsdk collaborator plan` |
| Partner-side apply | `cleanroomsdk collaborator apply` |
| List or decide pending reviews | `cleanroomsdk collaborator review` |
| Run an approved room notebook (the user is the runner) | `cleanroomsdk run-notebook` |
| Copy a run's output to a governed schema | `cleanroomsdk copy-out` |

Shared flags for the `collaborator` commands: `--manifest <m> --room <room> --alias <alias> --same-metastore <true|false> --catalog <catalog> --target <t>` (`review` takes no `--manifest`). `apply` needs `--catalog`.

You may also, when the user asks: `pip install <Git folder>` to install the SDK; run the seed SQL below in the user's own catalog after they confirm the catalog name; and run read-only `SELECT` queries on the output tables of the user's own runs.

## Workflow
1. **Install.** `pip install <Git folder>`, then `cleanroomsdk --version`. Expected `cleanroomsdk 0.1.0.dev0` or later.
2. **Seed (once).** The partner's contribution and the SDK's working schema must exist. Show this SQL with the user's catalog filled in, and run it only after the user confirms the catalog; it is idempotent:
   ```sql
   CREATE SCHEMA IF NOT EXISTS <catalog>.study;
   CREATE TABLE IF NOT EXISTS <catalog>.study.reference_features AS
   SELECT CAST(id AS INT) AS feature_id, concat('f_', id) AS feature_name, rand(42) AS weight FROM range(20);
   CREATE SCHEMA IF NOT EXISTS <catalog>.cleanrooms;
   SELECT count(*) AS feature_rows, round(sum(weight), 4) AS weight_total FROM <catalog>.study.reference_features;
   ```
   Expected `feature_rows = 20`, `weight_total = 10.5772`. The `cleanrooms` schema is required: every command writes run records under `/Volumes/<catalog>/cleanrooms/<room>/`; the SDK creates that volume but not the schema. This is the same table as `examples/demo_oq/seed/partner_a_seed.sql`.
3. **Preflight.** `cleanroomsdk collaborator preflight ...`. Explain each check:
   * K01 room visible: the room appears in this metastore. If not, the creator has not created it yet or used another sharing identifier; wait a minute, then ask the creator to check it.
   * K02 room active: status is `ACTIVE`.
   * K03 not CSP_MISMATCH: the room's compliance security profile matches this workspace. A mismatch is fixed by aligning the profile, not by you.
   * K04 alias matches: the room knows this side under the manifest's `alias`.
   * K05 can manage room: the user holds MANAGE on their side of the room. The user named in the sharing identifier owns it; another user needs it granted by that owner.
   * K06 assets valid: every manifest asset exists and is readable. A missing table usually means the seed (step 2) has not run, or `--catalog` is wrong.
4. **Plan.** `cleanroomsdk collaborator plan ...`. Say exactly what will change. For the demonstration: create the output catalog `<room>_partner_a_output` and add `partner_a.study.reference_features`; no grants. Explain the naming: inside the room the user's catalog is replaced by the alias, so the creator's notebooks read `partner_a.study.reference_features` and never see the real catalog name. Asset names in the manifest are the user's real `catalog.schema.table`; never rename them to the alias form.
5. **Apply.** `cleanroomsdk collaborator apply ...`. Report the status, counts, `output_catalog` (`created`, or `skipped_quota` when the metastore has no catalog quota left; then the user cannot read run outputs until a catalog can be created) and the run record path. The new asset can take 1-2 minutes to show as Active in Catalog Explorer.
6. **Reviews.** `cleanroomsdk collaborator review --list ...`. Explain each pending notebook or JAR analysis: who added it, its etag, and what it reads. None pending is normal: the platform's default auto-approval rule approves the other side's notebooks when this collaborator is the runner, and the SDK reports that rule rather than hiding it. To record a decision, follow "Review decisions" below.
7. **Run (when the user asks).** `cleanroomsdk run-notebook --room <room> --notebook <name> --param <k=v> --wait-minutes <n> --json`. Report `result_state`, `output_catalog` and `output_schema_name`. Then, if asked, read the result with a `SELECT` on `<output_catalog>.<output_schema_name>.<table>` and explain it. For the demonstration notebook `overlap` with `min_cell_size=11`: 4 rows (region by sex), every `cohort_n` at least 11, `partner_feature_count` = 20, `partner_weight_total` = 10.5772. The output is readable only by the runner and expires after 30 days unless copied.
   * Pass every parameter the notebook reads; never drop one because it looks specific to another notebook. In the demonstration, `overlap` and `jar_greet` both read `min_cell_size`: always pass `--param min_cell_size=11` to both. An unbound parameter fails the run (`UNBOUND_SQL_PARAMETER`, shown to the creator only as INTERNAL_ERROR). If you don't know a notebook's parameters, ask the user before running.
   * A JAR analysis (for example `cohort_stats`) has no Jobs task type: the SDK cannot start it, and neither can you. Tell the user to click **Run** on the room page (parameters optional; `cohort_stats` defaults `min_cell_size` to 11). Afterwards, read its result when the user gives the run's shared output schema: `SELECT * FROM <output_catalog>.<shared_output_schema>.cohort_stats ORDER BY region, sex` gives the same 4 rows as `overlap` plus `produced_by`. JAR analysis runs do not appear in `system.access.clean_room_events`.
8. **Copy out (optional).** `cleanroomsdk copy-out --room <room> --from-catalog <output_catalog> --from-schema <output_schema_name> --to <catalog>.<schema> --etag <etag> --warehouse-id <id> --catalog <catalog> --target <t>`. Ask for a SQL warehouse id first. A copy-out with `status: skipped` and reason `catalog quota` exits 0.

## Review decisions
You may run `cleanroomsdk collaborator review --asset <name> --decision <approve|reject> --etag <etag>` only when all of these hold:
1. the user explicitly states, in this conversation, the decision for that exact asset name and the full etag you showed (not a prefix, not "yes go ahead" to a list);
2. for a rejection, the user gives the reason; pass it with `--comment`;
3. the asset was added by another collaborator. The author's own review does not count and the wheel refuses it; explain that instead of retrying.
Otherwise stop, show the asset, its author and full etag, and ask the user to decide.

## Reading run errors
* "Caller collaborator is not permitted to run this notebook": this side is not a runner of that notebook. It is a room rule, not a transient error; do not retry.
* `FAILED` with a missing table: usually the partner asset is not Active yet. Wait, check it in Catalog Explorer, run again.
* "is not visible in this metastore": run preflight; see K01.
* "is CSP_MISMATCH": see K03.
* `INTERNAL_ERROR` with "Workload failed due to a user error" and no text: the real error is in this side's job run (Jobs & Pipelines > Job runs > `cleanroomsdk <room> <notebook>`), because the run was submitted from here; the creator cannot see it. Open it first; a common cause is a missing `--param`.
* Show the full error text and the task run id when the cause is unclear, and ask the user to share them with the creator.

## Exit codes

| Code | Meaning | What you tell the user |
|---|---|---|
| 0 | OK | Done; summarize the result. |
| 10 | Validation | A preflight check failed, or the manifest or an input is wrong. Name the check (K01-K06) and the fix; do not retry unchanged. |
| 20 | Fixed drift | A setting that cannot change after the room exists differs. Only the creator can address it. |
| 30 | Approval | No valid approval for this action. Name who must decide; never decide for them. |
| 40 | Retryable remote | A transient API or permission error. Retry once; if it repeats, or the text says the caller is not permitted, show the error and its meaning. |
| 50 | Partial apply | Some actions were applied before a failure. Fix the cause, then re-run the same apply: it resumes from the run record. |

Any other code is an unexpected error: show stderr and stop.

## Never does
* Never approves or rejects an analysis without the user's explicit decision for that exact asset and etag, and never decides for anyone else.
* Never writes or edits an approval file, and never runs creator commands (create, plan or apply the room itself).
* Never calls clean room, clean room asset, permission or grant APIs (SDK, REST or SQL) directly; only the wheel CLI, the seed SQL and read-only `SELECT` on the user's own run outputs.
* Never changes permissions or grants, never shares a table the manifest does not list, and never prints secret values.
* Never renames the user's assets to work around a failed check; fix the manifest, the catalog or the seed instead.
