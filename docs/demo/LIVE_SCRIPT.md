# Live two-party clean room script (creator and collaborator)

This script builds a Databricks clean room from nothing, live, with the Clean Rooms SDK (`cleanroomsdk`). Two people run it, each in their own Databricks workspace:

* the **Creator** (C) creates the room and shares data and analysis code into it;
* the **Collaborator** (P, for partner) is on a different workspace, metastore and region, joins the room, adds its own table, runs the analysis and reads the result.

It assumes you have never used clean rooms or the SDK. Every command is in a copy block; every step says **who** does it, **where** (terminal, SQL editor or Catalog Explorer), what to **run**, what you should **see**, and what to **say**. Share this file with the Collaborator.

* Live room (created on the call): `crsdk_demo_<yyyymmdd>_live` (live). Rehearsal and fallback room: `crsdk_demo_<yyyymmdd>_live` (rehearsal).
* Pre-staged material (approval gate, negative tests, the same-metastore room) stays in [RUNBOOK.md](RUNBOOK.md); this script replaces its segments 1, 3 and 4.
* The same demonstration driven by requests to Genie Code instead of terminal commands: [GENIE_LIVE_SCRIPT.md](GENIE_LIVE_SCRIPT.md). This file is its fallback.
* Genie Code skills for each side: the creator uses [`cleanroom-operator`](../../skills/cleanroom-operator/SKILL.md), the collaborator uses the draft [`cleanroom-collaborator`](../../skills/cleanroom-collaborator/SKILL.md). How to register and use them: [skills/README.md](../../skills/README.md).

## Clean rooms in two minutes

A **clean room** is a neutral space, run by Databricks on serverless compute, where two or more organizations combine data without either side seeing the other's rows. Each side shares tables, volumes and notebooks into the room; only notebooks that every other side has approved can run there, and only the people named as runners can run them. Results land in an output catalog that only the runner can read.

| Word | Meaning here |
|---|---|
| Workspace | A Databricks environment you log in to (one URL). Each of us uses our own. |
| Metastore | The Unity Catalog account-level store behind a workspace. Ours are different, in different AWS regions. |
| Catalog, schema, table | Unity Catalog's three-level names, e.g. `<catalog>.study.cohort`. |
| Sharing identifier | `<cloud>:<region>:<metastore uuid>:<workspace id>:<email>`. The creator needs the collaborator's to invite it. |
| Collaborator alias | The name a side has inside the room: `creator` and `partner_a`. In the room, each side's catalog is replaced by its alias, so the notebook reads `partner_a.study.reference_features`, never the real catalog name. |
| Asset | Anything shared into the room: a table, view, volume or notebook. |
| Runner | The collaborator allowed to run a notebook. Here only `partner_a`. |
| Output catalog | Where a run's result tables appear for the runner (`<room>_output` for the creator, `<room>_partner_a_output` for the partner). |
| Manifest | A YAML file that describes the room. The SDK reads it, checks it, plans the changes and applies them. |
| `cleanroomsdk` | The SDK: a command-line tool (and Python package) installed from this repository. |

What each side owns:

| | Creator | Collaborator (`partner_a`) |
|---|---|---|
| Workspace / metastore | Creator's own (AWS us-east-1) | Collaborator's own, different metastore (AWS us-west-2) |
| Contributes | Tables `study.cohort`, `study.cohort_summary`; volumes `study.files`, `study.jars`; notebooks `overlap`, `read_files`, `jar_greet`; JAR analysis `cohort_stats` | Table `study.reference_features` |
| Runs notebooks | No (the platform refuses) | Yes, the only runner |
| Sees results | Run history and audit events; the shared output of `cohort_stats` (step 8b) | The output tables of its own runs |

## How to open a terminal on serverless (both sides)

All SDK commands run in the **web terminal of a serverless notebook**. To open one:

