# Manual prerequisite P1: Dev setup

Owner: the project owner (needs grants, groups and metastore privileges that unattended sessions may not change).

## Steps
1. Open `setup/dev_setup.py` from the repo on the dev workspace, attach serverless compute.
2. Create the four `cr_*_dev` groups as **account-level** groups (account console) and add members, or plan to use user emails for dev.
3. Set widgets: `catalog` (required; the catalog must already exist), `run_as_sp` (application ID of the run-as service principal), the four role-principal widgets (account group names or user emails), `approvers` (two or more people), `remove_workspace_local_groups=true` once (cleans up v1's unusable local groups), `dry_run=false`.
4. Run all. It creates or checks the catalog, `cleanrooms` schema, the six volumes, the four `cr_*_dev` groups, grants, and a small `examples` schema with sample tables; then writes `docs/research/dev_setup_report.md`.
5. Commit the report to the build branch.

## Done when
`docs/research/dev_setup_report.md` exists on the branch and shows no FAIL rows.
