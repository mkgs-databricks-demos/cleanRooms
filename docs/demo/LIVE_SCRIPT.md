# Live two-party clean room script (creator and collaborator)

A clean room built from scratch during the call with the `cleanroomsdk` SDK: the **Creator** creates the room in one workspace and metastore, the **Collaborator** joins from a different workspace on a different metastore (and region), adds its own table, runs the analysis and reads the result. Both talk tracks are included. Share this file with the Collaborator.

* Live room: `crsdk_demo_20261214_live` (new on the call). Rehearsal and fallback room: `crsdk_demo_20261213_live` (created 2026-12-13 with the same steps).
* Creator notebook: [`examples/demo_oq/live/creator_live`](../../examples/demo_oq/live/creator_live). Collaborator notebook: the kit notebook `src/cleanroomsdk/kit/templates/collaborator_setup`.
* Collaborator manifest: [`examples/demo_oq/live/partner_a.live.collaborator.yml`](../../examples/demo_oq/live/partner_a.live.collaborator.yml) (rehearsal: `partner_a.rehearsal.collaborator.yml`).
* Room definition: [`examples/demo_oq/cleanroom.yml`](../../examples/demo_oq/cleanroom.yml). Data: [`examples/demo_oq/seed`](../../examples/demo_oq/seed/README.md).
* Pre-staged material (approval gate, negative tests, the same-metastore room) stays in [RUNBOOK.md](RUNBOOK.md); this script replaces its segments 1, 3 and 4 with a live build.

## Roles and what each side owns

| | Creator | Collaborator (`partner_a`) |
|---|---|---|
| Workspace / metastore | Creator's own (AWS us-east-1) | Collaborator's own, different metastore (AWS us-west-2) |
| Contributes | `study.cohort`, `study.cohort_summary`, volumes `study.files`, `study.jars`, notebooks `overlap`, `read_files`, `jar_greet` | `study.reference_features` |
| Runs notebooks | No (refused by the platform) | Yes, the only runner |
| Reads results | Run history and audit events | The output tables of its own runs |

## Before the call

### Collaborator, once (about 10 minutes, any time before the call)
1. **Git folder.** In your workspace: Workspace > Create > Git folder, URL `https://github.com/mkgs-databricks-demos/cleanRooms`, branch `main`. You need read access to the repository.
2. **Seed your table.** Open `examples/demo_oq/seed/partner_a_seed.sql` from the Git folder in the SQL editor, enter your catalog for `catalog` (any catalog you can create a schema in), run all. The last query shows `feature_rows = 20`, `weight_total = 10.5772`. It is idempotent: running it again changes nothing.
3. **Sharing identifier.** Catalog > Clean Rooms > your organization name (top right) > Copy Clean Room sharing identifier, and send it to the Creator. It is `<global metastore id>:<workspace id>:<your email>`. Requires CREATE CLEAN ROOM or metastore admin. (Already sent for the rehearsal; unchanged unless you change workspace.)
4. **Privileges to check.** You own `study.reference_features` (or have SELECT and can share it). CREATE CATALOG on your metastore lets the SDK create your output catalog; without it the step is skipped and you cannot read run outputs.

### Creator, once
1. The creator data exists in `hls_fde_dev` (seeded 2026-12-13 with `examples/demo_oq/seed/creator_seed`). To show it live, run `creator_seed` with `dry_run=true`: every object is reported as existing and nothing changes.
2. Open `examples/demo_oq/live/creator_live` in the Git folder, attach serverless, fill the widgets: `room_name` = `crsdk_demo_20261214_live`, `partner_metastore_id`, `partner_workspace_id`, `partner_email` from the Collaborator's sharing identifier. Run step 0a (install) and step 0b before the call.
3. Start the SQL warehouse `24087b85239cacac` so step 11 is warm.

### Collaborator, 8:45 on the day
1. In the Git folder, open `src/cleanroomsdk/kit/templates/collaborator_setup` and attach serverless. Widgets appear only after the cell that creates them has run once.
2. Run the first code cell once: it creates the `wheel_path` widget and installs nothing while it is empty. Set `wheel_path` to the Git folder root, for example `/Workspace/Users/<you>/cleanRooms`, and run the first cell again: it installs the SDK from source and restarts Python.
3. Run the second code cell once: it creates the other widgets. Set them (they keep their values):
   * `room_name`: `crsdk_demo_20261214_live`
   * `alias`: `partner_a`
   * `manifest_path`: `<Git folder root>/examples/demo_oq/live/partner_a.live.collaborator.yml`
   * `catalog`: the catalog you used in the seed
   * `same_metastore`: `false`; `target`: `dev`
4. Stop there. The remaining cells wait until the room exists (live step 6).

## Live script (about 25 minutes)

Timings are cumulative. **C** = Creator, **P** = Collaborator.

