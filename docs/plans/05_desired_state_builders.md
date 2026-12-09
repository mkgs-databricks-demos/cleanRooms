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
- **S2 spike runs 1–2 (2026-12-09):** run 1 without `CleanRoomRemoteDetail.creator` failed with `Missing required field: ...creator.collaborator_alias`; run 2 with `creator` set failed with `Request must leave creator field empty`. So `creator` is **output-only** and derived from `collaborators`; `build_clean_room` must NOT set it. The accepted `collaborators` shape (whether the creator entry carries `global_metastore_id`, whether same-metastore invitees carry it) is being settled by spike probe a0 (run 3); use the `a0` finding as the contract.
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
