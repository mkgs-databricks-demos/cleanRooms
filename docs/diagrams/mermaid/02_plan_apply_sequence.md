# 02 — Plan / apply sequence

Clean Rooms SDK · Matthew Giglia | Field Engineering · v0.1 · 2026-12-07

```mermaid
sequenceDiagram
  autonumber
  actor Op as Operator
  participant G as Genie (operator skill)
  participant J as Lakeflow job
  participant W as cleanroomsdk wheel
  participant V as Governed volume
  participant CR as Clean Rooms API
  actor Ap as Approver

  Op->>G: "Deploy this room"
  G->>J: trigger preflight + plan
  J->>W: preflight (A01-A12, P01-P08)
  W-->>J: report (stop on error)
  J->>W: plan
  W->>CR: read live room, assets, rules
  W->>V: plan.json + plan.md + plan_sha256
  alt fixed-setting drift
    W-->>G: exit 20 - show diff, delete-and-recreate is a manual decision
  else mutable changes only
    G-->>Op: summarize plan, settings you can't change later first
    Ap->>V: approval.json (signs plan_sha256)
    G->>J: trigger apply
    J->>W: approval_gate
    W->>V: verify hash, TTL, separation of duties
    alt approval missing or stale
      W-->>G: exit 30 - re-plan / re-approve
    else approved
      W->>CR: create_and_wait (if absent)
      W->>CR: assets in dependency order (for_each)
      W->>CR: output catalog, auto-approval rules
      W->>CR: UC grants
      W->>V: run_record.json
      J->>W: verify (optional) + evidence
      W->>V: evidence pack
      W-->>G: exit 0
      G-->>Op: done, collaborator status board
    end
  end
```
