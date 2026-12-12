# Session 24: Residency preflight checks

**Build 2, wave 2-2 · mode: edit · depends on: 23**

## Inputs
* Research note recommendations R2 and R3; session 23's `data_residency` block and region catalogue.

## Work
1. **R2 / R3:** new preflight checks (next free P-codes) that compare the room region and each collaborator's metastore region (from its global metastore id) with `data_residency`, and that every volume asset's storage is in the same cloud and region (needed for volumes in a room).
2. Findings follow the existing preflight report format; errors stop `plan` with exit 10.

## Done when
* Unit tests on recorded metastore and volume metadata for pass, warning and error cases. `scripts/run_tests.sh` exits 0.
