# Session 23: Manifest schema 1.3 with data residency and an approved-region catalogue

**Build 2, wave 2-1 · mode: edit · depends on: —**

## Inputs
* `docs/research/2026-12-09_cross_region_gdpr_clinical_trials.md`, recommendations R1 and R7 (read the note; it is the source for the fields and the region list).

## Work
1. **R1:** schema 1.3 adds an optional `data_residency` block (the regime and the regions the room's data may reside in, per the research note). Schema 1.2 manifests keep validating unchanged.
2. **R7:** a versioned approved-region catalogue shipped with the wheel (cloud, region, notes, source and date), and a rule that the manifest's `clean_room.region` is in it.
3. Update `examples/*` only where needed and `tests/fixtures/example_vars.json` for new variables.

## Done when
* Every example validates on dev, tst and prd (CI 'Validate examples').
* Unit tests: 1.2 still valid, 1.3 with and without `data_residency`, region outside the catalogue rejected. `scripts/run_tests.sh` exits 0.
