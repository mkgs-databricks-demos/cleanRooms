# Clean room plan: `study_xyz` (dev)

Plan `2026-12-09T12-00-00Z_13a5af` · author `planner@example.com` · created 2026-12-09T12:00:00Z

* plan_sha256: `13a5afc33ce702252ece06db5d37bcb20fbad54bba41cea6a2e59a506b101e37`
* manifest_sha256: `794ef2696ab6c395f09c183bd55dac7a3f13c7fa198e1d0a37ed3575916f2610`
* live_snapshot_sha256: `28df60735b84dd88ecf605bf31a251a4be528a30b3e9afdf5f972642463634f5`
* room exists: yes
* allow_destructive: no
* actions: 0 (0 destructive)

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

No changes. The room matches the manifest.
