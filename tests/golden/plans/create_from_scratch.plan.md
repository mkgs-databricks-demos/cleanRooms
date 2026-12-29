# Clean room plan: `study_xyz` (dev)

Plan `2026-12-09T12-00-00Z_b8bd99` · author `planner@example.com` · created 2026-12-09T12:00:00Z

* plan_sha256: `b8bd99f1c440f03f07a1347aae5c34c481409fd03a2aab31b485418ef4b1682e`
* manifest_sha256: `794ef2696ab6c395f09c183bd55dac7a3f13c7fa198e1d0a37ed3575916f2610`
* live_snapshot_sha256: `24afdf2fab56e1f7ca290d9648ff6e9fad51bcc9d5353b781d6c118287d3c7b3`
* room exists: no (will be created)
* allow_destructive: no
* actions: 8 (0 destructive)

## Settings you can't change later

These are fixed once the room exists. A change is reported as drift (exit 20) and never applied; delete-and-recreate is a manual decision.

| Setting | Manifest | Live | Status |
| --- | --- | --- | --- |
| `name` | `study_xyz` | (absent) | set on create |
| `remote_detailed_info.cloud_vendor` | `aws` | (absent) | set on create |
| `remote_detailed_info.collaborators` | `[{"alias":"creator","global_metastore_id":"aws:us-east-1:00000000-0000-0000-0000-000000000000"},{"alias":"partner_a","email":"steward@partner-a.example.com","global_metastore_id":"aws:us-east-1:11111111-1111-1111-1111-111111111111"}]` | (absent) | set on create |
| `remote_detailed_info.egress_network_policy` | `{"allowed_internet_destinations":[],"restriction_mode":"RESTRICTED_ACCESS"}` | (absent) | set on create |
| `remote_detailed_info.package_provider_collaborator_alias` | (none) | (absent) | set on create |
| `remote_detailed_info.region` | `us-east-1` | (absent) | set on create |

## Destructive actions

None.

## Actions

### 0. create_room

| # | Op | Type | Name | Class | Note |
| --- | --- | --- | --- | --- | --- |
| 1 | create | room | `study_xyz` | MUTABLE_ROOM | create_and_wait, then assert fixed settings |

### 2. assets

| # | Op | Type | Name | Class | Note |
| --- | --- | --- | --- | --- | --- |
| 2 | add | TABLE | `creator.study.cohort` | MUTABLE_ASSET |  |
| 3 | add | VIEW | `creator.study.cohort_summary` | MUTABLE_ASSET |  |
| 4 | add | NOTEBOOK_FILE | `overlap` | MUTABLE_ASSET |  |

### 3. output_catalog

| # | Op | Type | Name | Class | Note |
| --- | --- | --- | --- | --- | --- |
| 5 | create | output_catalog | `study_xyz_output` | MUTABLE_GOV | create-once; skipped (not failed) on the metastore catalog quota |

### 5. grants

| # | Op | Type | Name | Class | Note |
| --- | --- | --- | --- | --- | --- |
| 6 | grant | grant | `browser@example.com` | MUTABLE_GOV |  |
| 7 | grant | grant | `reviewer@example.com` | MUTABLE_GOV |  |
| 8 | grant | grant | `runner@example.com` | MUTABLE_GOV |  |
