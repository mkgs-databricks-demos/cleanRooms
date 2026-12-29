# Live two-party clean room script, driven from Genie Code

The same demonstration as [LIVE_SCRIPT.md](LIVE_SCRIPT.md), but each person types a request into **Genie Code** (the Databricks assistant pane) instead of pasting terminal commands. Genie Code runs the Clean Rooms SDK (`cleanroomsdk`) on serverless compute and explains each result in plain language. Read the "Clean rooms in two minutes" section of [LIVE_SCRIPT.md](LIVE_SCRIPT.md) first if clean rooms are new to you.

* **Creator (C)** uses the `cleanroom-operator` skill from this repository ([skills/cleanroom-operator/SKILL.md](../../skills/cleanroom-operator/SKILL.md)): it may only run `cleanroomsdk` commands, explains plans and exit codes, and never approves on anyone's behalf.
* **Collaborator (P)** uses the draft `cleanroom-collaborator` skill ([skills/cleanroom-collaborator/SKILL.md](../../skills/cleanroom-collaborator/SKILL.md)): only the partner-side commands (`collaborator preflight`, `plan`, `apply`, `review`, `run-notebook`, `copy-out`), the seed SQL and read-only queries on its own run outputs; it records a review decision only when the user states it for one exact asset and etag. The operator skill is turned off on this side because it limits partner commands to "explain only". Each partner request still names the exact command as a hint.
* `skills/cleanroomsdk-builder` is a build-time skill ("Not for operating clean rooms"); it is not used here.
* Live room: `crsdk_demo_<yyyymmdd>_live` (live). Rehearsal and fallback room: `crsdk_demo_<yyyymmdd>_live` (rehearsal).
* Every step has a **fallback**: the matching copy block in [LIVE_SCRIPT.md](LIVE_SCRIPT.md). If Genie Code is slow or does something unexpected, say so, paste the block in a terminal and move on.

## Why use this version, and what it costs

| | Terminal ([LIVE_SCRIPT.md](LIVE_SCRIPT.md)) | Genie Code (this file) |
|---|---|---|
| What the audience sees | Commands and raw output | A plain-language request, the command Genie Code chose, and its explanation |
| Guardrails | The SDK's own (fixed settings, approval gate) | The SDK's, plus the skill's: only `cleanroomsdk` commands, no approvals on anyone's behalf, no direct clean room API calls |
| Time | About 25 minutes | About 35 minutes: each request adds 30-60 seconds |
| Risk | Typos | Genie Code may phrase or order things differently each time, or ask before it runs code |

## How to use Genie Code here (both sides)

1. Open your `cleanRooms` Git folder in the workspace, then open the Genie Code pane (the Genie Code icon at the top right of the editor).
2. Start a **new chat** for the demo. Genie Code keeps installed packages and variables for the rest of that chat; a new chat starts from scratch, so paste the setup request (G-C2 or G-P3) again.
3. Paste each request from the copy blocks below into the chat box and press Enter.
4. If Genie Code asks to confirm before running code, click to allow it. Each request below asks it to show the command it ran, so the audience can see exactly what happened.

## Setup: Collaborator

**G-P1. Do the terminal-script setup steps P-1 to P-3** in [LIVE_SCRIPT.md](LIVE_SCRIPT.md): Git folder, the SQL block that creates `<your_catalog>.study.reference_features` and `<your_catalog>.cleanrooms`, and sending your sharing identifier. They are the same in both versions.

**G-P2. Register the skills folder and keep only the partner skill (once).** In Genie Code: **Customizations** > **Skills** > **New** > **Add from workspace folder** (under **Just for me** if you are a workspace admin) > select `/Workspace/Users/<you>/cleanRooms/skills`. In the skills list, turn **off** `cleanroom-operator` (it would refuse to run partner commands) and `cleanroomsdk-builder`; keep `cleanroom-collaborator` on. If you cannot turn a skill off, name the collaborator skill in every request, as below.

