# 01 — Component view

Clean Rooms SDK · Matthew Giglia | Field Engineering · v0.1 · 2026-12-07

```mermaid
flowchart LR
  subgraph EDGE["Genie layer - interactive only"]
    GC["Genie Code"]
    GO["Genie One"]
    SK["UC Skills<br/>author | operator | auditor | collaborator"]
    GC --> SK
    GO --> SK
  end

  subgraph CORE["Deterministic core"]
    MF["cleanroom.yml<br/>+ cleanroom.schema.json"]
    WH["cleanroomsdk wheel<br/>validate | plan | apply | verify | evidence"]
    JOB["Lakeflow job<br/>preflight > plan > approval_gate > create_room<br/>> share_assets > governance > verify > evidence"]
    MF --> WH
    WH --> JOB
  end

  subgraph BUNDLES["Declarative Automation Bundles"]
    B1["Bundle 1 - Infra<br/>schemas, volumes, grants, wheel, job"]
    B2["Bundle 2 - Operations<br/>Clean Room notebook tasks, copy-out, evidence refresh"]
    BK["Collaborator kit bundle"]
  end

  subgraph PLATFORM["Databricks platform"]
    UC["Unity Catalog<br/>tables, views, volumes, grants"]
    CR["Clean Rooms API<br/>rooms, assets, reviews, rules, task runs"]
    CENTRAL["Central clean room<br/>Databricks-managed serverless"]
    SYS["system.access.clean_room_events<br/>+ audit logs"]
    VOL["Governed volume<br/>plans, approvals, kits, evidence"]
  end

  SK -- "calls commands, explains results" --> WH
  B1 --> JOB
  B2 --> CENTRAL
  JOB -- "Python SDK" --> CR
  JOB --> UC
  CR --> CENTRAL
  JOB --> VOL
  SYS --> JOB
  BK -. "runs in partner workspace" .-> CR
```
