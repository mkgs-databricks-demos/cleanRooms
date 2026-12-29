# Session 09: Bundle 1: room infrastructure, jobs and the dev integration cycle

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Author Bundle 1 (schemas, volumes, wheel artifact, the deployment job and an integration-test job) and the integration cycle the job runs: the full D5 bar (8 steps) plus the D6 leftover-room sweep. Do not deploy.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L100 §5.2, §6; L300 §5, §6 (S6); docs/plans/INDEX.md decisions D1, D3, D4, D5, D6, D7. CLI contract command list: plan 08.

## Known issues
- **D7:** `run_as` is a bundle variable. dev: no `run_as` block (the deploying user; the dev workspace grants CREATE CLEAN ROOM to users only). tst/prd: `run_as: service_principal_name: ${var.run_as}` with **no default** for those targets.
- **D1:** `cleanroomsdk_deploy` has job parameters `approved_plan_sha256` (default empty) and `allow_destructive` (default `false`). The `approval_gate` task reads the current run's triggering principal from the Jobs API (`w.jobs.get_run(run_id).creator_user_name`, run id from `{{job.run_id}}`) and passes it to session 04's gate.
- **D3:** no groups. Volume grants go to the manifest's principals: approvers get WRITE VOLUME on `approvals/`; the run-as identity gets READ only on `approvals/`. Grants are applied by the job at runtime (`governance.apply_grants`), not by the bundle (sessions cannot run grant-changing jobs outside their runtime target).
- **D4:** on the dev workspace `create_output_catalog` fails on the 5,000-catalog quota (apply records `skipped_quota`). The cycle's no-op re-plan must ignore the pending `output_catalog` action only when apply recorded `skipped_quota`, and step 6 records copy-out as `skipped (catalog quota)`.
- Same-metastore self-invite: the partner side of room `R` is securable `R_<alias>` in the same metastore (spike f). Partner reviews must come from that side (the author's own review stays PENDING).
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `bundles/room_infra/databricks.yml`: bundle name `cleanroomsdk_room_infra`; targets dev (development mode), tst, prd; variables `catalog` (required, no default; pass `--var catalog=<catalog>`), `room_manifest`, `run_as` (D7: unused on dev; required on tst/prd, no default). dev runs jobs as the deploying user (no `run_as` block); tst/prd set `run_as: service_principal_name: ${var.run_as}`; artifact builds the wheel from the repo root (`../..`). Use `${resources.schemas.cleanrooms.*}` references for volumes.
2. Resources: schema `cleanrooms`; volumes runs, plans, approvals, evidence, kits, artifacts.
3. Job `cleanroomsdk_deploy`: python_wheel_tasks preflight → plan → approval_gate → create_room → share_assets → governance → kits → evidence (entry point `cleanroomsdk`), job parameters `manifest`, `target`, `catalog`, `approved_plan_sha256`, `allow_destructive` (D1).
4. Job `cleanroomsdk_integration_dev` (name `[dev <user>] cleanroomsdk integration dev`, resource key `cleanroomsdk_integration_dev`): one task running `tests/integration/run_dev_cycle.py` with the wheel installed. The cycle, for `examples/two_party_approval` with room `crsdk_build_<run>` and the documented dev variables (self-invite: own GMID, workspace id, current user email):
   0. **Sweep (D6):** delete rooms owned by the run-as user named `crsdk_build_*`, `crsdk_spike_*` or `crsdk_probe_*` with `created_at` older than 6 hours; log each.
   1. validate → preflight → plan → gate (dev policy, `not_required`) → apply creates the room (output catalog may be `skipped_quota`).
   2. re-plan: assert no actions (ignoring a pending `output_catalog` only when apply recorded `skipped_quota`).
   3. `collaborator generate`; then **notebook mode** for real on the partner side `<room>_partner_a`: run the kit notebook's steps through the Python API (preflight, plan, apply: grant + contribute `study.reference_features`); then `collaborator review --decision approve` on the creator's `overlap` notebook from the partner side; re-read etag.
   4. `verify --target dev` (dev subset per plan 15); assert exit 0.
   5. `run-notebook --notebook overlap --etag <approved etag>`; assert SUCCESS.
   6. `copy-out` to `<catalog>.study_results`: pass, or `skipped (catalog quota)`.
   7. `evidence` then `status --json`: pack written with every L200-E artifact listed; status board shows `partner_a` joined with 1 asset contributed.
   8. `finally`: delete the room (and the partner-side securable if it remains); assert it is gone.
   Write `cycle_result.json` (one entry per step: pass/skipped/fail, reason) to the runs volume and print it; exit non-zero when any step fails.
5. Write `tests/integration/run_dev_cycle.py` (with `--dry-run` that prints the step plan without API calls) and `tests/integration/README.md` (dev variables, required privileges, D7 run-as, no groups).
5a. Put the dry-run smoke test in `tests/integration/test_dry_run.py` without the `integration` marker; `scripts/run_tests.sh` (session 01) runs `tests/integration` with `-m "not integration"`.
6. Run `databricks bundle validate --strict -t dev` from `bundles/room_infra` (validate only).

## Acceptance Criteria
- [ ] `bundle validate --strict -t dev` passes for bundles/room_infra.
- [ ] Integration script is importable and has a dry-run mode used by `tests/integration/test_dry_run.py`; the dry-run lists steps 0–8 in order.
- [ ] `cleanroomsdk_deploy` defines job parameters `approved_plan_sha256` and `allow_destructive`.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `bundles/room_infra/**`
- `tests/integration/**`

## Dependencies
- Session 07
- Sessions 12–15 (commands by the plan 08 contract; 13 and 14 already merged, 12 and 15 in this wave).
