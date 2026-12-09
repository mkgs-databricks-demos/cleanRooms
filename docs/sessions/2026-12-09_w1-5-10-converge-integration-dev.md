# Session 10 (wave 1-5): Converge Bundle 1 on dev

Run 118816615249171 (job 728432313155127, task w1-5_session) · mode converge · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Outcome
Status **fail** after 4 of 5 attempts. Each attempt got further. Attempt 4 passed steps 0 (sweep), 1 (create) and 8 (cleanup). It failed at steps 2, 3, 4 and 7. Attempt 5 was not run, because the remaining failures include a destructive-action design question (see below) and several separate convergence bugs that could not all be fixed and tested in one last attempt.

Runtime target `integration_dev` = job `542340254433780` (`[dev matthew_giglia] cleanroomsdk integration dev`), created by this session's first `bundle deploy --target dev` (9 resources created: 2 jobs, schema `cleanrooms` (dev-prefixed), 6 volumes).

## Attempts
| n | job run | result | errors | fix |
| --- | --- | --- | --- | --- |
| 1 | 900792868625271 | crashed | `NameError: __file__` in run_dev_cycle.py (serverless spark_python_task execs the file without `__file__`) | resolve the path from the code object's filename |
| 2 | 521842885656880 | unhealthy | step 1: volume `hls_fde_dev.cleanrooms.<room>` does not exist (no code creates the per-room volume); step 8: `clean_rooms.delete` on a room that never existed returns PermissionDenied | `VolumeFileStore.write_text` creates the managed room volume on first write; cleanup deletes only rooms that exist |
| 3 | 369439243583713 | unhealthy | apply exit 50: `Exporting a FILE asset ... overlap.ipynb in HTML format is not supported` (the .ipynb in the Git folder is a FILE object) | `apply._default_exporter` imports a FILE .ipynb into a temporary notebook, exports HTML, deletes the temp (checked live: HTML returned, temp removed) |
| 4 | 90128264086278 | unhealthy | see below | not fixed |

## Open failures (attempt 4) for the next repair
1. **Step 2 replan is not a no-op.** Re-plan after a successful apply has 5 actions: room `update enable_shared_output false->true`; NOTEBOOK_FILE `overlap` `update runners [] -> [partner_a]`; output_catalog create (expected, quota); grant `matthew.giglia@databricks.com` BROWSE/EXECUTE_CLEAN_ROOM_TASK/MODIFY_CLEAN_ROOM (apply reported it `applied`); **destructive** delete of auto-approval rule `partner_a->creator` ("not in the manifest"). So create does not set `enable_shared_output`, asset add does not set runners, and the grant is either not applied or not read back by the snapshot. The rule looks like one the platform creates itself (self-invite on one metastore). Deleting it is destructive and needs a decision from the owner/design: either ignore platform-created rules in the diff or allow the delete on dev.
   Also `pending_actions()` in run_dev_cycle.py crashes (`TypeError: 'int' object is not iterable`): `plan --json` prints `actions` as a count. It must read `plan.json` from `plan_dir`.
2. **Step 3 partner:** `collaborator generate` exits 10: `A01 ... collaborators/0/workspace_id: '7474657291520070' is not valid under any of the given schemas` (a `--var` string where the schema wants an integer).
3. **Step 4 verify:** the CLI requires `--manifest`, but run_dev_cycle.py does not pass it (exit 2).
4. **Step 7 evidence:** exits 10 with the same A01 workspace_id error.

## Checks
* `bundle deploy --target dev` (bundles/room_infra): ok on all 4 attempts.
* `scripts/run_tests.sh`: 388 passed, exit 0 (after all fixes).
* run_dev_cycle `--dry-run` run through `exec(compile(...))` without `__file__`: exit 0.
* No `crsdk_build_*` room is left (checked with `clean_rooms.list`).
* Not run: `bundle validate --strict` for collaborator_kit and room_ops (session stopped as fail first).

## Files modified
`tests/integration/run_dev_cycle.py`, `src/cleanroomsdk/approval/file_provider.py`, `src/cleanroomsdk/room/apply.py`.

## Notes
* The bundle deploy is source-linked, so script fixes apply on redeploy. The wheel is rebuilt on every deploy with the same version `0.1.0.dev0`, and the attempt 4 run did pick up the apply.py fix.
* The task retried itself on failure (2 task runs per job run in attempts 1-3), so a failed cycle runs twice.