**G-P3. Setup request (Genie Code, 8:45 on the day).** Replace `<your_catalog>` and paste:

```text
Use the cleanroom-collaborator skill. I'm the partner (collaborator alias partner_a) in a Databricks clean room. Please set up the Clean Rooms SDK for me:
1. My email is <my email>. Install the SDK from my Git folder: pip install /Workspace/Users/<my email>/cleanRooms
2. Confirm with: cleanroomsdk --version
3. Remember these values for this chat: room crsdk_demo_<yyyymmdd>_live, alias partner_a, catalog <your_catalog>, target dev, not same-metastore, manifest /Workspace/Users/<my email>/cleanRooms/examples/demo_oq/live/partner_a.live.collaborator.yml
Show me the commands you run. Don't run anything else yet.
```

Replace `<my email>` too. **Expect:** Genie Code installs the package and prints `cleanroomsdk 0.1.0.dev0`, then restates the values. For the rehearsal, say room `crsdk_demo_<yyyymmdd>_live` (rehearsal) and manifest `partner_a.rehearsal.collaborator.yml`.

## Setup: Creator

**G-C1. Register the skills folder (once).** In Genie Code: **Customizations** > **Skills** > **New** > **Add from workspace folder** (under **Just for me** if you are a workspace admin) > select `/Workspace/Users/<you>/cleanRooms/skills` (the parent folder, not `cleanroom-operator` itself). The list now shows `cleanroom-operator`, `cleanroom-collaborator` and `cleanroomsdk-builder`. Turn **off** `cleanroom-collaborator` (it is for the partner side) and `cleanroomsdk-builder`; keep `cleanroom-operator` on. If you cannot turn a skill off, name the operator skill in every request, as below. See [skills/README.md](../../skills/README.md).

**G-C2. Setup request (Genie Code, 8:30 on the day).** Replace `<sharing identifier>` with the one the Collaborator sent, and paste:

```text
Use the cleanroom-operator skill. I'm the creator of a new clean room. Set up for this chat:
1. Install the SDK from my Git folder: pip install /Workspace/Users/<my email>/cleanRooms, then run cleanroomsdk --version.
2. Manifest: /Workspace/Users/<my email>/cleanRooms/examples/demo_oq/cleanroom.yml, target dev, catalog <your_catalog>.
3. Variables: room_name=crsdk_demo_<yyyymmdd>_live, regulated=false, expected_compliance_standards=[], and owner_principal, approver_principal, runner_principal, reviewer_principal and browser_principal all set to my email.
4. The partner's Clean Room sharing identifier is <sharing identifier>. It is <cloud>:<region>:<metastore uuid>:<workspace id>:<email>. Set partner_a_global_metastore_id to the first three parts (cloud:region:uuid), partner_a_workspace_id to the fourth and partner_a_email to the fifth.
Show me the values you will use. Don't run any other command yet.
```

**Expect:** `cleanroomsdk 0.1.0.dev0`, then a list of the manifest path, target, catalog and the 11 variables, with the partner values `aws:us-west-2:<uuid>`, the workspace id and the email split correctly. Check those three before going on.

**G-C3. Also do C-4 and C-5** in [LIVE_SCRIPT.md](LIVE_SCRIPT.md): warm the SQL warehouse and open the Clean Rooms page and the events query.

## Live script (about 35 minutes)

Each step: **Who**, **Ask** (paste into Genie Code), **Expect**, **Say**, **Fallback**.

### 1. What we are about to build (C, 0:00-3:00)
**Ask (C):**

```text
Using the cleanroom-operator skill, explain in plain language what this manifest will create: cloud and region, egress, shared output, who the collaborator is, which assets we share, who may run each notebook, and which settings can never change after the room exists. Don't run any command that changes anything.
```

**Expect:** a short explanation from `examples/demo_oq/cleanroom.yml`: AWS us-east-1, restricted egress, shared output on, one collaborator `partner_a`, 2 tables, 2 volumes and 3 notebooks, `partner_a` the only runner, no auto-approval rules, and the fixed settings (name, type, package provider, cloud, region, egress, collaborators).

