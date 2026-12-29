# Clean Rooms SDK — L200-E: Verify & evidence pack

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md) · Index: [L200 index](L200_clean_rooms_sdk.md)

## Verify (optional negative-test suite)
Each test creates disposable assets in the room, checks the expected behavior and cleans up. Results go to `verify_report.json`.

| Test | Expected | How |
|---|---|---|
| V01 Run before approval | Blocked | Upload a probe notebook; trigger via a Clean Room notebook task; expect failure |
| V02 Edit resets approval | Earlier approval cleared | Approve, edit, check `review_state = PENDING` and a new etag |
| V03 Non-runner blocked | Blocked | Trigger as a principal that isn't the designated runner |
| V04 Outputs read-only | Write rejected | INSERT into an output table |
| V05 New schema per run | Distinct `output_schema_name` | Two runs; compare task runs |
| V06 Egress blocked (restricted rooms) | Call fails, visible in the run | Probe notebook makes an outbound HTTP call |
| V07 Data boundary | No direct query outside the room | Collaborator principal queries the other party's source table |
| V08 Asset removal ends access | Notebook referencing it fails | Remove the probe asset; rerun |
| V09 JAR UDF version change forces re-approval | New notebook etag, approvals reset | Point the notebook at a new versioned JAR; check review state |

These map one-to-one to the negative and edge cases regulated customers write into OQ protocols. Tests needing a second party (V03, V07) run only on targets with a real collaborator (tst, prd).

## Evidence pack
Written per run to `/Volumes/<catalog>/cleanrooms/<room>/evidence/<run_id>/`:

| Artifact | Source |
|---|---|
| `manifest.resolved.yml` + hash | L200-A |
| `preflight_report.json/.md` | L200-A |
| `plan.json/.md` + `approval.json` | L200-B/C |
| `room_snapshot.json` | `w.clean_rooms.get` (fixed and mutable fields, collaborator status, `access_restricted`) |
| `assets.json` | `w.clean_room_assets.list` + `get`, with etags and review history |
| `revisions.json` | `w.clean_room_asset_revisions.list` (notebooks) |
| `task_runs.json` | `w.clean_room_task_runs` (notebook and JAR), including `analysis_details.etag` and output-schema expiry |
| `jar_udfs.json` | JAR file name + sha256 for each notebook version that uses JAR UDFs |
| `grants.json` | `w.grants.get(securable_type="CLEAN_ROOM")` |
| `events.parquet` | `system.access.clean_room_events` filtered by `central_clean_room_id` (Public Preview) |
| `audit.parquet` | `system.access.audit` rows with `service_name = 'clean-room'` (optional) |
| `verify_report.json` | Verify suite, when run |
| `summary.md` | Readable index with a hash for every artifact |

- **Immutability:** a new folder per run, never overwritten. Retention is set in the manifest.
- **Coverage gaps:** the docs conflict on whether JAR runs appear in `clean_room_events`, so the pack always includes both `task_runs.json` and the audit extract. `summary.md` flags any run that appears in one source but not the other.

## Dependencies
L200-A/B/C outputs, system tables access (`system.access`), Databricks Python SDK.

## Testing
Golden tests on the `summary.md` structure; a dev-workspace run produces a complete pack whose hashes verify.

## Open questions
- `clean_room_events` coverage of JAR runs (docs conflict).
- Retention defaults for regulated customers (often driven by their record-retention SOPs).
