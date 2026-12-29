# Clean Rooms SDK — L200-B: Plan / apply engine

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md) · Index: [L200 index](L200_clean_rooms_sdk.md)

## Purpose
Compare the ResolvedManifest with the live clean room, produce a deterministic plan, and apply only mutable changes. This is the only component that changes state. See [diagram 02](../diagrams/mermaid/02_plan_apply_sequence.md).

## State model
| Field class | Examples | Behavior |
|---|---|---|
| Fixed | name, package provider, cloud, region, egress policy, collaborator set | Drift gives exit 20; delete-and-recreate is a separate manual decision |
| Mutable: room | `enable_shared_output`, `owner`, `comment` | `w.clean_rooms.update` |
| Mutable: assets | add/remove tables, views, volumes, notebooks, JARs; partitions; notebook content (new version, approvals reset) | `w.clean_room_assets.create/update/delete` |
| Mutable: governance | UC grants, auto-approval rules, output catalog (create-once) | `w.grants.update(securable_type="CLEAN_ROOM")` or SQL GRANT; `w.clean_room_auto_approval_rules`; `create_output_catalog` |

## Plan format
`plan.json` holds `plan_version`, `room`, `target`, `author`, `manifest_sha256`, `live_snapshot_sha256`, `fixed_drift[]`, ordered `actions[]` (`seq`, `op`, `type`, `name`, `detail`, `note`), `destructive_actions[]` and `plan_sha256`.

- `plan_sha256` covers the manifest hash, the live-snapshot hash, the action list and the `allow_destructive` flag. The approval gate (L200-C) signs this value.
- `plan.md` is the readable view: fixed settings first, then mutable actions by type, with destructive actions highlighted.
- Removing assets or revoking grants is destructive. Those actions are recorded but not applied unless the plan was made with `--allow-destructive` and the approval covers it.

## Apply order and behavior
1. `create_room` (only if absent): `w.clean_rooms.create_and_wait` (20-minute timeout), then re-read and assert the fixed fields match. `access_restricted = CSP_MISMATCH` marks the affected collaborators as blocked.
2. Room updates (shared output, owner, comment).
3. Assets in dependency order: tables/views/foreign tables, volumes, notebooks, JAR analyses. One `for_each` iteration each, retried on retryable errors, polled until `ACTIVE`. `PERMISSION_DENIED` fails the iteration with a fix hint.
4. Output catalog (create if absent; fail on `NOT_ELIGIBLE`).
5. Auto-approval rules (create/update/delete to match).
6. UC grants (grant missing; revoke only when allowed).

- **Idempotency:** each action re-reads live state and skips anything already converged. Re-running a successful plan changes nothing.
- **Staleness:** apply recomputes the live-snapshot hash first; a mismatch stops with exit 30.
- **Partial failure:** completed actions are recorded by sequence number; a re-run resumes, and the run ends with exit 50.
- **Retries:** HTTP 429/5xx and `TEMPORARILY_UNAVAILABLE` retry with exponential backoff (5 attempts, 2 to 32 s, jitter).

## SDK mapping (databricks-sdk 0.172.0)
| Op | SDK call |
|---|---|
| create_room | `w.clean_rooms.create_and_wait(CleanRoom(name, owner, comment, enable_shared_output, remote_detailed_info=CleanRoomRemoteDetail(cloud_vendor, region, collaborators, egress_network_policy, package_provider_collaborator_alias)))` |
| read | `w.clean_rooms.get`, `w.clean_room_assets.list/get`, `w.clean_room_auto_approval_rules.list`, `w.grants.get` |
| assets | `w.clean_room_assets.create/update/delete` |
| output catalog | `w.clean_rooms.create_output_catalog` |
| rules | `w.clean_room_auto_approval_rules.create/update/delete` |
| grants | `w.grants.update(securable_type="CLEAN_ROOM", full_name, changes)`; SQL GRANT fallback |

Notebook content is uploaded as the base64 HTML export. Field-level mapping is in the L300.

## Dependencies
L200-A, L200-C, Databricks Python SDK.

## Testing
- Diff-engine unit tests with recorded live-state fixtures per field class.
- Golden-file tests on `plan.json` / `plan.md`.
- Dev-workspace integration: create a dev room; re-run gives no actions; a manifest change gives the exact action list; a fixed-field change gives exit 20.

## Open questions
- Compliance profile on create: settable or only inherited? The engine asserts, never sets (L300 S2b).
- Packaged mode via the provider alias alone, two-party only (L300 S2c).
- JAR analyses can't be started programmatically; scheduled JAR code uses the JAR UDF pattern (L300 section 5.1).
