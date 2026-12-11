# Clean room plan: `study_xyz` (dev)

Plan `2026-12-09T12-00-00Z_53c14c` · author `planner@example.com` · created 2026-12-09T12:00:00Z

* plan_sha256: `53c14cb9146e59807fe5578c0b5cd5515d1a4961ac09b6205125e3e3f2fa7d88`
* manifest_sha256: `794ef2696ab6c395f09c183bd55dac7a3f13c7fa198e1d0a37ed3575916f2610`
* live_snapshot_sha256: `d7b96d43257375d2ec9ca3f2df09ebe5396a689f6a5bcc418a56824539188f87`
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
| `remote_detailed_info.egress_network_policy` | `{"allowed_internet_destinations":[],"restriction_mode":"RESTRICTED_ACCESS"}` | `{"allowed_internet_destinations":[],"restriction_mode":"FULL_ACCESS"}` | **DRIFT** |
| `remote_detailed_info.package_provider_collaborator_alias` | (none) | (none) | match |
| `remote_detailed_info.region` | `us-east-1` | `us-west-2` | **DRIFT** |

> **Fixed-setting drift: this plan cannot be applied (exit 20).** 2 fixed setting(s) differ from the manifest: `remote_detailed_info.region`, `remote_detailed_info.egress_network_policy`.

## Destructive actions

None.

## Actions

No mutable changes. The fixed-setting drift above blocks apply.
