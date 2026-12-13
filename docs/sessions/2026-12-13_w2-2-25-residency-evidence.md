# Session 25 (wave 2-2): Residency evidence

Build 2 · run 598033224056625 · mode edit · branch `mg-clean-rooms-sdk-build` (HEAD 87fff24) · 2026-12-13

Status: **pass**.

## Scope
R6: `residency.json` in the evidence pack and a residency section in `summary.md` (plan 25).

## Changes
* `src/cleanroomsdk/evidence/pack.py`:
  * New `build_residency(manifest, room_raw, preflight_report, catalogue=None)`. It returns None when the manifest has no `data_residency`. Otherwise it returns a document with these keys:
    * `declared`: `DataResidency.to_dict()`.
    * `catalogue`: `{version, verified_on}`.
    * `room`: cloud and region from the live room `remote_detailed_info`, with the manifest values as fallback. Also `source`, the manifest cloud and region, the catalogue `zone`, `central` and `allowed` (via `RegionCatalogue.allows(zone)`).
    * `collaborators`: one entry per party, from the live room collaborators' global metastore ids, or from the manifest when the room does not exist. Each entry has `zone`, `declared_zone` and `zone_matches_declared`.
    * `preflight`: the residency checks and findings from the run's `preflight_report.json`.
    * `flags`.
  * `collect_artifacts` appends `residency.json` after the `ARTIFACT_NAMES` artifacts, only when `data_residency` is declared. It is hashed and listed in the artifacts table like every other artifact. The preflight findings iterable is materialised once.
  * Residency checks are taken from `preflight.RESIDENCY_CHECKS` when that is published. Session 24 publishes P10-P12. Otherwise any `P<n>` code outside P01-P09 is used.
  * Flags are raised for these cases:
    * the live region differs from the manifest region;
    * the room region is not central;
    * the room region is not allowed by the zone;
    * a collaborator region is missing from the catalogue;
    * a collaborator zone differs from the declared contributor zone;
    * a residency preflight error.
  * `render_summary(..., residency=None)` always writes a `## Data residency` section before `## Collaborator status`. When nothing is declared it writes "Not declared". Otherwise it shows the declared zone and regime, the catalogue version, the room and each collaborator, the residency preflight results and `* FLAG` lines.
  * Removed a function-local `import json` in `write_pack` (json is now a module import).
* `tests/golden/evidence_summary.md`: adds the "Not declared" residency section (1.2 example).
* `tests/golden/evidence_summary_residency.md` (new): golden summary for a 1.3 manifest with zone us, recorded live room and a residency preflight report. The catalogue version and date are masked.
* `tests/unit/test_evidence_residency.py` (new, 12 tests), all on the recorded room snapshot (`tests/fixtures/live/room_with_assets.json`):
  * not declared;
  * written, hashed and listed;
  * deterministic bytes;
  * eu zone mismatch flags;
  * live vs manifest region;
  * explicit region list;
  * room missing (manifest fallback);
  * preflight results from the runs folder;
  * published `RESIDENCY_CHECKS` win;
  * report without residency checks;
  * `build_residency` None;
  * golden.

## Decisions
* `residency.json` is only emitted when `data_residency` is declared. This keeps the `ARTIFACT_NAMES` contract (`exporters.py`, not owned) and the existing assertion `res.artifacts == ARTIFACT_NAMES` in `tests/unit/test_evidence.py` (not owned) unchanged for 1.0-1.2 manifests.
* Residency preflight results are read from the `preflight_report.json` artifact. That artifact is rendered from findings passed in, or read from `runs/<run_id>/`. This covers both the CLI path and the deploy-job path.

## Checks
* Branch check: on `mg-clean-rooms-sdk-build`. **pass**
* `tests/unit/test_evidence_residency.py` plus the existing evidence tests (`test_evidence.py`, `test_evidence_run_ids.py`, `test_evidence_coverage_partner.py`): 12 + 28 passed. **pass**
* The golden file in the repo is byte-identical to the one the test generated. **pass**
* `scripts/run_tests.sh` from build_root: exit 0, 514 passed. The run includes session 24's uncommitted preflight changes. **pass**
* `bundle validate`: skipped, no YAML touched.

## Requests
None.

## Files modified
* `src/cleanroomsdk/evidence/pack.py`
* `tests/golden/evidence_summary.md`
* `tests/golden/evidence_summary_residency.md`
* `tests/unit/test_evidence_residency.py`
