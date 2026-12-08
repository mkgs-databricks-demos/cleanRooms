# 04 — Two-party topology

Clean Rooms SDK · Matthew Giglia | Field Engineering · v0.1 · 2026-12-07

```mermaid
flowchart TB
  subgraph CREATOR["Creator account / metastore"]
    CW["Creator workspace<br/>compliance profile = room standard"]
    CJ["cleanroomsdk job<br/>plan > approve > apply"]
    CD["Creator data<br/>tables, views, volumes"]
    CO["Creator output catalog"]
    CE["Evidence volume"]
    CW --- CJ
    CJ --> CE
  end

  subgraph CENTRAL["Central clean room - Databricks-managed"]
    RM["Clean room<br/>region, egress policy, type fixed at create"]
    NB["Approved notebooks / JAR analyses"]
    SV["Serverless compute"]
    RM --- NB
    NB --> SV
  end

  subgraph P1["Collaborator A account / metastore"]
    AW["Collaborator workspace<br/>must match compliance profile"]
    AK["Collaborator kit<br/>preflight > plan > apply > review"]
    AD["Collaborator A data"]
    AO["Collaborator A output catalog"]
    AW --- AK
  end

  subgraph P2["Collaborator B ... up to 9"]
    BW["Collaborator workspace"]
    BK["Collaborator kit"]
    BW --- BK
  end

  CJ -- "create room, invite by sharing identifier" --> RM
  CD -- "OpenSharing to central only" --> RM
  AD -- "OpenSharing to central only" --> RM
  AK -- "grants, assets, reviews" --> RM
  BK -- "grants, assets, reviews" --> RM
  SV -- "runner-only output, 30-day expiry" --> CO
  SV -- "runner-only output, 30-day expiry" --> AO
  SV -. "shared output schema, if enabled" .-> CO
  SV -. "shared output schema, if enabled" .-> AO
  CD x--x AD
```
