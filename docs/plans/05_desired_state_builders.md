# Session 05: Desired-state builders

Wave 1-1 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Pure functions mapping ResolvedManifest to SDK request objects (L300 §2.1–§2.3). No SDK calls.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L300 §2.

## Known issues
- **Confirmed by S2 spike runs 3 and 5 (2026-12-09; final run 5 = `docs/research/2026-12-09_sdk_spike_1209080189a3.md`):**
  - `CleanRoomRemoteDetail.creator` is **output-only**. Never set it.
  - `collaborators` must contain a creator entry `CleanRoomCollaborator(collaborator_alias=<alias>, global_metastore_id=<own GMID>)` plus each invitee with `global_metastore_id`, `invite_recipient_email` and `invite_recipient_workspace_id` (shape S2). Creator without GMID is rejected.
  - Asset in-room names must use the **adding collaborator's alias as the catalog**: `name="<alias>.<schema>.<object>"`, with `*_local_details.local_name` = the real `catalog.schema.object` (error otherwise: "catalog name should match collaborator alias").
  - Packaged rooms: `package_provider_collaborator_alias` alone creates a packaged room; **auto-approval rules are rejected in packaged mode** (add a validation rule).
  - Compliance profile in the request is **ignored**; the room inherits the workspace's (dev workspace: disabled). Treat it as a preflight check, not a create field.
  - Create takes ~60–110 s to ACTIVE.
- **D3 (2026-12-09):** no groups. The room `owner` is `ResolvedManifest.owner` (first of `owners`); the other owners get `MANAGE` in `build_grant_changes`. Grant principals are users or service principals as written in the manifest.
- **D4:** `build_output_catalog(m)` uses `ResolvedManifest.output_catalog` (default `<room>_output`, resolved by session 11).
- Sharing identifier format confirmed: `<cloud>:<region>:<metastore-uuid>:<workspace-id>:<email>`; parser updated.
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `build_clean_room(m) -> CleanRoom` exactly as L300 §2.1 (creator collaborator without invite fields; egress mapping; package_provider_collaborator_alias).
2. `build_assets(m) -> list[CleanRoomAsset]` per L300 §2.2 table, with notebook content supplied by an injected `notebook_exporter(path) -> base64`.
3. `build_rules(m)`, `build_grant_changes(m)` (catalog.PermissionsChange list), `build_output_catalog(m)`.
4. Asset rank function used by ordering (TABLE/VIEW/FOREIGN_TABLE 0, VOLUME 1, NOTEBOOK_FILE 2, JAR_ANALYSIS 3).

## Acceptance Criteria
- [ ] Both example manifests build without error.
- [ ] Packaged example sets package_provider_collaborator_alias='creator' and one invited collaborator.
- [ ] Tests compare `.as_dict()` output to expected JSON.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/builders.py`
- `tests/unit/test_builders.py`

## Dependencies
- Session 01
- Session 11: schema 1.2 model (`owners`, `owner`, `output_catalog`).
