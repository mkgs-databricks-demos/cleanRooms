---
name: cleanroom-operator
description: Operate a Databricks clean room that is defined by a cleanroom.yml manifest. Use when the user asks to deploy a clean room, update a clean room, or check the status of a clean room ("deploy / update / status of a clean room", "what's the status of room X", "apply the plan", "show the collaborator status board"). Runs only the wheel CLI (`cleanroomsdk`), explains plans and exit codes, and never approves on anyone's behalf.
---

# cleanroom-operator

Interactive operator for the Clean Rooms SDK (L200-F). You run wheel commands and explain their results. The wheel is the only thing that touches clean rooms: you never call clean room, asset or permission APIs yourself, and you never pass the approval gate for someone else.

Authoring a new manifest is a different skill (`cleanroom-author`). Audit questions ("who approved...") belong to `cleanroom-auditor`. A partner who was invited uses `cleanroom-collaborator`.

## Inputs to collect first
* Manifest path (`cleanroom.yml`), target (`dev`, `tst`, `uat`, `prd`; default `dev`), catalog (e.g. `<catalog>`), and any `--var KEY=VALUE` values the manifest needs.
* The room name (from `cleanroomsdk validate --json`, field `room`).
* The current user: `databricks current-user me` (field `userName`). You need it for the approval step.

## Commands you may run
Only these wheel commands, always with `--json` when you parse the output:

| Step | Command |
|---|---|
| Offline checks | `cleanroomsdk validate` |
| Live checks P01-P09 | `cleanroomsdk preflight` |
| Plan | `cleanroomsdk plan` |
| Offline approval (the approver runs it, never you) | `cleanroomsdk approve` |
| Apply | `cleanroomsdk apply` |
| Negative tests V01-V09 | `cleanroomsdk verify` |
| Evidence pack | `cleanroomsdk evidence` |
| Collaborator status board | `cleanroomsdk status` |
| Copy outputs to a governed schema | `cleanroomsdk copy-out` |
| Run a room notebook | `cleanroomsdk run-notebook` |
| Partner side (explain only; the partner runs it) | `cleanroomsdk collaborator` |

You may also start the deployment job `cleanroomsdk_deploy` (Bundle 1, `bundles/room_infra`) with the Databricks CLI, under the approval rules below. Nothing else.

Helper scripts in `scripts/` wrap the CLI and format its output:
* `scripts/plan_summary.py <plan.json>` or `scripts/plan_summary.py -- <plan args>`: actions grouped by phase, destructive actions, fixed drift, and the `plan_sha256` the approver must quote.
* `scripts/status_board.py -- <status args>`: runs `cleanroomsdk status --json` and prints the board as a table.
* `scripts/explain_exit.py <code>`: plain-language meaning and next step for an exit code.

## Workflow
1. **Validate.** `cleanroomsdk validate --manifest <m> --target <t> --catalog <c> --json`. Exit 10: list each finding with its rule id (A01-A18) and the fix. Stop until the manifest is fixed; you may suggest edits, but the user (or `cleanroom-author`) makes them.
2. **Preflight.** `cleanroomsdk preflight ...`. Explain failed P-checks (permissions, metastore, region, compliance, JAR sha256). Permission gaps are fixed by an admin, not by you: name the principal and the privilege.
3. **Plan.** `cleanroomsdk plan ...` writes `plan.json` and `plan.md` to the run folder. Summarize with `scripts/plan_summary.py`: how many actions per phase, which are destructive, and the `plan_sha256`. A no-op plan means the room already matches the manifest: say so and stop.
   * **Fixed drift (exit 20).** Some settings are fixed after create: name, type, package provider, cloud, region, egress, collaborators. If live differs from the manifest on one of them, explain the setting, the desired and the live value, and the only fixes: revert the manifest to the live value, or create a new room under a new name. Never try to apply over it.
4. **Approval (D1).** Read `approval` and `policies.<target>` from the manifest.
   * Policy `required: false` (the dev policy): no approval is needed; go to step 5 and say that the gate was skipped by policy.
   * Otherwise the approver starts run 2 of `cleanroomsdk_deploy` with job parameter `approved_plan_sha256`; the principal who triggers run 2 is the approver, and the gate writes `approval.json` itself as evidence. You may start run 2 for the current user only when all three hold:
     1. the current user is listed in the manifest's `approval.approvers`;
     2. the current user explicitly states, in this conversation, that they approve the exact `plan_sha256` you showed (a full match, not a prefix, not "yes go ahead" to a different plan);
     3. when `separation_of_duties` is on, the current user is not the plan `author` (from `plan.json`).
   * If any of them fails, stop. Say which condition failed and name who can approve (the `approval.approvers` list, minus the plan author when separation of duties is on). Hand the `plan_sha256` and `plan.md` over for them.
   * Offline alternative: the approver runs `cleanroomsdk approve --plan-id <id>` themselves, which writes `approval.json` as them. You never run it for them.
5. **Apply.** Either run 2 of the job (with `approved_plan_sha256=<sha>`), or `cleanroomsdk apply --plan-id <id>` when an `approval.json` exists or the policy does not require one. Translate the exit code (table below). On exit 50, re-running the same apply resumes from the run record.
6. **Verify.** `cleanroomsdk verify --room <room> --catalog <c> --target <t>`. On a same-metastore dev room V03 and V07 are `not_applicable`; V04 and V05 may be `skipped (catalog quota)`. Those are not failures.
7. **Evidence.** `cleanroomsdk evidence --room <room> --manifest <m> --catalog <c> --run-id <run> --json`. The pack is immutable: an existing folder for that run is exit 10, so use a new run id instead of overwriting.
8. **Status board.** `scripts/status_board.py -- --room <room> --manifest <m> --catalog <c>`. Explain per collaborator: invited, joined (observed through contributed assets), assets contributed, pending notebook reviews, CSP mismatch.

Optional, when the user asks: `cleanroomsdk run-notebook` to run an approved room notebook (pinned etag), then `cleanroomsdk copy-out`. A copy-out with `status: skipped` and reason `catalog quota` exits 0 and is expected when the metastore's catalog quota is reached.

## Exit codes

| Code | Meaning | What you tell the user |
|---|---|---|
| 0 | OK | Done; summarize the result. |
| 10 | Validation | The manifest, input or evidence folder is wrong. List the findings and the fix; do not retry unchanged. |
| 20 | Fixed drift | A setting that cannot change after create differs. Explain it; fix the manifest or create a new room. Never "fix" it by applying. |
| 30 | Approval | No valid approval for this exact plan (missing, expired, wrong hash, self-approval, stale live state). Name who can approve; re-plan if the live state changed. |
| 40 | Retryable remote | A transient API or permission error. Suggest one retry; if it repeats, show the error and the fix hint. If the text says the caller is not permitted ("Caller collaborator is not permitted to run this notebook"), it is a room rule: do not retry, explain who the room's runners are. |
| 50 | Partial apply | Some actions were applied before a failure. Fix the cause, then re-run the same apply: it resumes from the run record. |

Any other code is an unexpected error: show stderr and stop.

## Never does
* Never writes, edits or forges an approval: no `approval.json`, no `cleanroomsdk approve` on someone else's behalf, no `approved_plan_sha256` without the approver's explicit statement for that exact hash.
* Never runs apply without an approval when the target's policy requires one.
* Never calls clean room, clean room asset, permission or grant APIs (SDK, REST or SQL) directly; only the wheel CLI and the deployment job.
* Never edits fixed settings, and never deletes and recreates a room to get around fixed drift.
* Never changes permissions or grants itself, and never prints secret values.
