# Clean Rooms SDK — L200-F: Genie skills (interactive layer)

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md) · Index: [L200 index](L200_clean_rooms_sdk.md)

## Principle
The skills call wheel commands and explain their results. They never call clean room APIs directly, and they never pass the approval gate on anyone's behalf.

## Skills
| Skill | Triggered by | Does | Never does |
|---|---|---|---|
| `cleanroom-author` | "Set up a clean room with..." | Interviews the user (room type, region, egress, partners, assets), writes `cleanroom.yml`, runs `validate`, explains every fixed setting in plain language | Run plan or apply |
| `cleanroom-operator` | "Deploy / update / what's the status of..." | Runs preflight and plan, summarizes `plan.md`, surfaces fixed drift, submits the job once `approval.json` exists, translates exit codes and SDK errors into fixes, shows the collaborator status board | Write approvals; apply without one |
| `cleanroom-auditor` | "Who approved...", "show evidence for run..." | Reads the evidence pack and events/audit extracts, answers traceability questions, drafts a validation summary | Change anything |
| `cleanroom-collaborator` | Partner: "We've been invited to..." | Walks the partner through kit preflight, plan, apply and review | Approve analyses for them |

## Packaging
- Each skill is a `SKILL.md` plus small helper scripts that call the wheel CLI.
- Published to the UC Skills catalog, with a workspace copy for Genie Code (Genie One reads UC Skills; Genie Code uses workspace skills).
- Skills read `cleanroom.schema.json`, so the authoring conversation matches validation rules A01 to A15 exactly.

## Example flows
- **Genie Code (author, then operator):** "Create a packaged room in eu-west-1 with restricted egress with our data partner as the consumer; share the scoring notebook and JAR." Genie writes and validates the manifest, shows the fixed-settings summary and the plan, then stops and asks for an approver from `cr_approvers_prd`.
- **Genie One (auditor):** "Which partner notebooks were approved last week, and did any run without a matching event record?"

## Dependencies
Wheel CLI (all commands), evidence pack layout (L200-E).

## Testing
Scripted conversation tests per skill against the dev workspace, checking each skill calls only its allowed commands.

## Open questions
- Whether Genie Code will read UC Skills directly (would remove the workspace copy).
