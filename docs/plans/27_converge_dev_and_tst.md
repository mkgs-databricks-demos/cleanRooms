# Session 27: Converge Build 2 on dev (and tst when wave 2-3 ran)

**Build 2, wave 2-4 · mode: converge · depends on: 21, 22, 23, 24, 25**

## Work
1. Deploy `bundles/room_infra` to dev.
2. Run `cleanroomsdk_deploy` (job 629657313816355) on dev with `manifest=/Workspace/Users/matthew.giglia@databricks.com/cleanRooms/examples/demo_oq/cleanroom.yml`, `target=dev`, `catalog=hls_fde_dev`, `allow_destructive=false`, and `vars` = the `vars` of deploy run 44935782482713 with `room_name` replaced by `crsdk_build_deploy_<this build job run id>` (never a `crsdk_demo_*` name; those rooms are kept for the customer demonstration and must not be touched). Confirm all 8 tasks pass and record the run id.
3. Then run `cleanroomsdk_integration_dev` with `sweep_hours=0` until one run passes steps 0–8 with `events.parquet` and `audit.parquet` present (step 6 may be skipped on the catalog quota). Its step 0 sweep deletes the leftover `crsdk_build_deploy_*` room and its `_partner_a` room (it deletes only `crsdk_build_` / `crsdk_spike_` / `crsdk_probe_` rooms owned by the run-as user). Do not delete rooms any other way. Confirm no `crsdk_build_*` room remains.
4. Do not modify, re-plan, apply to, run notebooks in or delete `crsdk_demo_20261213`, `crsdk_demo_20261212_spare`, `crsdk_demo_20261213_twoparty` or their partner-side rooms.
5. Wave 2-3 is deferred to Build 3, so no tst step in this build.

## Done when
* Deploy-job and integration run IDs recorded; `scripts/run_tests.sh` exits 0; `bundle validate --strict` passes for all three bundles; no `crsdk_build_*` room remains; all three `crsdk_demo_*` rooms still ACTIVE and unchanged.