1. In the left sidebar click **Workspace**, open your `cleanRooms` Git folder, and open any notebook in it (the steps below name one).
2. At the top right of the notebook click **Connect** and choose **Serverless**. Wait until it shows connected.
3. Click the **terminal icon** at the bottom of the notebook's right sidebar. A terminal opens at the bottom of the page, running on the same serverless compute.
4. Paste copy blocks with Ctrl+Shift+V (Cmd+V on a Mac) and press Enter.

If the terminal closes or reconnects, its variables are lost: paste your **setup block** (C-3 or P-4) again, then continue. It takes under a minute.

If the terminal icon is missing, the same steps are available as notebook cells: the creator uses [`examples/demo_oq/live/creator_live`](../../examples/demo_oq/live/creator_live.ipynb), the collaborator uses `src/cleanroomsdk/kit/templates/collaborator_setup`.

## Setup: Collaborator (once, about 15 minutes, any time before the call)

**P-1. Get the repository (Workspace).** In your workspace: left sidebar **Workspace** > **Home** > **Create** > **Git folder**. Git repository URL `https://github.com/<org>/cleanRooms`, provider **GitHub**, folder name `cleanRooms` (keep this name; the setup block assumes it). Click **Create Git folder**. Then open the folder, click the branch name at the top, and make sure `main` is checked out. You need read access to the GitHub repository.

**P-2. Create your table and the SDK's working schema (SQL editor).** Left sidebar **SQL Editor** > **+** (new query). Pick a running SQL warehouse in the drop-down at the top. Paste the block, replace both `<your_catalog>` with a catalog you can create schemas in, and click **Run all**.

```sql
-- Your contribution to the room: 20 synthetic rows, the same on every run (rand(42)).
CREATE SCHEMA IF NOT EXISTS <your_catalog>.study;
CREATE TABLE IF NOT EXISTS <your_catalog>.study.reference_features AS
SELECT CAST(id AS INT) AS feature_id, concat('f_', id) AS feature_name, rand(42) AS weight
FROM range(20);
-- Where the SDK keeps your run records (it creates one volume per room inside it).
CREATE SCHEMA IF NOT EXISTS <your_catalog>.cleanrooms;
SELECT count(*) AS feature_rows, round(sum(weight), 4) AS weight_total
FROM <your_catalog>.study.reference_features;
```

Expected last result: `feature_rows = 20`, `weight_total = 10.5772`. Running it again changes nothing. (This is the same table as `examples/demo_oq/seed/partner_a_seed.sql`, plus the `cleanrooms` schema.)

**P-3. Send your sharing identifier (Catalog Explorer).** Left sidebar **Catalog** > gear icon at the top of the Catalog pane > **Clean Rooms**. On the Clean Rooms page click your organization name (top right) > **Copy Clean Room sharing identifier**. Send it to the Creator. It looks like `aws:us-west-2:<uuid>:<workspace id>:<your email>`. Needs CREATE CLEAN ROOM on your metastore (or metastore admin). Already sent for the rehearsal; it only changes if you change workspace or user.

**P-4. Install the SDK in a terminal (Terminal).** Open `src/cleanroomsdk/kit/templates/collaborator_setup` from your Git folder, connect **Serverless**, open the terminal (see above). Paste this **setup block**, after replacing `<your_catalog>` with the catalog from P-2:

```bash
# --- Collaborator setup block: paste again whenever the terminal restarts ---
export CATALOG="<your_catalog>"
export ROOM="crsdk_demo_<yyyymmdd>_live"           # rehearsal: crsdk_demo_<yyyymmdd>_live
export ME="$(python3 -c 'from databricks.sdk import WorkspaceClient; print(WorkspaceClient().current_user.me().user_name)')"
export REPO="/Workspace/Users/$ME/cleanRooms"
export MANIFEST="$REPO/examples/demo_oq/live/partner_a.live.collaborator.yml"   # rehearsal: partner_a.rehearsal.collaborator.yml
pip install --quiet "$REPO"
cleanroomsdk --version
echo "room=$ROOM catalog=$CATALOG me=$ME"
```

