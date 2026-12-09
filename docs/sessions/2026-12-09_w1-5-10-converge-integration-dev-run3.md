# Session 10 (wave 1-5): converge integration_dev, build run 763660820126706

Mode: converge. Branch `mg-clean-rooms-sdk-build` (checked before the work and after the last attempt; the working tree started clean at 14473a2). Result: **pass** after 3 of 5 attempts.

## Problems and root causes
1. **Step 5 overlap run failed with "Workload failed due to a user error".** `:min_cell_size` was unbound. `run_notebook()` never applied the manifest job's `parameters`, and the cycle passed no `--param`.
2. **V04/V05: no output schema.** The probe (`v01_probe`) writes no table, so no output schema was recorded. The code also read only the Jobs run output's `output_schema_info`.
3. **No error text from clean room runs.** Only the submitted task's output was read.
4. **Step 6 copy-out (attempt 1): `[SCHEMA_NOT_FOUND] hls_fde_dev.study_results`.** Nothing provisioned the governed target schema. `tests/integration/README.md` lists `CREATE SCHEMA` on `hls_fde_dev` for copy-out as a run-as privilege.
5. **Attempt 2: all 9 steps passed, but the job task FAILED** with `SystemExit: 0`. Serverless `spark_python_task` fails on any SystemExit, even code 0.

## Changes
* `src/cleanroomsdk/runs/notebook.py`: `merge_params()` (manifest job parameters under caller values); `find_task_run()` (matches the `clean_room_task_runs.list` entry by collaborator run id, otherwise takes the latest); fallback to the task-run entry for the output schema (catalog from the room's `output_catalog`); `_task_error()` also reads the clean room's own run error via `collaborator_job_run_info`.
* `src/cleanroomsdk/verify/probes/v04_output_probe.ipynb` (new) + `probes/__init__.py` PROBES: a probe that writes one row to `cr_output_catalog`.`cr_output_schema`. `verify/tests.py`: V04/V05 use it (`_approved_probe(..., probe=)`).
* `src/cleanroomsdk/runs/copy_out.py`: on `SCHEMA_NOT_FOUND` for the target, runs `CREATE SCHEMA IF NOT EXISTS <to>` and retries the same method once. The unit-test statement order is unchanged.
* `tests/integration/run_dev_cycle.py`: step 5 passes the common args (`--manifest`, vars) and `--param min_cell_size=11`; `StepFailed` carries detail; `run_diagnostics()` records task-run entries and run errors in `cycle_result.json` before cleanup; `__main__` exits only on a non-zero code.

## Attempts
| n | run | result | notes |
| --- | --- | --- | --- |
| 1 | 52598361315522 | unhealthy | steps 0-5, 7, 8 pass; step 6 SCHEMA_NOT_FOUND |
| 2 | 1056458548317117 | unhealthy | steps 0-8 pass (cycle ok=true); task FAILED on SystemExit 0 |
| 3 | 1036000276527012 | stable | job SUCCESS; steps 0-8 pass; copy-out deep-cloned overlap_counts to hls_fde_dev.study_results |

## Checks
* integration_dev run 1036000276527012: TERMINATED/SUCCESS; `/Volumes/hls_fde_dev/cleanrooms/runs/integration/crsdk_build_1036000276527012/cycle_result.json` ok=true, steps 0-8 pass (step 6 ran for real, not quota-skipped).
* No `crsdk_build_`/`crsdk_spike_`/`crsdk_probe_` room exists after the run (clean_rooms.list).
* `bundle validate --strict -t dev`: room_infra, collaborator_kit, room_ops: Validation OK.
* `scripts/run_tests.sh`: 388 passed, exit 0.

## Assets
* Job 542340254433780 (`cleanroomsdk_integration_dev`): 3 deploys (9 resources unchanged), 3 runs.
* Schema `hls_fde_dev.study_results` was created by copy-out in run 1056458548317117 and holds `overlap_counts`. The SDK's copy-out code created it inside the approved job run; this session ran no DDL directly.

## Requests / follow-ups
* Owner: add unit tests in `tests/unit/test_runs.py` (outside owned paths) for `merge_params`, the task-run output-schema fallback, and the copy-out create-schema retry. They were checked only with ad-hoc fakes in this session.
* Owner: decide whether `hls_fde_dev.study_results` should be provisioned by setup (P1) rather than created by copy-out on first use.