### 1. What we are about to build (C, 0:00-2:00)
*C talk track:* "Two organizations want to answer one question with both their data, without either side seeing the other's rows. A clean room is a neutral, serverless space they both see: each side shares data and code into it, and only approved code runs there. We will build one from nothing now, with the SDK, across two workspaces on two different metastores. Everything the room will contain is written down in one file, the manifest."

*Show:* `examples/demo_oq/cleanroom.yml`: name, cloud and region, `egress: restricted`, `shared_output: true`, one collaborator `partner_a` identified only by its sharing identifier, the creator's 7 assets, `runners: [partner_a]` on every notebook, no auto-approval rules, the per-environment approval policy.

### 2. Validate and preflight (C, 2:00-5:00) - creator_live steps 1 and 2
*C does:* run step 1, then step 2. *Expected:* `OK` from validate with the list of settings that are fixed after create; preflight `Result: PASS`, 0 errors, checks A05 and P01-P09 all pass.

*C talk track:* "Validate is offline: it checks the manifest against our rules before we touch the platform. Preflight is live: do I hold CREATE CLEAN ROOM, is Delta Sharing on, is serverless available, do the tables and volumes exist and can the owner read them, does the workspace compliance profile match what we expect, and does every JAR match its pinned sha256. If any of these fails, nothing is created."

### 3. Plan (C, 5:00-7:00) - step 3
*C does:* run step 3. *Expected:* 9 actions, 0 destructive: create the room, add 7 assets, create the output catalog. The `plan_sha256` is printed.

*C talk track:* "The plan is deterministic: the same manifest and the same live state always produce the same plan and the same hash. In test and production, an approver who is not me signs off on this exact hash before the next step can run; here, in development, the policy allows me to go straight on. You saw the approval gate stopping a run earlier."

### 4. Apply: create the room (C, 7:00-11:00) - step 4, then step 5
*C does:* run step 4 (3-4 minutes). While it runs, open Catalog > Clean Rooms in the creator workspace. Then run step 5. *Expected:* `apply ok ... counts={'applied': 9}`, `output_catalog=created`; step 5 shows status ACTIVE, two collaborators (creator on us-east-1, partner_a on us-west-2), egress RESTRICTED_ACCESS, 7 assets ACTIVE owned by creator, re-plan actions 0.

*C talk track:* "The SDK is now creating the central room, inviting partner_a by its sharing identifier, adding our seven assets and creating our output catalog. Each step is recorded in a run record. The second plan finding nothing to do is our proof that the live room matches the file."

*P does (at the same time):* Catalog > Clean Rooms in your workspace. *Expected:* `crsdk_demo_20261214_live` appears; open it and show Collaborators and the creator's assets (names and metadata only).

*P talk track:* "There is no invitation to click: because the creator named my metastore, the room appears in my catalog. I can see what they shared, by name and description, but not their rows. My side of the room is empty until I add something."

### 5. The kit and the status board (C, 11:00-12:30) - steps 6 and 7
*C does:* run step 6 (prints the kit README: room, region, egress, the partner alias), then step 7. *Expected:* status board `creator` 7 assets, joined; `partner_a` 0 assets, not joined.

*C talk track:* "The kit is what we hand the partner: which room, which region, what egress, and their alias. The status board shows partner_a hasn't contributed anything yet. Over to the partner."

### 6. The collaborator joins with the SDK (P, 12:30-17:30) - kit notebook steps 1-4
*P does:* run the second code cell again (it reads the widgets), then the remaining cells of `collaborator_setup` in order.
1. Load cell: prints `partner-side room: crsdk_demo_20261214_live`.
2. Step 1 preflight: every line `ok` (room visible and ACTIVE, not CSP_MISMATCH, alias, MANAGE, `<catalog>.study.reference_features` readable).
3. Step 2 plan: adds the output catalog `crsdk_demo_20261214_live_partner_a_output` and the asset `partner_a.study.reference_features`; no grants.
4. Step 3 apply: prints the status and counts, `output_catalog: created` (or `skipped_quota`), and the run record path. Then in the room page: the new asset shows ACTIVE (allow 1-2 minutes).
5. Step 4 pending reviews: expected `no pending reviews`.

*P talk track:* "I use the same SDK from my side, with a manifest that only lists what I contribute: one table. Preflight checks that I can see the room and own what I'm about to share. The plan shows exactly two things will happen. Apply shares my table into the room under my alias, `partner_a`; the creator's notebooks will read it as `partner_a.study.reference_features`, never knowing my catalog name. Nothing waits for my review because the platform auto-approves notebooks from the other party when I am the one who runs them; the SDK reports that default rule rather than hiding it."

*C does:* re-run step 7. *Expected:* `partner_a` 1 asset, joined.

### 7. The creator cannot run it (C, 17:30-18:30) - step 8
*C does:* run step 8. *Expected:* refused, "Caller collaborator is not permitted to run this notebook" (OQ 2.4).