Expected: `cleanroomsdk 0.1.0.dev0`, then your room, catalog and email. For the rehearsal, change `ROOM` and `MANIFEST` as the comments say (the manifest names the room, and your output catalog is named after it).

**P-5. Check your privileges.** You own `<your_catalog>.study.reference_features` (you created it in P-2). You can create schemas and volumes in `<your_catalog>`. CREATE CATALOG on your metastore lets the SDK create your output catalog; without it that step is skipped and you cannot read run outputs.

## Setup: Creator (once, plus 8:30 on the day)

**C-1. Repository (Workspace).** Open the Git folder `/Workspace/Users/<you>/cleanRooms`, check out `main` and click **Pull**.

**C-2. Creator data (nothing to do).** The creator's tables, view, volumes, files and JAR already exist in `<catalog>` (created by `examples/demo_oq/seed/creator_seed`). Optional, to show it: open `creator_seed`, set `dry_run` = `true`, **Run all**; every object is reported as existing.

**C-3. Install the SDK in a terminal (Terminal).** Open `examples/demo_oq/live/creator_live`, connect **Serverless**, open the terminal. Paste this **setup block**, after replacing `<sharing identifier>` with the one the Collaborator sent (P-3):

```bash
# --- Creator setup block: paste again whenever the terminal restarts ---
export CATALOG="<your_catalog>"
export ROOM="crsdk_demo_<yyyymmdd>_live"           # rehearsal: crsdk_demo_<yyyymmdd>_live
export WAREHOUSE_ID="<your_warehouse_id>"
export SHARING_ID="<sharing identifier>"
export ME="$(python3 -c 'from databricks.sdk import WorkspaceClient; print(WorkspaceClient().current_user.me().user_name)')"
export REPO="/Workspace/Users/$ME/cleanRooms"
export MANIFEST="$REPO/examples/demo_oq/cleanroom.yml"
# split the sharing identifier: <metastore id = cloud:region:uuid>:<workspace id>:<email>
export PARTNER_EMAIL="${SHARING_ID##*:}"; REST="${SHARING_ID%:*}"
export PARTNER_WORKSPACE_ID="${REST##*:}"; export PARTNER_METASTORE_ID="${REST%:*}"
VARS=(--var "room_name=$ROOM" --var regulated=false --var 'expected_compliance_standards=[]'
      --var "owner_principal=$ME" --var "approver_principal=$ME" --var "runner_principal=$ME"
      --var "reviewer_principal=$ME" --var "browser_principal=$ME"
      --var "partner_a_global_metastore_id=$PARTNER_METASTORE_ID"
      --var "partner_a_workspace_id=$PARTNER_WORKSPACE_ID" --var "partner_a_email=$PARTNER_EMAIL")
COMMON=(-m "$MANIFEST" -t dev --catalog "$CATALOG")
pip install --quiet "$REPO"
cleanroomsdk --version
echo "room=$ROOM partner metastore=$PARTNER_METASTORE_ID workspace=$PARTNER_WORKSPACE_ID email=$PARTNER_EMAIL"
```

Expected: `cleanroomsdk 0.1.0.dev0`, then the room and the three partner values split out of the identifier. If any partner value is empty, the identifier was pasted wrong.

**C-4. Warm the SQL warehouse (SQL Warehouses).** Left sidebar **SQL Warehouses** > the SQL warehouse (`<warehouse-id>`) > **Start**. Step 9 uses it.

**C-5. Open the tabs you will switch to.** (a) **Catalog** > gear > **Clean Rooms**; (b) a **SQL Editor** tab with the events query from step 9 pasted (not run); (c) the file `examples/demo_oq/cleanroom.yml` from the Git folder.

**C-6. Collaborator, 8:45 on the day.** Open the terminal as in P-4 and paste the setup block. Stop there until step 6.

## Live script (about 25 minutes)

Timings are cumulative. Each step: **Who**, **Where**, **Run**, **Expect**, **Say**. Both terminals must have had their setup block pasted (C-3, P-4).

