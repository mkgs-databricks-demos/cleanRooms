# Session 24 (wave 2-2): Residency preflight checks

Build 2 · run 598033224056625 · mode edit · branch `mg-clean-rooms-sdk-build` (HEAD 87fff24) · continuation 0 · 2026-12-13

## Status: pass

## Scope
R2/R3 preflight checks: room and collaborator regions against `data_residency`; volume storage in the same cloud and region (plan 24). The plan and the manifest scope agree.

## Changes
* `src/cleanroomsdk/manifest/preflight.py`: three new live checks, using the next free P-codes.
  * **P10 (R2):** the central room region must be an approved central region in the region catalogue, and it must satisfy `data_residency.zone` (`cat.is_central` + `cat.allows`). The check runs on the manifest region, and also on the creator metastore region when that differs. It fails closed: an uncatalogued or collaborator-only region is an error. Messages name the catalogue version and its `verified_on` date.
  * **P11 (R2/R3):** checks each party's metastore region. For collaborators that region comes from `global_metastore_id`; for the creator it is the live creator metastore region. The region's catalogue zone (`zone_of`) must equal the zone declared in `data_residency.contributors`.
    * An uncatalogued region is an error when the party has a declared zone, and a warning otherwise.
    * A party with no declared zone is allowed. This covers the research note's EU-hosted room with a US sponsor.
    * There can be at most 2 collaborator regions other than the live central region (F3). This is the live counterpart of A04.
  * **P12:** checks every `type: volume` asset with `w.volumes.read`. These are errors:
    * the volume is missing;
    * the volume is in a metastore other than the creator's;
    * the storage scheme is on another cloud (`s3`→aws, `abfss`/`wasbs`→azure, `gs`→gcp);
    * the resolved storage region is not the room region.
    
    The region comes from the new `PreflightOptions.storage_regions` (storage prefix → region; longest prefix wins), or from what the URL encodes (S3 access point ARN, regional S3 host). If an external volume's region cannot be resolved, P12 gives a warning. A managed volume in the creator metastore is accepted.
  * New public helpers: `storage_cloud`, `storage_region`, `BASE_CHECKS`, `RESIDENCY_CHECKS`, `PreflightResult`.
  * New `PreflightOptions` fields: `residency_checks`, `region_catalogue`, `storage_regions`.
  * `run_preflight` runs P10–P12 only when `manifest.data_residency` is set, or when forced with `residency_checks=True`. It returns `PreflightResult`, a `list` subclass with `checks_run`.
  * `render_report(findings, checks=None)` lists the checks that ran, plus any code that has a finding. Report format, ordering and the exit-10 path are unchanged: `cmd_preflight` maps `has_errors` to `ExitCode.VALIDATION` (10).
* `tests/unit/test_preflight_residency.py` (new, 25 tests). The tests use recorded `GetMetastoreSummaryResponse` and `VolumeInfo` metadata (`from_dict`) and cover pass, warning and error cases for P10–P12. They also cover the storage helpers, and `run_preflight`/`render_report` with and without `data_residency`. That test reuses session 03's healthy `FakeW` from `test_preflight.py`.

## Decisions
* **The residency checks are gated on the 1.3 `data_residency` block.** This matches session 23's "1.2 unchanged" decision. It also keeps `tests/unit/test_preflight.py::test_run_preflight_all_pass_and_context_client` passing (not owned): that test pins the report's check list to A05, P01–P09. Side effect: on 1.0–1.2 manifests, P12's volume cloud/region check does not run unless `residency_checks=True` is passed.
* **P11 bases the R3 count on the live central region.** The static A04 rule uses the manifest region. The two give the same result unless P04 already reports a region mismatch.
* **P12 accepts managed volumes in the creator metastore without resolving a region.** Managed storage belongs to that metastore. Catalog-level managed locations in a different bucket region would not be caught unless their prefix is given in `storage_regions`.

## Checks
* Branch: the Git folder is on `mg-clean-rooms-sdk-build`. **Pass.**
* `scripts/run_tests.sh` from build_root: exit 0. JUnit counts: 514 tests, 0 failures, 0 errors, 0 skipped. Of these, 25 are in `test_preflight_residency.py`, and the existing `test_preflight.py` still passes. The run included session 25's uncommitted files from the same wave. **Pass.**
* `bundle validate --strict`: skipped, because no YAML was touched.

## Requests
None.

## For later sessions
* Session 27 / the deploy job: to run P10–P12 on a 1.2 manifest, pass `PreflightOptions(residency_checks=True)`. To check external volumes whose URL does not encode a region, pass `storage_regions`. Neither is wired into the CLI (`cli.py` is not owned here). The CLI help still says "A05, P01–P09".
