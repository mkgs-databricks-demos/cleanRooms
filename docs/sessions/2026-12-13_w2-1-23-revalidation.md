# Session 23 (wave 2-1): re-validation in run 598033224056625

Build 2 · run 598033224056625 · mode edit · branch `mg-clean-rooms-sdk-build` · continuation 0 · 2026-12-13

Earlier work: [2026-12-12_w2-1-23-manifest-schema-1-3-residency.md](2026-12-12_w2-1-23-manifest-schema-1-3-residency.md) (runs 430887185384271 and 859924645062431).

## Status: pass (already completed; re-validated)

The 7 session 23 files from run 430887185384271 are still uncommitted in `owned_paths`. This run inherited them unchanged and made no code edits:

* `src/cleanroomsdk/manifest/schema/cleanroom.schema.json`
* `src/cleanroomsdk/manifest/model.py`
* `src/cleanroomsdk/manifest/rules.py`
* `src/cleanroomsdk/manifest/__init__.py`
* `src/cleanroomsdk/manifest/regions.py` (new)
* `src/cleanroomsdk/manifest/regions.json` (new)
* `tests/unit/test_manifest_1_3.py` (new)

Two things blocked the earlier runs. Both are now resolved on the branch:
* Run 430887185384271: `tests/unit/test_schema.py` pinned schema 1.2. Owner commit bfde2d4 fixed it.
* Run 859924645062431: `test_kit.py::test_packaged_bundle_matches_repo_bundle` saw the gitignored `bundles/collaborator_kit/.databricks/` cache. Commit cf72a5c fixed it, and the wave 2-1 sync pulled that commit at the start of this run.

## Checks (run in this session)

* Branch: Git folder is on `mg-clean-rooms-sdk-build`, HEAD cf72a5c. **Pass.**
* `scripts/run_tests.sh` from build_root: exit 0, **477 passed**. **Pass.**
* CI 'Validate examples' equivalent (`scripts/example_vars.py` vars, `--catalog main_cr`), run on a /tmp copy. demo_oq, packaged_jar_provider and two_party_approval on dev, tst and prd: 9/9 exit 0, with no A19/A20 findings. **Pass.**
* Negative case, on a /tmp copy: two_party_approval as 1.3, with `data_residency` zone eu / gdpr and region ap-south-2, on prd. Exit 10 with an A19 error naming catalogue 2026.12.09 and the approved AWS central regions. **Pass.**
* Positive case: the same 1.3 variant with the original region us-east-1 on prd. Exit 0. **Pass.**
* `bundle validate --strict`: skipped, because no YAML was touched.

## Requests

None.

## For sessions 24 and 25

Unchanged from the 2026-12-12 summary:
* Use `m.data_residency` and `load_region_catalogue()`.
* Call `cat.allows(zone, cloud, region)`.
* Use `zone_of` / `contains` for collaborator regions.
* Record `cat.version` and `cat.verified_on` in evidence.