### 1. What we are about to build (C, 0:00-2:00)
**Where:** the file `examples/demo_oq/cleanroom.yml` (tab C-5c). **Run:** nothing; scroll through it.

**Point at:** `name` (the room name, from a variable), `cloud: aws` / `region: us-east-1`, `egress: restricted`, `shared_output: true`; `collaborators`: one entry, `partner_a`, identified only by its sharing identifier; `assets`: our 2 tables, 2 volumes and 3 notebooks, each notebook with `runners: [partner_a]`; `auto_approval_rules: []`; `policies`: dev skips the approval gate, prd requires an approver who is not the planner.

**Say (C):** "Two organizations want to answer one question with both their data, without either side seeing the other's rows. A clean room is a neutral, serverless space they both see: each side shares data and code into it, and only approved code runs there. We will build one from nothing now, with the SDK, across two workspaces on two different metastores. Everything the room will contain is written in this one file, the manifest."

### 2. Validate and preflight (C, 2:00-5:00)
**Where:** Creator terminal. **Run:**

```bash
cleanroomsdk validate "${COMMON[@]}" "${VARS[@]}"
cleanroomsdk preflight "${COMMON[@]}" "${VARS[@]}"
```

**Expect:** validate prints the manifest, `room=crsdk_demo_<yyyymmdd>_live  type=approval  parties=2`, the line `fixed after create: name, type, package_provider, cloud, region, egress, collaborators`, then `OK`. Preflight prints `**Result: PASS** · 0 error(s), 0 warning(s)` and a table where A05 and P01-P09 all say `pass`.

**Say (C):** "Validate is offline: it checks the manifest against our rules before we touch the platform. Preflight is live: do I hold CREATE CLEAN ROOM, is Delta Sharing on, is serverless available, do the tables and volumes exist and can the owner read them, does the workspace compliance profile match what we expect, and does every JAR match its pinned sha256. If any of these fails, nothing is created."

### 3. Plan (C, 5:00-7:00)
**Where:** Creator terminal. **Run:**

```bash
export PLAN_ID="$(cleanroomsdk plan "${COMMON[@]}" "${VARS[@]}" --json | python3 -c 'import sys, json; print(json.load(sys.stdin)["plan_id"])')"
echo "PLAN_ID=$PLAN_ID"
cat "/Volumes/$CATALOG/cleanrooms/$ROOM/plans/$PLAN_ID/plan.md"
```

**Expect:** `PLAN_ID=<date>T<time>Z_<6 hex>`, then the plan: 10 actions, 0 destructive. Phase 0 creates the room; phase 2 adds `creator.study.cohort`, `creator.study.cohort_summary`, `creator.study.files`, `creator.study.jars`, `jar_greet`, `overlap`, `read_files` and, last, the JAR analysis `cohort_stats`; phase 3 creates `crsdk_demo_<yyyymmdd>_live_output`. The `plan_sha256` is at the top.

**Say (C):** "The plan is deterministic: the same manifest and the same live state always produce the same plan and the same hash. In test and production, an approver who is not me signs off on this exact hash before the next step can run; here, in development, the policy allows me to go straight on. You saw the approval gate stopping a run earlier."

### 4. Apply: create the room (C and P, 7:00-11:00)
**Where:** Creator terminal. **Run:**

```bash
cleanroomsdk apply "${COMMON[@]}" "${VARS[@]}" --plan-id "$PLAN_ID"
```

**Expect (3-4 minutes):** `apply ok  run=<run id>  plan=<PLAN_ID>  approval=not_required  counts={'applied': 10}`, then `output_catalog=created` and the run record path. While it runs, switch to tab C-5a (Catalog > Clean Rooms) and refresh until `crsdk_demo_<yyyymmdd>_live` appears.

**Then run (proof that the room matches the file):**

```bash
cleanroomsdk plan "${COMMON[@]}" "${VARS[@]}"
```

**Expect:** `actions=0  destructive=0  fixed_drift=0`.

