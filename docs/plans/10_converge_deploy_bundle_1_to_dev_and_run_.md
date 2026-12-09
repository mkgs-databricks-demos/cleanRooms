# Session 10: Converge: deploy Bundle 1 to dev and run the integration cycle

Wave 1-5 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Deploy bundles/room_infra to dev, run cleanroomsdk_integration_dev, read its output (`cycle_result.json`), fix code within owned paths and redeploy until one run passes the D5 bar: steps 0–8 of plan 09 all `pass`, except step 6 copy-out which may be `skipped (catalog quota)`.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This is the converge session: it may deploy `bundles/room_infra` (dev) and run its own runtime target `integration_dev`. It must not create clean rooms directly; only the integration job does, and only `crsdk_build_*` rooms on dev.

Design references for this session: L100 §10 Build 1 exit criteria; docs/plans/INDEX.md D4, D5, D6; plan 09 task 4 (the cycle steps).

## Known issues
- **D8 (owner, 2026-12-09):** run 118816615249171 attempt 4's re-plan proposed deleting an auto-approval rule `partner_a -> creator` that is on the live room but not in the manifest. Decision: the diff ignores undeclared auto-approval rules (warning `unmanaged_auto_approval_rule` in plan and evidence, never a delete, not counted against the no-op). Implement it in `src/cleanroomsdk/room/diff.py` with a unit test.
- Fixed and committed in `81b1b48` (run 286946924782015's pre-attempt fixes, D8 test updated, 388 tests pass) — earlier attempt-4 failures from `.build-status/118816615249171/10.json`: create should set `enable_shared_output` as the manifest wants; notebook asset runners `[] -> [partner_a]` and the three clean room grants are re-proposed (fix apply or snapshot read-back so they converge); `pending_actions` reads the action count from `plan --json` instead of `plan.json`; `workspace_id` from a string `${var}` fails schema A01 in `collaborator generate` and `evidence` (coerce or relax the type); `run_dev_cycle.py` must pass `--manifest` to `verify`.
- **Open after run 286946924782015 (integration run 1464350058035: steps 0-3 and 8 pass; 4, 5, 7 fail; diagnosed by the owner's Genie Code session 2026-12-09, not live-verified because cleanup deleted the room):**
  - **Step 5 `run-notebook` "Workload failed due to a user error" — likely unbound `:min_cell_size`.** The cycle passes no `--param`, and `runs/notebook.py` `run_notebook()` uses the manifest job only to pin the etag, never its `parameters` (`jobs[0].parameters.min_cell_size: "11"`). The overlap SQL with real table names returns 4 rows when `min_cell_size` is bound and raises `UNBOUND_SQL_PARAMETER` when it is not. Fix: `run_notebook()` merges the manifest job's `parameters` under caller `--param` values (unit test), and `run_dev_cycle.py` step 5 passes `--param min_cell_size=11` explicitly. Second suspect if it still fails: the runner `partner_a` writes to its own output catalog; check the partner-side room's output catalog was created (the kit may record `skipped_quota`).
  - **Step 4 `verify` V04/V05 — probe runs `SUCCESS` but `output_schema_name` null** (output catalog `crsdk_build_1464350058035_output` was created, so not the quota). Two causes to fix together: (a) V04/V05 reuse `v01_probe`, which writes no table; add a probe (e.g. `v04_output_probe.ipynb`) that writes a one-row table to `cr_output_catalog`.`cr_output_schema`; (b) `_fill_from_run` reads only the Jobs run output's `output_schema_info`; fall back to `w.clean_room_task_runs.list(room)` (L300 §5 evidence fields: `output_info.output_schema_name` / `output_schema_expiration_time` on the entry for that notebook and run).
  - **No error text captured.** `_task_error()` reads only the submitted task's run output ("see run output"). The notebook executes in the clean room; read the `clean_room_task_runs.list` entry's `collaborator_job_run_info` (its job run id) and `get_run_output` of that run for the real error and trace. `run_dev_cycle.py` must record these, plus `output_info`, in `cycle_result.json` **before** step 8 deletes the room (outputs return "Clean room not found" afterwards).
  - **Step 7 `status`:** exit 10 A01 unresolved variables; pass the same `--var` list as `evidence` (the session's fix is in `81b1b48`; confirm on the next run).
  - V06 and V08 run failures are the expected outcomes of those tests, not bugs.
  - D4 note: in this run `create_output_catalog` succeeded (the quota was not hit), so copy-out (step 6) is expected to run for real once step 5 passes.
- Attempts 1-3 fixes (`run_dev_cycle.py` `__file__` fallback and room-only cleanup, room volume created on first write in `approval/file_provider.py`, raw `.ipynb` FILE export via a temporary notebook in `room/apply.py`) are committed on the branch.
- **D4 probe (2026-12-09):** `create_output_catalog` fails on FEVM's 5,000-catalog quota; expect apply `skipped_quota` and copy-out `skipped (catalog quota)`. Do not try to free catalogs or change quotas.
- Partner reviews must come from the partner-side securable `<room>_partner_a` (spike f).
- `system.access.clean_room_events` may be unreadable: the evidence pack records it as skipped, which is acceptable.
- If the cycle fails because of a privilege the run-as user lacks (not a code bug), stop as `blocked` and name the privilege; grants are owner-only.
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. Deploy, run the integration job, read `cycle_result.json` and the task logs.
2. Fix only within owned paths; record anything else as a request.
3. Confirm the room `crsdk_build_*` (and its partner-side securable) was deleted even on failure, and that the sweep left no `crsdk_*` room older than 6 hours.
4. Also run, offline: `bundle validate --strict -t dev` in `bundles/collaborator_kit` and `bundles/room_ops`; `scripts/run_tests.sh` (includes `test_operator_skill.py`).

## Acceptance Criteria
- [ ] The integration job's latest run in this build succeeded, and its `cycle_result.json` shows steps 0–8 `pass` (step 6 may be `skipped (catalog quota)`).
- [ ] No `crsdk_build_*` room left behind.
- [ ] Offline checks in task 4 pass.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `bundles/**`
- `src/cleanroomsdk/**`
- `tests/integration/**`
- `examples/**`

## Dependencies
- Session 08
- Session 09
- Sessions 12, 15, 16 (wave 1-4)
