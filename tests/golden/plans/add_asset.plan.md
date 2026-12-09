# Clean room plan: `study_xyz` (dev)

Plan `2026-12-09T12-00-00Z_11a2e1` · author `planner@example.com` · created 2026-12-09T12:00:00Z

* plan_sha256: `11a2e15247c20cb8ec67b7029d741733b4300259b332d168316113bebf4475e7`
* manifest_sha256: `794ef2696ab6c395f09c183bd55dac7a3f13c7fa198e1d0a37ed3575916f2610`
* live_snapshot_sha256: `c65a048dcc5347c2c6f7b168703901167cd91fad53650cec71d5b7e1f8b3c848`
* room exists: yes
* allow_destructive: no
* actions: 1 (0 destructive)

## Settings you can't change later

These are fixed once the room exists. A change is reported as drift (exit 20) and never applied; delete-and-recreate is a manual decision.

| Setting | Manifest | Live | Status |
| --- | --- | --- | --- |
| `name` | `study_xyz` | `study_xyz` | match |
| `remote_detailed_info.cloud_vendor` | `aws` | `aws` | match |
| `remote_detailed_info.collaborators` | `[{"alias":"creator","global_metastore_id":"aws:us-east-1:00000000-0000-0000-0000-000000000000"},{"alias":"partner_a","email":"steward@partner-a.example.com","global_metastore_id":"aws:us-east-1:11111111-1111-1111-1111-111111111111"}]` | `[{"alias":"creator","global_metastore_id":"aws:us-east-1:00000000-0000-0000-0000-000000000000"},{"alias":"partner_a","email":"steward@partner-a.example.com","global_metastore_id":"aws:us-east-1:11111111-1111-1111-1111-111111111111"}]` | match |
| `remote_detailed_info.egress_network_policy` | `{"allowed_internet_destinations":[],"restriction_mode":"RESTRICTED_ACCESS"}` | `{"allowed_internet_destinations":[],"restriction_mode":"RESTRICTED_ACCESS"}` | match |
| `remote_detailed_info.package_provider_collaborator_alias` | (none) | (none) | match |
| `remote_detailed_info.region` | `us-east-1` | `us-east-1` | match |

## Destructive actions

None.

## Actions

### 2. assets

| # | Op | Type | Name | Class | Note |
| --- | --- | --- | --- | --- | --- |
| 1 | add | VIEW | `creator.study.cohort_summary` | MUTABLE_ASSET |  |
