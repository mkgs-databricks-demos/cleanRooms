# Session 09 (wave 1-4): Bundle 1 room infrastructure, jobs and the dev integration cycle

Run 118816615249171 (job 728432313155127, task w1-4_session) · mode edit · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Scope
Author Bundle 1 (schema, volumes, wheel artifact, `cleanroomsdk_deploy` with D1 job parameters, `cleanroomsdk_integration_dev`; D7 run_as variable) and `tests/integration/run_dev_cycle.py` (D6 sweep + 8-step D5 cycle, `--dry-run`). Not deployed, no live API calls.

## Changes
* `bundles/room_infra/databricks.yml`: bundle `cleanroomsdk_room_infra`; `sync.paths` adds `../../tests/integration` and `../../examples`; artifact `cleanroomsdk_wheel` built from `../..` with `pip wheel --no-deps -w dist`; variables `catalog` (dev `hls_fde_dev`, none elsewhere), `room_manifest` (default: synced two_party_approval manifest), `run_as` (dev: informational, no run_as block; tst/prd `service_principal_name: ${var.run_as}`, no default), `environment_version` ("4"). Targets dev (development), tst, prd (production, Shared root path).
* `resources/storage.yml`: schema `cleanrooms`, volumes runs/plans/approvals/evidence/kits/artifacts via `${resources.schemas.cleanrooms.*}`. No grants (D3).
* `resources/cleanroomsdk_deploy.job.yml`: tasks preflight -> plan -> approval_gate -> create_room -> share_assets -> governance -> kits -> evidence; job parameters `manifest`, `target`, `catalog`, `vars`, `approved_plan_sha256` (""), `allow_destructive` ("false"). Serverless env with `../../../dist/*.whl`.
* `src/deploy_task.py`: per-phase driver. Calls the cleanroomsdk CLI in-process. `plan` writes `runs/job-<job run id>/plan_ref.json` under the room folder for later tasks. `approval_gate` (D1): dev policy skips; with `approved_plan_sha256` it checks the hash, reads the triggering principal (`jobs.get_run().creator_user_name`), checks approvers and separation of duties, and writes approval.json via `record_job_parameter_approval`; otherwise exit 30. `share_assets` waits on every asset with `assets.wait_active`. `governance` applies D3 volume grants on `approvals` (approvers READ+WRITE, run-as READ) at runtime.
* `resources/cleanroomsdk_integration_dev.job.yml`: `[dev <user>] cleanroomsdk integration dev` (dev-mode prefix), one `dev_cycle` task running `run_dev_cycle.py --catalog --run-tag {{job.run_id}} --sweep-hours`.
* `tests/integration/run_dev_cycle.py`: steps 0 sweep, 1 create, 2 replan, 3 partner, 4 verify, 5 run, 6 copy_out, 7 evidence, 8 cleanup (`finally`). Writes `/Volumes/<catalog>/cleanrooms/runs/integration/<room>/cycle_result.json` and exits 1 when any step fails. Dependent steps are recorded `skipped (blocked: ...)` after an upstream failure. Dev variables come from `current_user`, `metastores.summary()` and `get_workspace_id()`.
* `tests/integration/test_dry_run.py` (no integration marker) and `tests/integration/README.md`.

## Decisions and assumptions
* The dev-mode prefix makes the bundle's schema `dev_<user>_cleanrooms` on dev. The SDK itself reads `hls_fde_dev.cleanrooms` (`VOLUME_SCHEMA`), which P1 already created, so the deploy does not collide with it.
* Assumed CLI shapes (session 08, same wave): `plan --json` prints `plan_id` / `plan_sha256` (and optionally `plan_path`), and `apply --plan-id` prints `output_catalog_status` / `approval`. `run-notebook --json` prints `result_state`, `output_catalog` and `output_schema_name`. `status --json` lists collaborators with `alias`, `joined` and an asset count. Parsing is key-tolerant at any depth.
* Step 3 uses session 12's real `kit.partner` signatures as found on disk.
* The sweep relies on the SDK `CleanRoom.owner` and `created_at` (ms) fields; spike report does not confirm these.

## Checks
* `bundle validate --strict --target dev` (bundles/room_infra): Validation OK.
* `scripts/run_tests.sh`: 373 passed, exit 0 (includes tests/integration/test_dry_run.py).
* `run_dev_cycle.py --dry-run`: exit 0, steps sweep..cleanup (0-8) in order.
* Not run: deploy/live cycle (wave 1-5 converge).

## Requests / notes for session 10 (converge)
* If session 08's `--json` output keys differ from the assumptions above, adjust `run_dev_cycle.py` / `deploy_task.py` (both in Bundle 1 paths).
* `collaborator review` is called with `--room <room>_partner_a`; the kit CLI also has `--same-metastore`/`--alias` if resolution differs.

## Files
`bundles/room_infra/databricks.yml`, `bundles/room_infra/resources/storage.yml`, `bundles/room_infra/resources/cleanroomsdk_deploy.job.yml`, `bundles/room_infra/resources/cleanroomsdk_integration_dev.job.yml`, `bundles/room_infra/src/deploy_task.py`, `tests/integration/run_dev_cycle.py`, `tests/integration/test_dry_run.py`, `tests/integration/README.md`.
