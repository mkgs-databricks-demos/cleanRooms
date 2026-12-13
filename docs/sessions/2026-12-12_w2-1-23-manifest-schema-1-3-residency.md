# Session 23 (wave 2-1): Manifest schema 1.3 with data residency and an approved-region catalogue

Build 2 · runs 430887185384271 and 859924645062431 · mode edit · branch `mg-clean-rooms-sdk-build` · 2026-12-12

## Run 859924645062431 (re-run after owner fix bfde2d4)

Status: **blocked**, but not by session 23 code. The 7 files from run 430887185384271 were still uncommitted in `owned_paths`. This run inherited them and made no further changes.

The owner fix bfde2d4 is present: `tests/unit/test_schema.py` now pins 1.3, and the unknown-version case uses 1.4.

Checks run in this run:
* `scripts/run_tests.sh` on a clean copy of the tracked tree (`git ls-files -co --exclude-standard`): **pass**, 477 passed, exit 0. `tests/unit/test_manifest_1_3.py` plus `test_schema.py`: 91 passed.
* `scripts/run_tests.sh` in place on the Git folder: **fail**, 1 test. `tests/unit/test_kit.py::test_packaged_bundle_matches_repo_bundle` sees the gitignored, untracked `bundles/collaborator_kit/.databricks/` cache (created 2026-12-12 21:51 by a bundle command, not by this session). The repo side contains `.databricks/.gitignore` and the packaged kit does not. No session 23 file is involved. The schema failures from the earlier run are gone.
* CI 'Validate examples' equivalent (`scripts/example_vars.py` vars, `--catalog main_cr`) for demo_oq, packaged_jar_provider and two_party_approval on dev, tst and prd: **pass**, 9/9 exit 0, no A19/A20 findings.
* Negative case (two_party_approval as 1.3, with `data_residency` zone eu, region ap-south-2, prd): **pass**. Exit 10, with A19 error naming catalogue 2026.12.09.
* `bundle validate`: skipped, no YAML touched.

Request (owner, high): remove the stray `bundles/collaborator_kit/.databricks/` directory before the gate runs `scripts/run_tests.sh`. Or have `test_kit.py` (or the kit packager comparison) ignore gitignored paths. Neither is in session 23's `owned_paths`.

## Run 430887185384271

Status: **blocked**. The scope is done, but `scripts/run_tests.sh` fails 2 tests in `tests/unit/test_schema.py`. That file pins schema 1.2 and is outside this session's `owned_paths`. See Requests. (Resolved by owner commit bfde2d4.)

## Scope
R1: optional `data_residency` block (schema 1.3; 1.2 unchanged). R7: versioned approved-region catalogue and a region rule (plan 23, research note 2026-12-09 sections 3 and 7).

## Changes
* `src/cleanroomsdk/manifest/schema/cleanroom.schema.json`: `x-schema-version` 1.3; `schema_version` enum adds `1.3`. New optional top-level `data_residency` with these fields:
  * `zone` (required): `eu`, `us`, `any`, or a list of allowed central regions.
  * `regime`: lower-case id, e.g. `gdpr` or `hipaa`.
  * `contributors`: party alias -> `eu`/`us`/`other`.
  * `allow_gpu_cross_geo`: default false (F7).
  * `notes`.
  
  Each value can also be a `${var.*}` reference. A new `allOf` branch refuses `data_residency` on 1.0-1.2, so 1.2 documents validate exactly as before. The 1.2 owners/owner_group branch also covers 1.3.
* `src/cleanroomsdk/manifest/regions.json` (new, ships via the `**/*.json` wheel artifact pattern): catalogue `2026.12.09`, verified 2026-12-09. Each entry has `cloud, region, zone, notes, source, verified_on`.
  * Central regions (from the research note): AWS us-east-1, us-east-2, us-west-2, ca-central-1, sa-east-1, eu-west-1 (GPU list; note says confirm in the create UI). Azure: the 11 regions listed in the docs.
  * Collaborator-only entries (`"central": false`, zone mapping only): for example aws eu-central-1 (until confirmed, open question 4), eu-west-2 (UK = `other`), il-central-1, and a few Azure/GCP regions.