**Say (C):** "The SDK is creating the central room, inviting partner_a by its sharing identifier, adding our eight assets and creating our output catalog. Each step is recorded in a run record. The second plan finding nothing to do is our proof that the live room matches the file."

**Collaborator, at the same time. Where:** Catalog Explorer, left sidebar **Catalog** > gear > **Clean Rooms**. **Run:** refresh until `crsdk_demo_<yyyymmdd>_live` appears; click it; show the **Collaborators** and the creator's **Assets** (names and descriptions only).

**Say (P):** "There is no invitation to click: because the creator named my metastore, the room appears in my catalog. I can see what they shared, by name and description, but not their rows. My side of the room is empty until I add something."

### 5. The kit and the status board (C, 11:00-12:30)
**Where:** Creator terminal. **Run:**

```bash
cleanroomsdk collaborator generate "${COMMON[@]}" "${VARS[@]}"
cat "/Volumes/$CATALOG/cleanrooms/$ROOM/kits/partner_a/README.md"
cleanroomsdk status --room "$ROOM" "${COMMON[@]}" "${VARS[@]}"
```

**Expect:** `kit written: .../kits/partner_a`; the kit README (room, cloud and region `aws` / `us-east-1`, egress restricted, alias `partner_a`); then a status table: `creator` joined, 8 assets; `partner_a` not joined, 0 assets.

**Say (C):** "The kit is what we hand the partner: which room, which region, what egress, and their alias. The status board shows partner_a hasn't contributed anything yet. Over to the partner."

### 6. The collaborator joins with the SDK (P, 12:30-17:30)
**Where:** Collaborator terminal. **Run, one at a time:**

```bash
cleanroomsdk collaborator preflight -m "$MANIFEST" --room "$ROOM" --alias partner_a --same-metastore false --catalog "$CATALOG" -t dev
```

**Expect:** every check `ok`: the room is visible and ACTIVE, not CSP_MISMATCH, the alias matches, you hold MANAGE, `<your_catalog>.study.reference_features` is readable.

```bash
cleanroomsdk collaborator plan -m "$MANIFEST" --room "$ROOM" --alias partner_a --same-metastore false --catalog "$CATALOG" -t dev
```

**Expect:** two actions: create the output catalog `crsdk_demo_<yyyymmdd>_live_partner_a_output`, add the asset `partner_a.study.reference_features`. No grants.

```bash
cleanroomsdk collaborator apply -m "$MANIFEST" --room "$ROOM" --alias partner_a --same-metastore false --catalog "$CATALOG" -t dev
cleanroomsdk collaborator review --room "$ROOM" --alias partner_a --same-metastore false --catalog "$CATALOG" -t dev --list
```

**Expect:** apply reports success with its counts, `output_catalog` created (or `skipped_quota`), and its run record path; review prints no pending reviews. In Catalog Explorer, the room's **Assets** now show `partner_a.study.reference_features`; wait until it is **Active** (1-2 minutes).

**Say (P):** "I use the same SDK from my side, with a manifest that only lists what I contribute: one table. Preflight checks that I can see the room and own what I'm about to share. The plan shows exactly two things will happen. Apply shares my table into the room under my alias, `partner_a`; the creator's notebooks will read it as `partner_a.study.reference_features`, never knowing my catalog name. Nothing waits for my review because the platform auto-approves notebooks from the other party when I am the one who runs them; the SDK reports that default rule rather than hiding it."

**Creator, then. Where:** Creator terminal. **Run:**

```bash
cleanroomsdk status --room "$ROOM" "${COMMON[@]}" "${VARS[@]}"
```

**Expect:** `partner_a` joined, 1 asset (`partner_a.study.reference_features`).

### 7. The creator cannot run it (C, 17:30-18:30)
**Where:** Creator terminal. **Run:**

```bash
cleanroomsdk run-notebook --room "$ROOM" --notebook overlap --param min_cell_size=11 --wait-minutes 0
```