**Say (C):** "Two organizations want to answer one question with both their data, without either seeing the other's rows. A clean room is a neutral space they both see; only approved code runs there. I'll build one now by asking for it, and Genie Code will use our SDK to do it, with the same checks as our scripted jobs."

**Fallback:** show the file as in LIVE_SCRIPT step 1.

### 2. Validate and preflight (C, 3:00-7:00)
**Ask (C):**

```text
Validate the manifest, then run preflight. Show the commands, and explain any check that is not a pass.
```

**Expect:** `cleanroomsdk validate` then `cleanroomsdk preflight`, both exit 0; validate `OK`, preflight `Result: PASS` with A05 and P01-P09 passing, and a sentence on what preflight checked.

**Say (C):** "Validate is offline: the manifest against our rules. Preflight is live: my privileges, Delta Sharing, serverless, the assets, the compliance profile and the JAR's pinned hash. If any fails, nothing is created."

**Fallback:** LIVE_SCRIPT step 2.

### 3. Plan (C, 7:00-10:00)
**Ask (C):**

```text
Create the plan and summarize it with the skill's plan_summary.py: actions per phase, anything destructive, fixed drift, and the full plan_sha256. Then tell me whether this target needs an approval before apply.
```

**Expect:** 10 actions, 0 destructive, no fixed drift: create the room, add 8 assets (the last is the JAR analysis `cohort_stats`), create the output catalog; the full `plan_sha256`; and that the `dev` policy has `required: false`, so the approval gate is skipped by policy (on `prd` an approver other than the planner must approve this exact hash).

**Say (C):** "The plan is deterministic and hashed. In production an approver who is not me must approve this exact hash, and the assistant is not allowed to approve for anyone. Here, in development, the policy lets me go straight on."

**Fallback:** LIVE_SCRIPT step 3.

### 4. Apply: create the room (C and P, 10:00-15:00)
**Ask (C):**

```text
Apply that plan. When it finishes, re-plan to confirm there is nothing left to do, and explain the result.
```

**Expect (3-4 minutes):** `cleanroomsdk apply ... --plan-id <id>` with `apply ok ... approval=not_required counts={'applied': 10}` and `output_catalog=created`; then a plan with `actions=0`, explained as "the room matches the manifest".

**Say (C):** "It is creating the central room, inviting partner_a by its sharing identifier, adding our eight assets and our output catalog. A second plan with nothing to do proves the live room matches the file."

**Collaborator, at the same time:** Catalog > gear > **Clean Rooms**, refresh until `crsdk_demo_20261214_live` appears, open it, show Collaborators and the creator's assets. **Say (P):** "There is no invitation to click: the room appears in my catalog because the creator named my metastore. I see what they shared, not their rows."

**Fallback:** LIVE_SCRIPT step 4.

### 5. Status board (C, 15:00-16:30)
**Ask (C):**

```text
Show the collaborator status board with the skill's status_board.py and explain each row.
```

**Expect:** `creator` joined with 8 assets; `partner_a` invited, not joined, 0 assets; an explanation that "joined" means "has contributed an asset".

Optional kit: the skill only explains `cleanroomsdk collaborator` commands, so it may decline to generate the kit. If you want it, use the LIVE_SCRIPT step 5 copy block.

**Say (C):** "Partner_a hasn't contributed anything yet. Over to the partner."

### 6. The collaborator joins with the SDK (P, 16:30-23:00)
**Ask (P), one at a time:**

```text
With the cleanroom-collaborator skill, run the partner-side preflight and explain each check (K01-K06):
cleanroomsdk collaborator preflight -m <manifest> --room <room> --alias partner_a --same-metastore false --catalog <my catalog> -t dev
(use the values from the setup)
```

**Expect:** K01-K06 all ok: the room is visible (K01) and ACTIVE (K02), not CSP_MISMATCH (K03), the alias matches (K04), you can manage your side (K05), your table is readable (K06).

