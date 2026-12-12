# Session 27: Converge Build 2 on dev (and tst when wave 2-3 ran)

**Build 2, wave 2-4 · mode: converge · depends on: 21, 22, 23, 24, 25**

## Work
1. Deploy `bundles/room_infra` to dev and run `cleanroomsdk_integration_dev` until one run passes steps 0–8 with `events.parquet` and `audit.parquet` present (step 6 may be skipped on the catalog quota).
2. Run `cleanroomsdk_deploy` on dev with `examples/demo_oq` and `room_name=crsdk_build_deploy_<this job run id>` (never a `crsdk_demo_*` name; those rooms are kept for the customer demonstration and must not be touched), and confirm all 8 tasks pass. Then delete that room and its partner-side room with the SDK.
3. Do not modify, re-plan, apply to or delete `crsdk_demo_20261213`, `crsdk_demo_20261212_spare` or their partner-side rooms.
4. Wave 2-3 is deferred to Build 3, so no tst step in this build.

## Done when
* Run IDs recorded; `scripts/run_tests.sh` exits 0; `bundle validate --strict` passes for all three bundles; no `crsdk_build_*` room remains; both `crsdk_demo_*` rooms still ACTIVE and unchanged.