**Expect:** `error: run of notebook 'overlap' in 'crsdk_demo_<yyyymmdd>_live' failed: Caller collaborator is not permitted to run this notebook.` followed by connection details, and exit code 40 (OQ 2.4). The connection details are normal; the token is masked.

**Say (C):** "The notebook says partner_a is its only runner, and the platform enforces it: I wrote the analysis, but I can't execute it against the partner's data."

### 8. The collaborator runs the analysis (P, 18:30-22:00)
**Where:** Collaborator terminal. **Run:**

```bash
cleanroomsdk run-notebook --room "$ROOM" --notebook overlap --param min_cell_size=11 --wait-minutes 15 --json | tee /tmp/overlap_run.json
export OUT_CATALOG="$(python3 -c 'import json; print(json.load(open("/tmp/overlap_run.json"))["output_catalog"])')"
export OUT_SCHEMA="$(python3 -c 'import json; print(json.load(open("/tmp/overlap_run.json"))["output_schema_name"])')"
export ETAG="$(python3 -c 'import json; print(json.load(open("/tmp/overlap_run.json"))["etag"])')"
echo "SELECT * FROM $OUT_CATALOG.$OUT_SCHEMA.overlap_counts ORDER BY region, sex;"
```

**Expect (1-2 minutes):** JSON with `"result_state": "SUCCESS"`, `"output_catalog": "crsdk_demo_<yyyymmdd>_live_partner_a_output"` and an `"output_schema_name"`; the last line prints a ready-made query. Fallback if the command fails: Catalog Explorer > the room > **Notebooks** > `overlap` > **Run**, parameter `min_cell_size` = `11`, then find the output under **Catalog** > **Shared catalogs** > `crsdk_demo_<yyyymmdd>_live_partner_a_output`.

**Then, where:** SQL Editor (Collaborator). **Run:** paste the query the terminal printed and run it.

**Expect:** 4 rows (region by sex), every `cohort_n` at least 11, `partner_feature_count` = 20, `partner_weight_total` = 10.5772, `min_cell_size` = 11.

**Say (P):** "The notebook joined the creator's cohort summary with my reference table inside the room. Neither of us gave the other our rows. Cells smaller than 11 are suppressed in the code itself. The output lands in my output catalog, readable only by me as the runner, and it expires after 30 days unless I copy it."

**Optional: copy the result out with lineage. Where:** Collaborator terminal. Needs the id of one of your SQL warehouses (SQL Warehouses > the warehouse > **Connection details** or the URL).

```bash
export MY_WAREHOUSE_ID="<your warehouse id>"
cleanroomsdk copy-out --room "$ROOM" --from-catalog "$OUT_CATALOG" --from-schema "$OUT_SCHEMA" --to "$CATALOG.study_results" --etag "$ETAG" --warehouse-id "$MY_WAREHOUSE_ID" --catalog "$CATALOG" -t dev
```

**Expect:** `copied`. Then in the SQL editor `SHOW TBLPROPERTIES <your_catalog>.study_results.overlap_counts` lists `cleanroomsdk.room`, `cleanroomsdk.etag`, `cleanroomsdk.run_id`, `cleanroomsdk.source`.

Optional: run `read_files` the same way (`--notebook read_files`); it inventories the creator's reference files inside the room. `jar_greet` (the JAR UDF) also runs this way, but always with `--param min_cell_size=11`: without it, the run fails with `UNBOUND_SQL_PARAMETER` (rehearsal, 2026-12-14).

### 8b. Optional: the collaborator runs the JAR analysis (P and C, about 3 minutes)
`cohort_stats` is a standalone JAR analysis: compiled Java code (`examples/demo_oq/jar_analysis`) that the creator ships and only `partner_a` can run. It computes the same released cells as `overlap`, but writes them to the room's **shared output schema**, so the creator can read the result too. A JAR analysis has no Jobs task type, so it is started from the room page, not from the SDK.

