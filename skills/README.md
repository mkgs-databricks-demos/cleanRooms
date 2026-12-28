# Genie Code skills for the Clean Rooms SDK

Skills are instruction files that Genie Code (the Databricks assistant) loads when a request matches them. These skills let you operate a clean room by asking for it in plain language: Genie Code runs the `cleanroomsdk` command line for you and explains each result. The SDK itself contains no agent calls; the skills only sit at the edge.

| Skill | For | Does | Never does |
|---|---|---|---|
| [`cleanroom-operator`](cleanroom-operator/SKILL.md) | The room's **creator** | `validate`, `preflight`, `plan`, `apply`, `verify`, `evidence`, `status`, `run-notebook`, `copy-out`; summarizes plans and exit codes (`scripts/`) | Approve on anyone's behalf; call clean room APIs directly; run partner commands (explain only) |
| [`cleanroom-collaborator`](cleanroom-collaborator/SKILL.md) (draft) | An invited **collaborator** (partner) | Seed SQL, `collaborator preflight`, `plan`, `apply`, `review`, `run-notebook`, `copy-out`; reads its own run outputs | Approve or reject an analysis unless the user states the decision for one exact asset and etag; run creator commands |
| [`cleanroomsdk-builder`](cleanroomsdk-builder/SKILL.md) | Genie Build Waves sessions that build this SDK | Rules for implementing a session plan | Operate clean rooms; turn it off for normal use |

These are workspace-folder skills for Genie Code. The Unity Catalog skills library (published by the SDK, also readable by Genie One) is Build 3: [`docs/design/L200-G_uc_skills_library.md`](../docs/design/L200-G_uc_skills_library.md). When Build 3 lands, `cleanroom-operator` and `cleanroom-collaborator` move to published Unity Catalog skills of the same names and these workspace folders are removed (D18); Genie Code then uses the UC skills, which each user switches on once in Customizations > Skills (D17). `cleanroomsdk-builder` stays a workspace skill.

## Get started (both sides)

1. **Get the repository.** Workspace > Home > **Create** > **Git folder**, URL `https://github.com/mkgs-databricks-demos/cleanRooms`, folder name `cleanRooms`, branch `main`.
2. **Register the skills folder.** In Genie Code: **Customizations** > **Skills** > **New** > **Add from workspace folder** (under **Just for me** if you are a workspace admin), then select the parent folder `/Workspace/Users/<you>/cleanRooms/skills`, not a single skill folder. All three skills appear in your skills list, for you only. To stop using them, open **Folders** in the skills list and remove the folder (the files are not deleted).
3. **Keep only your side's skill on.** Turn off the skills you don't need (table below). If you cannot turn a skill off, name your skill in every request ("Use the cleanroom-operator skill...").
4. **Start a new chat** and install the SDK first (examples below). Genie Code keeps the package and the values you gave it for the rest of that chat; a new chat starts over.
5. If Genie Code asks to confirm before it runs code, allow it. Ask it to show each command it runs.

| You are | Keep on | Turn off |
|---|---|---|
| Creator | `cleanroom-operator` | `cleanroom-collaborator`, `cleanroomsdk-builder` |
| Collaborator | `cleanroom-collaborator` | `cleanroom-operator`, `cleanroomsdk-builder` |

## As the creator

Before you start: you hold CREATE CLEAN ROOM on your metastore; your catalog has a `cleanrooms` schema (on FEVM dev: `hls_fde_dev`); the assets the manifest lists exist; and you have the collaborator's Clean Room sharing identifier.

Example requests, in order:

```text
Use the cleanroom-operator skill. Install the SDK from my Git folder (pip install /Workspace/Users/<my email>/cleanRooms) and run cleanroomsdk --version. Manifest <path to cleanroom.yml>, target dev, catalog <my catalog>, variables <KEY=VALUE list>. Don't run anything else yet.
```

```text
Validate the manifest, then run preflight, and explain any check that is not a pass.
```

```text
Create the plan and summarize it with plan_summary.py: actions per phase, anything destructive, fixed drift, and the full plan_sha256. Does this target need an approval?
```

```text
Apply that plan, then re-plan to confirm nothing is left to do.
```

```text
Show the collaborator status board.
```

Approvals: on `dev` the policy has `required: false`, so the skill applies directly and says the gate was skipped. On other targets the approver must approve the exact `plan_sha256` themselves; the skill never does it for them.

The full worked example is the creator side of [GENIE_LIVE_SCRIPT.md](../docs/demo/GENIE_LIVE_SCRIPT.md).

## As a collaborator

Before you start: send the creator your sharing identifier (Catalog > gear > **Clean Rooms** > your organization name > **Copy Clean Room sharing identifier**). There is no invitation to accept: once the creator creates the room, it appears in your Clean Rooms page. Get from the creator the room name, your alias and your collaborator manifest (for the demonstration: [`examples/demo_oq/live/`](../examples/demo_oq/live/)).

Example requests, in order:

```text
Use the cleanroom-collaborator skill. I'm collaborator <alias> in room <room>. Install the SDK from my Git folder (pip install /Workspace/Users/<my email>/cleanRooms) and run cleanroomsdk --version. Remember: catalog <my catalog>, target dev, not same-metastore, manifest <path to my collaborator manifest>.
```

```text
Show me the seed SQL for my catalog, and run it after I confirm.
```

```text
Run the partner-side preflight and explain each check. Then plan, and tell me exactly what will change.
```

```text
Apply it, then list any analyses waiting for my review.
```

```text
Run the overlap notebook with min_cell_size=11, wait for it, then show and explain the result table.
```

The seed creates your table and the `<catalog>.cleanrooms` schema; every SDK command keeps run records there. Review decisions: the skill records `approve` or `reject` only when you state it for one asset and its full etag. The full worked example is the collaborator side of [GENIE_LIVE_SCRIPT.md](../docs/demo/GENIE_LIVE_SCRIPT.md).

## Limits

* The `databricks` CLI refuses non-interactive use in a notebook or Genie Code shell; the skills read your email from you or from Genie Code's own CLI tool.
* The skills only run `cleanroomsdk`. Anything outside it (the audit-events SQL in the live script, permissions, deleting rooms) stays with you.
* `cleanroom-operator` treats exit code 40 as retryable. A "Caller collaborator is not permitted to run this notebook" refusal is a room rule, not a transient error: don't retry it.
* `cleanroom-collaborator` is a draft of Build 3 plan 37. Offline tests pass; it has not yet been used on a second metastore.

## Tests

`tests/unit/test_operator_skill.py` and `tests/unit/test_collaborator_skill.py` check each skill offline: front matter and triggers, only CLI commands from the SDK's contract, no direct clean room or grant API use, the approval and review rules, and the exit-code table.
