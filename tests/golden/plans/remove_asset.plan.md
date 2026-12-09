# Clean room plan: `study_xyz` (dev)

Plan `2026-12-09T12-00-00Z_edc836` · author `planner@example.com` · created 2026-12-09T12:00:00Z

* plan_sha256: `edc836434dc015341854281c06ec4cdba0bd787ac8b8efb903ffd6cdb0f96858`
* manifest_sha256: `794ef2696ab6c395f09c183bd55dac7a3f13c7fa198e1d0a37ed3575916f2610`
* live_snapshot_sha256: `68e4ce234e688c23da621079d3434d7c9b2e99a2e06a74f64dda2c6d524bb24b`
* room exists: yes
* allow_destructive: no
* actions: 1 (1 destructive)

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

> **WARNING: 1 destructive action(s)**, **recorded but NOT applied** (re-plan with --allow-destructive to apply them).

* **DESTRUCTIVE** #1 `remove` TABLE `creator.study.legacy`: not in the manifest; removing it breaks runs that use it

## Actions

### 2. assets

| # | Op | Type | Name | Class | Note |
| --- | --- | --- | --- | --- | --- |
| 1 | **remove** (destructive) | TABLE | `creator.study.legacy` | MUTABLE_ASSET, DESTRUCTIVE | not in the manifest; removing it breaks runs that use it |