```text
Now the partner-side plan. Explain exactly what it will change and why my table appears as partner_a.study.reference_features in the room:
cleanroomsdk collaborator plan -m <manifest> --room <room> --alias partner_a --same-metastore false --catalog <my catalog> -t dev
```

**Expect:** two actions: create `crsdk_demo_20261214_live_partner_a_output`, add `partner_a.study.reference_features`.

```text
Apply it, then list any analyses waiting for my review:
cleanroomsdk collaborator apply -m <manifest> --room <room> --alias partner_a --same-metastore false --catalog <my catalog> -t dev
cleanroomsdk collaborator review --room <room> --alias partner_a --same-metastore false --catalog <my catalog> -t dev --list
```

**Expect:** apply succeeds (output catalog created or `skipped_quota`), no pending reviews, and an explanation of the platform's default auto-approval rule. If Genie Code offers to approve something, decline: it may only record a decision you state for one exact asset and etag. In Catalog Explorer, the room's assets show `partner_a.study.reference_features`; wait until it is Active.

**Say (P):** "I used the same SDK from my side, with a manifest that lists only what I contribute. My table enters the room under my alias, so the analysis reads `partner_a.study.reference_features` and never learns my catalog name. Nothing waits for my review: the platform's default rule auto-approves the other side's notebooks when I am the runner, and the SDK reports that rule instead of hiding it."

**Then ask (C):**

```text
Show the status board again.
```

**Expect:** `partner_a` joined, 1 asset.

**Fallback:** LIVE_SCRIPT step 6.

### 7. The creator cannot run it (C, 23:00-24:30)
**Ask (C):**

```text
Try to run the overlap notebook in the room myself, with min_cell_size=11 and without waiting, and explain what happens.
```

**Expect:** `cleanroomsdk run-notebook ... --notebook overlap` fails with "Caller collaborator is not permitted to run this notebook" and exit code 40. The skill's exit-code table calls 40 "retryable remote"; if Genie Code suggests a retry, correct it: this refusal is by design (OQ 2.4).

**Say (C):** "partner_a is the only runner, and the platform enforces it. I wrote the analysis, but I can't run it against the partner's data, and retrying won't change that."

**Fallback:** LIVE_SCRIPT step 7.

### 8. The collaborator runs the analysis (P, 24:30-30:00)
**Ask (P):**

```text
With the cleanroom-collaborator skill, run the overlap notebook in the room as the runner and wait up to 15 minutes:
cleanroomsdk run-notebook --room <room> --notebook overlap --param min_cell_size=11 --wait-minutes 15 --json
Then query <output_catalog>.<output_schema_name>.overlap_counts from its JSON result, show the rows, and explain them.
```

**Expect:** `"result_state": "SUCCESS"`; then 4 rows (region by sex), every `cohort_n` at least 11, `partner_feature_count` = 20, `partner_weight_total` = 10.5772, `min_cell_size` = 11.

**Say (P):** "The notebook combined the creator's cohort summary with my table inside the room; neither of us gave the other our rows, and small cells are suppressed. The result is in my output catalog, readable only by me as the runner."

**Fallback:** LIVE_SCRIPT step 8 (terminal), or Catalog Explorer > the room > Notebooks > `overlap` > Run.

**Optional, the JAR UDF notebook (P):** ask the same request for `jar_greet`, and always include `--param min_cell_size=11`; without it the run fails with `UNBOUND_SQL_PARAMETER` (rehearsal, 2026-12-14).

### 8b. Optional: the collaborator runs the JAR analysis (P and C, about 3 minutes)
A JAR analysis has no Jobs task type, so neither the SDK nor Genie Code can start it: the partner clicks **Run** on the room page (LIVE_SCRIPT step 8b), leaving the parameters empty (`min_cell_size` defaults to 11). Then:

**Ask (P):**

