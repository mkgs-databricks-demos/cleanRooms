# Session 38: Converge Build 3 on dev (skills installed with the SDK)

**Build 3, wave 3-5 · mode: converge · depends on: 31–37 (and 26 when wave 3-4 ran) · runtime target: `integration_dev` · owned paths: `bundles/**`, `src/cleanroomsdk/**`, `skills/templates/**`, `tests/integration/**`**

## Owner authorizations to add to `waves.json` before the run (lesson from Build 2 run 598033224056625)
* `jobs.run_now` on `cleanroomsdk_skills_publish`, with `skills_schema` = a scratch schema `crsdk_build_skills_<run id>` (never the shared library schema).
* `jobs.run_now` on `cleanroomsdk_deploy` with `examples/demo_oq` and room `crsdk_build_deploy_<run id>` (as in Build 2).
* `jobs.run_now` on `cleanroomsdk_ops` with read-only commands (`status`, `evidence`) on that test room.

## Work
1. Deploy `bundles/room_infra` to dev with the skills variables pointing at the scratch schema; confirm the publish job ran after deploy and published all five skills.
2. Republish with no changes: every skill reports unchanged. Change one template line, republish: only that skill updates.
3. Read back each skill and compare with a fresh render (`skills verify`).
4. Run the deploy job with `examples/demo_oq` (all 8 tasks pass), publish its evidence tables, and run the ops job's `status` for the test room.
5. Run `cleanroomsdk_integration_dev` with `sweep_hours=0` (steps 0–8, `events.parquet`, `audit.parquet`); it also removes `crsdk_build_skills_*` scratch skills and schemas older than the sweep window.
6. Do not modify, re-plan, apply to, run notebooks in or delete any `crsdk_demo_*` room.

## Done when
* Run ids recorded; `run_tests.sh` exits 0; `bundle validate --strict` passes for all bundles; no `crsdk_build_*` rooms or scratch skill schemas remain; the demo rooms are unchanged.

## Owner acceptance after the build (interactive, Genie One)
Install the skills into the chosen library schema, grant `READ VOLUME` to a test principal, then ask in Genie One as that principal:
1. "What's the status of the demo room?" (registry lookup, status board).
2. "Who approved the last plan for the demo room, and which notebooks ran after it?" (auditor, SQL).
3. "Plan an update to the demo room's description" (operator; stops at the approval and names the approver).
4. "Run the overlap notebook in the demo room and copy the results out" (runner; channel A or B only).
5. As a principal without `READ VOLUME`: the skills are not offered.
Record results in `docs/sessions/<date>_build3-acceptance.md`.