*C talk track:* "The notebook says partner_a is its only runner, and the platform enforces it: I wrote the analysis, but I can't execute it against the partner's data."

### 8. The collaborator runs the analysis (P, 18:30-22:00)
*P does:* in a new cell at the end of `collaborator_setup`, run:

```python
from cleanroomsdk.cli import main as crsdk
crsdk(["run-notebook", "--room", room_name, "--notebook", "overlap", "--param", "min_cell_size=11", "--wait-minutes", "15"])
```

Fallback: room page > Notebooks > `overlap` > Run, parameter `min_cell_size` = `11`. *Expected:* SUCCESS in about 1-2 minutes.

Then read the result (your output catalog appears under Shared catalogs):

```python
run = max((r for r in w.clean_room_task_runs.list(clean_room_name=room_name)
           if r.notebook_name == "overlap" and r.output_schema_name), key=lambda r: r.start_time)
out_catalog = f"{room_name}_partner_a_output"
print("output:", out_catalog, run.output_schema_name, "etag", run.notebook_etag)
display(spark.table(f"{out_catalog}.{run.output_schema_name}.overlap_counts"))
```

*Expected:* 4 rows (region x sex), each `cohort_n` at least 11, `partner_feature_count` = 20, `partner_weight_total` = 10.5772, `min_cell_size` = 11.

*P talk track:* "The notebook joined the creator's cohort summary with my reference table inside the room. Neither of us gave the other our rows. Small cells below 11 are suppressed in the code itself. The output lands in my output catalog, readable only by me as the runner, and it expires after 30 days unless I copy it."

Optional, copy it out with lineage (needs a schema `<catalog>.study_results` you can create):

```python
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.study_results")
crsdk(["copy-out", "--room", room_name, "--from-catalog", out_catalog, "--from-schema", run.output_schema_name,
       "--to", f"{catalog}.study_results", "--etag", run.notebook_etag, "--catalog", catalog, "--target", "dev"])
```

*Expected:* `copied`, then `SHOW TBLPROPERTIES <catalog>.study_results.overlap_counts` lists `cleanroomsdk.room`, `cleanroomsdk.etag`, `cleanroomsdk.run_id`, `cleanroomsdk.source`.

Optional, run `read_files` the same way (reads the creator's reference files inside the room).

### 9. What the creator sees (C, 22:00-25:00) - steps 9, 10, 11
*C does:* run step 9 (runs: `overlap`, runner `partner_a`, SUCCESS, etag), step 10 (events: `CLEAN_ROOM_CREATED` by creator, then the partner's run started and completed), step 11 (evidence pack path and hashes).

*C talk track:* "I can't see the partner's result, but I can see that the approved version of my notebook ran, who ran it, when and whether it succeeded, from the room's run history and from the platform's own audit table. The evidence pack ties it together with hashes: the manifest, the room as it is now, every asset, every run, the grants, the audit events, so a reviewer can trace each run to an approved definition."

### 10. Close (C, 25:00)
*C talk track:* "From nothing to a two-organization analysis, across metastores and regions, every step scripted, checked before it ran, and recorded. Settings that must not change, like the region, egress and who the collaborators are, can't be changed later: the plan stops on them."

## If something goes wrong

| Symptom | What to do |
|---|---|
| Preflight fails on the creator side | Read the failing check id; do not continue. Switch to the rehearsal room `crsdk_demo_20261213_live` (steps 5-11 work on it with `room_name` changed). |
| Apply is slow | Keep talking through the plan; apply takes 3-4 minutes. If it fails, re-run step 3 then step 4 (the plan resumes from what exists). |
| Room not visible to the Collaborator | Wait a minute and refresh Catalog > Clean Rooms; check the sharing identifier matches the widgets. Fall back to the rehearsal room. |
| Collaborator preflight fails on MANAGE | The user who runs the kit must own the partner-side room object; use that user. |
| Output catalog `skipped_quota` | The run still works; the Collaborator reads the output under Shared catalogs only if an output catalog exists, so use the rehearsal room for step 8. |
| `overlap` FAILED | Usually the partner table is not ACTIVE yet: wait, check the asset, run again. |
| `jar_greet` FAILED across metastores | Known open issue (same-metastore runs pass); show it in the same-metastore room from RUNBOOK segment 3 instead. |

## After the call

* Do not delete either `_live` room without the owner's explicit approval. Deleting a room ends the partner's access and is itself an audited event (OQ 5.7).
* Record run ids and results in `docs/sessions/` and update [coverage_matrix.md](coverage_matrix.md) only for steps that ran.

## Not verified yet (rehearsal tonight)

The collaborator steps 6 and 8 have not yet run on a second metastore with the SDK: the kit preflight, plan and apply, the SDK `run-notebook` from the partner side, and the partner-side copy-out. The 2026-12-13 rehearsal with `partner_a.rehearsal.collaborator.yml` and room `crsdk_demo_20261213_live` checks them; fix this script from its results before the call.