**Where:** Catalog Explorer (Collaborator): **Catalog** > gear > **Clean Rooms** > `crsdk_demo_<yyyymmdd>_live`. **Run:** find `cohort_stats` in the room's analyses (type JAR analysis), click **Run**, leave the parameters empty (`min_cell_size` defaults to 11), and wait for the run to finish in the room's run history. Note the run's shared output schema (`shared_output_schema_<run id>`).

**Then, where:** SQL Editor (Collaborator, then Creator). **Run** (replace `<run id>`; the output catalog is your own side's output catalog: `crsdk_demo_<yyyymmdd>_live_partner_a_output` for the collaborator, `crsdk_demo_<yyyymmdd>_live_output` for the creator):

```sql
SELECT * FROM crsdk_demo_<yyyymmdd>_live_output.shared_output_schema_<run id>.cohort_stats ORDER BY region, sex;
```

**Expect:** the same 4 rows as `overlap` (every `cohort_n` at least 11, `partner_feature_count` = 20, `partner_weight_total` = 10.5772, `min_cell_size` = 11), plus `produced_by` = `crsdk-cohort-stats 1.0.0`, readable from both sides.

**Say (P, then C):** "This time the analysis is a compiled JAR, not a notebook: the creator's code is approved like a notebook, I run it, and it never sees more than the in-room aliases. Because it writes to the shared output, the creator can read the released cells too, without ever seeing my rows."

### 9. What the creator sees (C, 22:00-25:00)
**Where:** Catalog Explorer (Creator): the room > **Runs**. **Expect:** `overlap`, run by `partner_a`, SUCCESS, with its notebook version (etag); and `cohort_stats` if step 8b ran.

**Where:** SQL Editor (Creator), tab C-5b, warehouse `Serverless Starter Warehouse`. **Run:**

```sql
SELECT event_time,
       event_type,
       initiator_collaborator_alias,
       coalesce(run_notebook_started_metadata.notebook_name, run_notebook_completed_metadata.notebook_name) AS notebook,
       run_notebook_started_metadata.notebook_etag AS etag,
       run_notebook_completed_metadata.state AS run_state
FROM system.access.clean_room_events
WHERE clean_room_name = 'crsdk_demo_<yyyymmdd>_live'
ORDER BY event_time;
```

**Expect:** `CLEAN_ROOM_CREATED` by `creator`; a series of `CLEAN_ROOM_ASSETS_UPDATED` events while the assets were added (11 in the rehearsal room) and one `ASSET_REVIEW_CREATED` per notebook (3 in the rehearsal room); the partner's asset added; then the partner's `overlap` run started and completed, with its notebook name and etag. Events can take a few minutes to appear; re-run if the run is missing. JAR analysis runs (`cohort_stats`) do not appear in this table, by design ([Run JAR workloads in Databricks clean rooms](https://docs.databricks.com/aws/en/clean-rooms/clean-room-jar-task)); the room's **Runs** tab is their record.

**Where:** Creator terminal. **Run:**

```bash
cleanroomsdk evidence --room "$ROOM" "${COMMON[@]}" "${VARS[@]}" --plan-id "$PLAN_ID" --warehouse-id "$WAREHOUSE_ID"
```

**Expect:** `evidence written: /Volumes/$CATALOG/cleanrooms/crsdk_demo_<yyyymmdd>_live/evidence/<run id> (N present, M skipped)`. It reads system tables and took about 7 minutes in rehearsal: start it as soon as the partner's run has finished, and talk through the Runs tab and the events query while it runs. Then show the summary (one hashed file per artifact: manifest, room snapshot, assets, revisions, task runs, JAR hashes, grants, events, audit, status board):

```bash
cat "$(ls -d /Volumes/$CATALOG/cleanrooms/$ROOM/evidence/*/ | tail -1)summary.md"
```

**Say (C):** "I can't see the partner's result, but I can see that the approved version of my notebook ran, who ran it, when and whether it succeeded, from the room's run history and from the platform's own audit table. The evidence pack ties it together with hashes: the manifest, the room as it is now, every asset, every run, the grants, the audit events, so a reviewer can trace each run to an approved definition."

### 10. Close (C, 25:00)
**Say (C):** "From nothing to a two-organization analysis, across metastores and regions, every step scripted, checked before it ran, and recorded. Settings that must not change, like the region, egress and who the collaborators are, can't be changed later: the plan stops on them."

## If something goes wrong

| Symptom | What to do |
|---|---|
| `cleanroomsdk: command not found` | The terminal restarted: paste your setup block (C-3 or P-4) again. |
| A partner value is empty after C-3 | The sharing identifier was pasted incompletely; copy it again from the message and re-run C-3. |
| Preflight fails on the creator side | Read the failing check id; do not continue. Switch to the rehearsal room: `export ROOM=crsdk_demo_20261213_live`, re-paste the `VARS=(...)` lines from C-3, and continue from step 5. |
| Apply is slow | Keep talking through the plan; apply takes 3-4 minutes. If it fails, run step 3 and step 4 again: the new plan contains only what is still missing. |
| Room not visible to the Collaborator | Wait a minute and refresh Catalog > Clean Rooms; check the sharing identifier the Creator used. Fall back to the rehearsal room. |
| Collaborator preflight fails on MANAGE | The user who runs the commands must be the user named in the sharing identifier. |
| Collaborator apply fails writing its run record | The `<your_catalog>.cleanrooms` schema from P-2 is missing, or you cannot create volumes in it. |
| Output catalog `skipped_quota` | The run still works, but the Collaborator can only read the output if an output catalog exists; use the rehearsal room for step 8. |
| `overlap` FAILED | Usually the partner table is not Active yet: wait, check the asset, run again. |
| `jar_greet` FAILED (`UNBOUND_SQL_PARAMETER` in the runner's job run) | Run it with `--param min_cell_size=11`. The creator side shows only INTERNAL_ERROR; the error text is in the runner's job run (Jobs & Pipelines > Job runs > `cleanroomsdk <room> jar_greet`). |
| `cohort_stats` not in the room | The JAR is missing from `<catalog>.study.jars` (run `examples/demo_oq/seed/creator_seed`), or the room was created before the asset was added: re-run steps 3 and 4. |

## After the call

* Do not delete either `_live` room without the owner's explicit approval. Deleting a room ends the partner's access and is itself an audited event (OQ 5.7).
* Record run ids and results in `docs/sessions/` and update [coverage_matrix.md](coverage_matrix.md) only for steps that ran.

## Not verified yet

Rehearsal on a second metastore (the second-metastore tester, us-west-2, Genie Code version, room `crsdk_demo_<yyyymmdd>_live` (rehearsal)): the collaborator steps 6 and 8 matched this script (preflight, plan with 2 actions, apply, review, `overlap` SUCCESS in 2.4 minutes, 4 rows). `jar_greet` failed twice because `min_cell_size` was not passed; a re-run with the parameter has not happened yet.

Not yet run in any room: step 8b (the `cohort_stats` JAR analysis, added 2026-12-14). Checked offline only: the JAR builds reproducibly (sha256 `326e2e5e...`), its checks pass, and its SQL on the seed data gives the 4 expected rows. The room page labels (where the analysis appears, the run parameters box, the run history entry and its shared output schema name) are from the documentation, not observed. Run it once in a room before relying on it in a demo.

Earlier notes from the 2026-12-13 rehearsal:

Checked on the evening of 2026-12-13 (ET): every creator copy block in C-3 and steps 2-5, 7 and 9 ran as written, as bash on serverless compute in the creator workspace, against the rehearsal room `crsdk_demo_<yyyymmdd>_live` (rehearsal): preflight PASS, plan-id capture, apply (on that room's no-op plan; its first apply created the room with 9 of 9 actions), re-plan 0 actions, kit, status board, the refused run (exit 40), evidence (12 present, 4 skipped). Not yet tried in the notebook's web terminal itself, which runs on the same serverless compute; do one paste of C-3 there before the call.
