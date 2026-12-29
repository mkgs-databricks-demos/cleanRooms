# Clean Rooms SDK — L200-C: Approval gate

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md) · Index: [L200 index](L200_clean_rooms_sdk.md)

## Purpose
A fail-closed human sign-off between `plan` and any change. Each approval is tied to one exact plan, attributable to one person, and recorded as evidence. See [diagram 03](../diagrams/mermaid/03_approval_gate.md).

## Mechanism
1. `plan` writes `plan.json`, `plan.md` and `plan_sha256` to `/Volumes/<catalog>/cleanrooms/<room>/plans/<plan_id>/`.
2. The approver reviews `plan.md` (often through the `cleanroom-operator` skill) and approves in one of two ways:
   - **Approval file:** `approve --plan-id <id>` writes `approval.json` with `plan_id`, `plan_sha256`, `approver`, `approvers_list_sha256`, `approved_at`, `comment`, `allow_destructive` to `/Volumes/<catalog>/cleanrooms/approvals/<room>/<plan_id>/approval.json`. Only the user or service-principal identities listed in `approval.approvers` can write that shared approvals volume.
   - **Job parameter (CI):** `approved_plan_sha256=<hash>`, accepted only when a principal listed in `approval.approvers` triggers the job.
3. The `approval_gate` task checks that:
   - an approval exists
   - its `plan_sha256` matches
   - it is within the time-to-live (default 24h)
   - the approver isn't the plan's author (separation of duties, on by default in prd)
   - `allow_destructive` matches the plan

   Any failure exits 30.
4. Approval details are copied into the run record and the evidence pack.

## Policy settings (manifest `approval:` block)
| Setting | dev | tst | prd |
|---|---|---|---|
| `required` | false | true | true |
| `separation_of_duties` | false | false | true |
| `ttl_hours` | n/a | 72 | 24 |
| `allow_destructive` | true | false | false |

## Why a file-based gate
- Needs nothing beyond UC and Jobs: no app, no ticketing integration.
- Auditable through volume access logs; the approval file is itself an evidence artifact.
- Swappable for a ServiceNow/Jira check later behind the same `ApprovalProvider` interface.

## Security
- The job's run-as identity has READ only on the shared `approvals` volume, so the job can't approve its own plan.
- Approver identity comes from the principal that wrote `approval.json`, or for the CI path, the principal that triggered the approving job run. The gate checks that principal against `approval.approvers`; no SCIM group lookup is part of D3.
- File contract details are in the L300 (section 4).

## Dependencies
L200-B (plan, plan_sha256), UC volumes, manifest `approval.approvers` principal lists.

## Testing
- Unit tests for each rejection reason: missing, hash mismatch, expired, unauthorized, separation of duties, destructive mismatch.
- Dev workspace: full plan, approve, apply flow with two principals.

## Open questions
- Whether a regulated customer needs an electronic-signature workflow (e.g. a QMS integration) on top of the file gate.
