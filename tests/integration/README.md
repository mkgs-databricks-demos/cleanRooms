# Integration tests (dev workspace)

Matthew Giglia | Field Engineering · cleanroomsdk Build 1 session 09 · 2026-12-09

`run_dev_cycle.py` is the D5 integration cycle, run by the Bundle 1 job `cleanroomsdk_integration_dev`
(`bundles/room_infra`, target `dev` only). Steps 0–8: D6 sweep, create, no-op re-plan, partner notebook mode +
review, `verify` (dev subset), `run-notebook`, `copy-out`, `evidence` + `status`, cleanup in `finally`.
It writes `/Volumes/<catalog>/cleanrooms/runs/integration/<room>/cycle_result.json` and exits non-zero when a
step fails.

* Offline: `python tests/integration/run_dev_cycle.py --dry-run` prints the step plan (no API calls);
  `test_dry_run.py` runs in `scripts/run_tests.sh` (not marked `integration`).
* Live: only through the job (`bundle run cleanroomsdk_integration_dev -t dev`); edit sessions never run it.

## Dev variables
Derived at runtime for the same-metastore self-invite (`examples/README.md`): every principal is the run-as
user (`w.current_user.me()`), `partner_a_global_metastore_id` = `w.metastores.summary().global_metastore_id`,
`partner_a_workspace_id` = `w.get_workspace_id()`, `regulated=false`, `expected_compliance_standards=[]`.
Room: `crsdk_build_<job run id>`; partner side: `crsdk_build_<job run id>_partner_a`.

## Required privileges (run-as user on dev)
* `CREATE CLEAN ROOM` on the metastore (the dev workspace grants metastore privileges to users only).
* `USE CATALOG` on `<catalog>`; `USE SCHEMA` on `cleanrooms` and `study`; `SELECT` on the study tables.
* `READ VOLUME` / `WRITE VOLUME` on the `<catalog>.cleanrooms` volumes (P1 setup).
* `CREATE SCHEMA` on `<catalog>` for `copy-out` to `study_results` (skipped on the catalog quota, D4).

## Run-as (D7) and principals (D3)
* dev: jobs run as the deploying user (no `run_as` block).
* tst/prd: `run_as.service_principal_name = ${var.run_as}`, no default; the customer's metastore admin
  grants the service principal `CREATE CLEAN ROOM`. This cycle is dev only.
* No groups: grants go to the users / service principals listed in the manifest.

## Known dev limits
* `create_output_catalog` can fail on the dev metastore's catalog quota (it succeeded on 2026-12-13): on that error
  apply records `skipped_quota`, re-plan ignores the pending `output_catalog` action, copy-out is
  `skipped (catalog quota)`.
* The cycle copies out to `<catalog>.study_results`, so each run replaces `study_results.overlap_counts`
  (including the copy shown in the OQ demo). Re-copy from the demo room before showing it.
* V03/V07 are `not_applicable` and V04/V05 may be `skipped (catalog quota)` in `verify` on dev.
