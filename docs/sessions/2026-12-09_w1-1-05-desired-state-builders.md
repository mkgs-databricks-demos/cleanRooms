# Session 05 (wave 1-1): Desired-state builders

Run 118816615249171 · mode edit · status pass · 2026-12-09

## Scope
Pure functions mapping ResolvedManifest to SDK request objects (L300 §2.1–§2.3). No SDK calls.

## Changes
* `src/cleanroomsdk/builders.py` (new)
  * `build_clean_room(m, *, creator_global_metastore_id)`: owner = `m.owner` (D3), egress mapping (restricted -> RESTRICTED_ACCESS, else FULL_ACCESS; FQDN/TCP allowlist), `package_provider_collaborator_alias`, collaborators in S2 shape (creator alias + own GMID, no invite fields; invitees with GMID, email, int workspace id). `creator` and compliance profile are never set.
  * `build_assets(m, notebook_exporter)` / `build_asset`: L300 §2.2 table (table with partitions via `sharing.Partition`, view/metric_view -> VIEW, foreign_table, volume, notebook -> NOTEBOOK_FILE, jar_analysis). UC in-room names are `<creator_alias>.<schema>.<object>`; notebooks use the file stem; JAR paths rewritten to `/Volumes/<alias>/...`. Output sorted by (rank, name).
  * `build_rules` (raises ManifestError for rules in packaged rooms), `build_grant_changes` (adds only, merged per principal; owners after the first get MANAGE), `desired_grants`, `privilege`, `build_output_catalog` (`m.output_catalog`, D4).
  * `asset_rank` / `ASSET_RANK`: TABLE/VIEW/FOREIGN_TABLE 0, VOLUME 1, NOTEBOOK_FILE 2, JAR_ANALYSIS 3. Accepts enum, enum value or manifest type.
* `tests/unit/test_builders.py` (new): 15 tests comparing `.as_dict()` to expected JSON for both example manifests, plus edge cases.

## Decisions and assumptions
* `ResolvedManifest` has no creator global metastore id (L300 sketch used `m.creator_gmid`). It is a runtime fact, so `build_clean_room` takes it as a required keyword argument (`creator_global_metastore_id`, e.g. from `w.metastores.summary().global_metastore_id`). Callers (plan/apply, session 06+) must pass it.
* Relative notebook paths are resolved against the manifest's directory before being handed to `notebook_exporter`.
* JAR analysis `volume_path` (`/Volumes/<catalog>/...`) is rewritten to the in-room path `/Volumes/<creator_alias>/...` (L300 §2.2 note, spike f).
* `build_grant_changes` emits additions only; removals of live-only grants belong to the diff (session 06). The room owner gets no grant.
* `organization_name` is not sent on invitees (not in the L300 / S2 accepted shape).

## Checks
* `scripts/run_tests.sh -q` (full offline suite): exit 0.
* `tests/unit/test_builders.py`: 15 passed.
* Acceptance: both example manifests build; packaged example sets `package_provider_collaborator_alias='creator'` with exactly one invited collaborator; tests compare `.as_dict()` to expected JSON.
* No YAML touched, so `bundle validate` was not needed.

## Requests for other sessions
* Session 06 (diff/plan) and the apply engine: call `build_clean_room(m, creator_global_metastore_id=...)` with the live metastore GMID, and use `builders.asset_rank` for ordering.

## Files modified
* `src/cleanroomsdk/builders.py`
* `tests/unit/test_builders.py`