```text
With the cleanroom-collaborator skill: I ran the cohort_stats JAR analysis from the room page; its shared output schema is shared_output_schema_<run id>. Query <my output catalog>.shared_output_schema_<run id>.cohort_stats ordered by region and sex, show the rows and explain them.
```

Take the schema name from the run in the room's run history. **Expect:** 4 rows, the same as `overlap`, plus `produced_by` = `crsdk-cohort-stats 1.0.0`. The creator can run the same query against its own output catalog, because the JAR writes to the shared output schema.

**Fallback:** LIVE_SCRIPT step 8b (SQL editor).

### 9. What the creator sees (C, 30:00-35:00)
**Ask (C), right after the partner's run finishes:**

```text
Build the evidence pack for this room with the plan id from earlier and the warehouse <warehouse-id>, then summarize its summary.md. It can take several minutes.
```

**While it runs (C):** Catalog Explorer > the room > **Runs**: `overlap`, run by `partner_a`, SUCCESS (and `cohort_stats` if step 8b ran; JAR analysis runs are not in the audit events table). Then run the events query from LIVE_SCRIPT step 9 in the SQL editor (tab C-5b). The skill only runs SDK commands, so the audit query stays in the SQL editor.

**Expect:** `evidence written: .../evidence/<run id> (N present, M skipped)` (about 7 minutes in rehearsal), then a summary of the hashed artifacts: manifest, room snapshot, assets, revisions, task runs, JAR hashes, grants, events, audit, status board.

**Say (C):** "I can't see the partner's result, but I can see that the approved version of my notebook ran, who ran it and when, in the room's history and the platform audit table. The evidence pack ties it together with hashes."

**Fallback:** LIVE_SCRIPT step 9.

### 10. Close (C, 35:00)
**Say (C):** "From nothing to a two-organization analysis across metastores and regions. Each step was a request in plain language, and each one ran a governed SDK command with the same checks: fixed settings can't change, and the assistant can't approve anything for anyone."

## If something goes wrong

| Symptom | What to do |
|---|---|
| Genie Code loses the values or the package | You are in a new chat or the session restarted: paste the setup request (G-C2 or G-P3) again. |
| Genie Code wants to call a clean room API directly | Stop it and say "use only the cleanroomsdk CLI" (the skill forbids direct calls). |
| Genie Code offers to approve or retry a refused run | Decline; explain the approval rule or the runner rule in the talk track. |
| A step takes too long or goes off script | Say so, paste the LIVE_SCRIPT copy block for that step in a terminal and continue. |
| Anything in the LIVE_SCRIPT table | Same fixes as [LIVE_SCRIPT.md](LIVE_SCRIPT.md), "If something goes wrong". |

## Not verified yet

* The SDK commands themselves are verified: every creator command in LIVE_SCRIPT ran on 2026-12-13 through a Genie Code session's serverless shell against the rehearsal room (install, validate, preflight, plan, apply, re-plan, status, the refused run, evidence).
* Not yet run: these requests with the `cleanroom-operator` skill registered, end to end. Genie Code's wording, command order and confirmation prompts can differ between runs. Rehearse steps 1-5 and 7 against the rehearsal room before the call. Its plan was a no-op until 2026-12-14; with the JAR analysis in the manifest, it now adds `cohort_stats` (1 action, nothing destructive).
* Step 8b (the `cohort_stats` JAR analysis, added 2026-12-14) has not run in any room yet; see LIVE_SCRIPT "Not verified yet".
* Run on the second metastore (the second-metastore tester, Genie Code with `cleanroom-collaborator`): the partner requests in steps 6 and 8 matched; `jar_greet` failed because the parameter was left out (now part of the request above). The `cleanroom-collaborator` skill is a draft for Build 3 plan 37 (which will move it to `skills/templates/` and publish it); its offline checks are in `tests/unit/test_collaborator_skill.py`.
* The operator skill's input step uses `databricks current-user me`, which the `databricks` CLI refuses in a notebook or Genie Code shell ("only supported for interactive use from the web terminal"). The setup requests give the email instead, so this does not block the demo.
