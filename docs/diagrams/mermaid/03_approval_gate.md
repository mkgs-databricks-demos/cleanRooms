# 03 — Approval gate decision flow

Clean Rooms SDK · Matthew Giglia | Field Engineering · v0.1 · 2026-12-07

```mermaid
flowchart TD
  S(["approval_gate starts"]) --> E{"approval.json exists<br/>or approved_plan_sha256 param?"}
  E -- no --> F30["Exit 30<br/>approval missing"]
  E -- yes --> H{"plan_sha256 matches?"}
  H -- no --> F30b["Exit 30<br/>plan changed - re-approve"]
  H -- yes --> L{"live snapshot hash<br/>unchanged since plan?"}
  L -- no --> F30c["Exit 30<br/>room drifted - re-plan"]
  L -- yes --> T{"within TTL?<br/>prd 24h / tst 72h"}
  T -- no --> F30d["Exit 30<br/>approval expired"]
  T -- yes --> M{"approver in cr_approvers_env?"}
  M -- no --> F30e["Exit 30<br/>not authorized"]
  M -- yes --> D{"prd: approver differs<br/>from plan author?"}
  D -- no --> F30f["Exit 30<br/>separation of duties"]
  D -- yes --> X{"destructive actions in plan?"}
  X -- "yes and allow_destructive false" --> SKIP["Apply non-destructive only<br/>destructive actions logged as skipped"]
  X -- "no, or allowed" --> OK["Approved<br/>record approver + timestamp in evidence"]
  SKIP --> OK
  OK --> A(["proceed to create_room"])
```
