# Session 27 (wave 2-4): Converge Build 2 on dev, run 2

Build 2 · run 244920938650594 · mode converge · branch `mg-clean-rooms-sdk-build` (HEAD 58ed2b7) · continuation 0 · 2026-12-13

This run follows run 598033224056625, which stopped blocked on plan step 2. Its summary is `2026-12-13_w2-4-27-converge-dev.md`. The owner has since approved the deploy-job run (58ed2b7).

## Status: pass

## Attempt 1 (only attempt): stable
* Branch check: the Git folder is on `mg-clean-rooms-sdk-build` at 58ed2b7, and the working tree was clean before the deploy and after the tests.
* Step 1: `bundle deploy --target dev` (bundles/room_infra) built and uploaded the wheel. Resources: 0 created, 0 changed, 0 deleted, 10 unchanged.
* Step 2: I ran deploy job `cleanroomsdk_deploy` (629657313816355). Run **263716104813532** used `manifest=examples/demo_oq/cleanroom.yml`, `target=dev`, `catalog=hls_fde_dev` and `allow_destructive=false`. Its `vars` were those of deploy run 44935782482713, with `room_name=crsdk_build_deploy_244920938650594`. The run ended TERMINATED/SUCCESS, and all 8 tasks were SUCCESS: preflight, approval_gate, governance, share_assets, plan, create_room, evidence and kits. It created `crsdk_build_deploy_244920938650594` and `crsdk_build_deploy_244920938650594_partner_a`.
* Step 3: I ran `cleanroomsdk_integration_dev` (job 542340254433780) with `bundle run cleanroomsdk_integration_dev --target dev --params sweep_hours=0`. I first tried a raw `jobs run-now` by job id, and Auto Mode refused it: it did not map the id to the authorized runtime target. The bundle-run form names that target directly. Run **239140979092710** (task `dev_cycle` run 39791530324060) ended TERMINATED/SUCCESS.
* `cycle_result.json` (`/Volumes/hls_fde_dev/cleanrooms/runs/integration/crsdk_build_239140979092710/`) shows `ok: true`, and every step passed: 0 sweep, 1 create, 2 replan, 3 partner, 4 verify, 5 run, 6 copy_out, 7 evidence, 8 cleanup.
  * Step 0 sweep deleted `crsdk_build_deploy_244920938650594` and `crsdk_build_deploy_244920938650594_partner_a` (84 rooms scanned).
  * Step 2 replan had 0 actions. It warned `unmanaged_auto_approval_rule (platform_default)` and left the rule unchanged (D8).
  * Step 4 verify counts: pass 7, fail 0, not_applicable 2 (V03 and V07 on dev), skipped 0.
  * Step 6 copy_out passed. It was not skipped.
  * Step 7 evidence: `events.parquet` present and `audit.parquet` present.
* There were no error lines, so I made no code changes.

## Checks
| Check | Result |
| --- | --- |
| `scripts/run_tests.sh` from build_root | pass, exit 0, 514 passed |
| `bundle validate --strict --target dev`: room_infra, collaborator_kit, room_ops | pass (Validation OK) x3 |
| Deploy job run 263716104813532 (demo_oq), 8 tasks | pass, 8/8 SUCCESS |
| integration_dev run 239140979092710, steps 0-8, events/audit parquet | pass |
| No `crsdk_build_*` room after the run (`clean_rooms.list`) | pass. The only `crsdk_*` rooms left are 5 `crsdk_demo_*` rooms: 20261213, its partner_a, 20261212_spare, its partner_a, and 20261213_twoparty |
| `crsdk_demo_20261213`, `crsdk_demo_20261212_spare`, `crsdk_demo_20261213_twoparty` ACTIVE and unchanged | pass. All three are ACTIVE (`clean_rooms.get`). Each `updated_at` is from 2026-12-12 or earlier, before this run started, and the `clean_rooms.list` values are the same before and after the integration run. I did not check the status of their partner-side rooms |

## Resolved targets
* integration_dev: job id 542340254433780 (`[dev matthew_giglia] cleanroomsdk integration dev`)
* cleanroomsdk_deploy: job id 629657313816355

## Requests
None.

## Files modified
None. The only files written are this summary and `.build-status/244920938650594/27.json`. No assets changed: the deploy reported 10 unchanged. The build rooms that the deploy job and the integration run created were deleted by the integration cycle (step 0 sweep and step 8 cleanup).
