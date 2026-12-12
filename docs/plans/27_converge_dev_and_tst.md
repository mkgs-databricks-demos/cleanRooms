# Session 27: Converge Build 2 on dev (and tst when wave 2-3 ran)

**Build 2, wave 2-4 · mode: converge · depends on: 21, 22, 23, 24, 25**

## Work
1. Deploy `bundles/room_infra` to dev and run `cleanroomsdk_integration_dev` until one run passes steps 0–8 with `events.parquet` and `audit.parquet` present (step 6 may be skipped on the catalog quota).
2. Run `cleanroomsdk_deploy` on dev with `examples/demo_oq` and confirm all 8 tasks pass.
3. When wave 2-3 ran, repeat on tst.

## Done when
* Run IDs recorded; `scripts/run_tests.sh` exits 0; `bundle validate --strict` passes for all three bundles; no `crsdk_build_*` room remains.
