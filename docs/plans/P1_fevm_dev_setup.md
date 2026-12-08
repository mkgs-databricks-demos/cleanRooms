# Manual prerequisite P1: FEVM dev setup

Owner: Matt (needs grants, groups and metastore privileges that unattended sessions may not change).

## Steps
1. Open `setup/fevm_dev_setup.py` from the repo on FEVM, attach serverless compute.
2. Set widgets: `catalog` (default `dev_cleanrooms`), `run_as_sp` (application ID of the run-as service principal), `approvers` (comma-separated emails, at least two people), `dry_run=false`.
3. Run all. It creates or checks the catalog, `cleanrooms` schema, the six volumes, the four `cr_*_dev` groups, grants, and a small `examples` schema with sample tables; then writes `docs/research/fevm_dev_setup_report.md`.
4. Commit the report to the build branch.

## Done when
`docs/research/fevm_dev_setup_report.md` exists on the branch and shows no FAIL rows.
