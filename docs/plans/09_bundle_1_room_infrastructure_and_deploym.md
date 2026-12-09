# Session 09: Bundle 1: room infrastructure and deployment job

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Author Bundle 1 (schemas, volumes, wheel artifact, the deployment job and an integration-test job) and the integration tests the job runs. Do not deploy.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L100 §5.2, §6; L300 §6 (S6); docs/plans/INDEX.md decisions D1, D3, D4, D6.

## Known issues
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `bundles/room_infra/databricks.yml`: bundle name `cleanroomsdk_room_infra`; targets dev (development mode), tst, prd; variables catalog (dev target default `hls_fde_dev`; no default elsewhere), room_manifest, run_as_service_principal. **dev target runs jobs as the deploying user** (no `run_as` block; FEVM's reused SP lacks CREATE CLEAN ROOM on the metastore, 2026-12-09); tst/prd set `run_as: service_principal_name: ${var.run_as_service_principal}`; artifact builds the wheel from the repo root (`../..`).
2. Resources: schema `cleanrooms`; volumes runs, plans, approvals, evidence, kits, artifacts.
3. Job `cleanroomsdk_deploy`: python_wheel_tasks preflight → plan → approval_gate → create_room → share_assets → governance (entry point `cleanroomsdk`), parameters manifest/target/catalog.
4. Job `cleanroomsdk_integration_dev`: one python_wheel_task (or spark_python_task) that runs `tests/integration/run_dev_cycle.py`: deploy plan for `examples/two_party_approval` with a `crsdk_build_<run>` room name using the documented same-metastore self-invite, approve (dev policy), apply, re-plan (assert no-op), then delete the room in a finally block. Exit non-zero on any failure.
5. Write `tests/integration/run_dev_cycle.py` and a README explaining required groups and SP.
6. Run `databricks bundle validate --strict -t dev` from `bundles/room_infra` (validate only).

## Acceptance Criteria
- [ ] `bundle validate --strict -t dev` passes for bundles/room_infra.
- [ ] Integration script is importable and has a dry-run mode used by a unit-level smoke test.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `bundles/room_infra/**`
- `tests/integration/**`

## Dependencies
- Session 07