* `src/cleanroomsdk/manifest/regions.py` (new): `RegionCatalogue` with these methods:
  * `lookup`, `contains`, `is_central`, `zone_of`
  * `regions(cloud, zone, central_only=)`
  * `allows(zone_spec, cloud, region)`
  
  Also `load_region_catalogue()` (cached, from package data).
* `src/cleanroomsdk/manifest/model.py`: `DataResidency` dataclass, with `allowed_regions`, `contributor_zone(alias)`, `to_dict()` and `from_dict()`. New field `ResolvedManifest.data_residency` (default None, so existing constructors are unaffected).
* `src/cleanroomsdk/manifest/rules.py`:
  * **A19**: `clean_room.region` must be a central catalogue region for `clean_room.cloud`. It is an error on 1.3 and a warning on 1.0-1.2, so older manifests keep validating. The message names the catalogue version and the approved regions.
  * **A20**: `data_residency.contributors` keys must be party aliases, and regions in an explicit `zone` list must be central catalogue regions.
* `src/cleanroomsdk/manifest/__init__.py`: exports `DataResidency`, `RegionCatalogue`, `load_region_catalogue`.
* `tests/unit/test_manifest_1_3.py` (new, 25 tests): 1.2 example still valid and unchanged; 1.2 with `data_residency` refused; 1.3 with and without the block; region list; 8 schema negative cases; A19 error on 1.3, warning on 1.2, collaborator-only region refused as central; A20 alias and region-list cases; catalogue versioned, no duplicates, `allows` semantics, unknown zone refused; every example's region is central.

## Decisions
* No example was changed. All three still validate as 1.2, `demo_oq` backs Monday's demo room, and the existing 1.2 tests pin the examples (`test_schema.py` line 28, `test_loader_rules.py` line 41). `tests/fixtures/example_vars.json` needs no new variables.
* R2 (central region inside the declared zone) and R3 are not part of this session. R3 already exists as A04. Plan 24 implements R2 as live preflight checks. The catalogue offers `allows()` for that.
* A19 is a warning, not an error, below 1.3, so a 1.2 manifest in a region missing from the catalogue does not start to fail.

## Checks
* `scripts/run_tests.sh`: **fail**, 475 passed and 2 failed. Both failures are in `tests/unit/test_schema.py` (not owned):
  * `test_schema_version_1_2`: asserts `x-schema-version == "1.2"` and enum `[1.0, 1.1, 1.2]`.
  * `test_negative_cases_rejected[unknown schema version]`: uses `"1.3"` as the unknown version.
  
  All 25 new tests pass. The run included the in-progress changes from sessions 21 and 22.
* CI 'Validate examples' equivalent on dev, tst and prd for all 3 examples, run with `scripts/example_vars.py` vars on a /tmp copy: **pass** (exit 0, no A19/A20 findings).
* CLI on a 1.3 variant of two_party_approval with `data_residency`: prd exit 0. The same variant with region ap-south-2 exits 10 with A19 error: **pass**.
* `bundle validate`: skipped (no YAML touched).

## Requests
* **owner (high):** update `tests/unit/test_schema.py` for schema 1.3:
  * Line 25-27: rename to `test_schema_version_1_3`; assert `SCHEMA["x-schema-version"] == "1.3"` and the enum `== ["1.0", "1.1", "1.2", "1.3"]`. Keep line 28 (examples are 1.2).
  * Line 64: change the "unknown schema version" mutation from `"1.3"` to `"1.4"`.
  * Optional: line 1 docstring says "(schema 1.2)".
  
  With that change `run_tests.sh` should exit 0. No session owns this file, so the plan's `owned_paths` missed it.

## For sessions 24 and 25
* Use `m.data_residency` (None when absent) and `load_region_catalogue()`.
* `cat.allows(dr.zone, cloud, region)` accepts zone names, `any`, or an explicit tuple of regions.
* For collaborator metastore regions use `zone_of` / `contains`, because collaborator regions may be `central: false` entries. Use `is_central` only for the room region.
* Evidence: record `cat.version` and `cat.verified_on`, plus `dr.to_dict()`.
