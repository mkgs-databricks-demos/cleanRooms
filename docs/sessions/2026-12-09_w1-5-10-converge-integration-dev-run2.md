# Session 10 (wave 1-5): Converge Bundle 1 on dev, run 2

Build run 286946924782015 (job 728432313155127, task w1-5_session) · mode converge · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Outcome
Status **fail** after 4 of 5 attempts. I stopped before attempt 5 for two reasons. Steps 4 (V04/V05) and 5 (notebook run) still have no root cause from the evidence I collected. And the wave gate cannot pass in this run anyway: `scripts/run_tests.sh` fails on a unit test outside my owned paths (see Requests). Progress over the previous run (118816615249171): steps 0, 1, 2 and 3 now pass, and 8 passes as before. Step 7's `evidence` command now succeeds; its follow-up `status` call failed on unresolved variables, which I fixed after attempt 4 but have not run live.

Runtime target `integration_dev` = job `542340254433780`. Each `bundle deploy --target dev` (bundles/room_infra) succeeded with 9 resources unchanged.

## Fixes made before attempt 1 (from the run-1 open list and D8)
* D8: `room/diff.py` `diff_rules` no longer proposes deleting live rules that are not in the manifest. It returns an `unmanaged_auto_approval_rule: ...` warning, which `compute_plan` adds to `plan.warnings`. Verified live: the step 2 re-plan had 0 actions and showed that warning for `partner_a->creator`.
* `diff_grants` now leaves the room owner out of the desired grants as well as the live ones. The Grants API never lists the owner, and on dev every role is the owner.
* `room/snapshot.py` re-reads each asset with `clean_room_assets.get`. I checked live on existing rooms that `list` returns no notebook details (runners, etag), while `get` does.
* `room/apply.py`: create copies `enable_shared_output` into `remote_detailed_info` (the live room reports the flag there, checked with `clean_rooms.get`), and room update sends it there too.
* `manifest/loader.py`: whole-string integer `--var` values resolve to int, so the `collaborator generate` and `evidence` CLIs no longer fail A01 on `workspace_id`.
* `tests/integration/run_dev_cycle.py`: the re-plan reads `plan.json` from `plan_dir`; `verify` gets `--manifest` plus the vars.

## Attempts
| n | job run | result | errors | fix |
| --- | --- | --- | --- | --- |
| 1 | 664201864502298 | unhealthy | step 3: BadRequest "The review state, APPROVED matches the current review for your collaborator"; step 7: AttributeError `'str' object has no attribute 'value'` (no traceback) | `kit/partner.py` collaborator_review treats that BadRequest as already converged; `evidence/exporters.py` read_assets passes the asset-type enum (a guess, which turned out not to be the step 7 cause) |
| 2 | 899444034866519 | unhealthy | step 4: verify exit 10, V04/V05 fail (probe runs SUCCESS but `output_schema_name` null; the output catalog was `created`); step 5: "Caller collaborator is not permitted to run this notebook" (submitted creator-side; only partner_a may run it); step 7: same AttributeError | run_dev_cycle prints tracebacks; run-notebook goes through the partner-side room |
| 3 | 806723165099323 | unhealthy | step 4 as before; step 5 from the partner room: task INTERNAL_ERROR "Workload failed due to a user error"; step 7 traceback: `exporters.export_revisions` passed the string `"NOTEBOOK_FILE"` to `clean_room_asset_revisions.list` | export_revisions passes the enum; `runs/notebook.py` adds the failed task's error and trace to the RemoteError |
| 4 | 1464350058035 | unhealthy | step 4: V04/V05 as before; step 5: same user error, and the new task-error suffix printed nothing; step 7: evidence wrote its pack (7 present, 9 skipped), then `status` exited 10 with A01 unresolved variables | run_dev_cycle passes the vars and target to `status` (not deployed or run) |

Step 6 (copy-out) was skipped every time because an earlier step failed. Step 1's output catalog was `skipped_quota` in attempt 1 and `created` in attempts 2-4.

## Open issues for the next run
1. **V04/V05 (verify):** the probe notebook runs end SUCCESS, but `runs/notebook._fill_from_run` gets no `output_schema_info` from `jobs.get_run_output(task_run_id).clean_rooms_notebook_output`. Cause not found. I could not inspect those runs afterwards because cleanup had deleted the room (`get_run_output` returned "Clean room not found"). Next step: dump the task's run-output payload before cleanup.
2. **Step 5 overlap run on the partner-side room:** fails with a notebook "user error". Its task error text was not captured. `_task_error` printed nothing, so either the run id was not set or the output had no error text. Next step: log the run id and the raw `get_run_output` result.
3. **Step 7 status:** needs the vars fix redeployed and confirmed live.

## Checks
* `bundle deploy --target dev` (room_infra): ok, 4 times.
* `bundle validate --strict -t dev`: room_infra, collaborator_kit, room_ops all "Validation OK!".
* `scripts/run_tests.sh`: pytest exit 1. The only FAILED line in the summary is `tests/unit/test_diff.py::test_rule_delete_is_destructive`, which asserts the rule delete that D8 removes. I did not capture the pass count.
* No room named `crsdk_build_*` is left (`clean_rooms.list`, after attempt 4).
* D8 unit test not written: `tests/unit/**` is outside this session's owned paths.

## Files modified
`src/cleanroomsdk/room/diff.py`, `src/cleanroomsdk/room/apply.py`, `src/cleanroomsdk/room/snapshot.py`, `src/cleanroomsdk/manifest/loader.py`, `src/cleanroomsdk/evidence/exporters.py`, `src/cleanroomsdk/kit/partner.py`, `src/cleanroomsdk/runs/notebook.py`, `tests/integration/run_dev_cycle.py`.

## Requests
* Owner: update `tests/unit/test_diff.py::test_rule_delete_is_destructive` for D8 (expect no action plus an `unmanaged_auto_approval_rule` warning), and add the D8 unit test plan 10 asks for. `tests/unit/**` is not in session 10's owned paths. High priority: `run_tests.sh` fails until this is done.
