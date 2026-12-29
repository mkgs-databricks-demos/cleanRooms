# Session 15: Verify suite (V01–V09)

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-09

## Scope
Implement `verify` (L200-E negative-test suite V01–V09) with disposable probe assets that are always cleaned up, writing `verify_report.json`. Moved into Build 1 by D2. Each test declares which targets it can run on; on a same-metastore dev room the suite runs the single-party subset and reports the rest as `not_applicable` with the reason. Expose CLI registration through the shared contract; session 08 wires it.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md`, `docs/design/L200-E_verify_evidence.md` (Verify table), L300 §2.3 (Reviews), §5 (notebook task, task-run fields), §5.1 (JAR UDF), `docs/plans/INDEX.md` D5.
- Deterministic core, Python 3.11+, `databricks-sdk>=0.172.0`; exit codes from `errors.py`.
- Unit tests never touch the network (fake client). Run tests with `scripts/run_tests.sh`. No live API calls in this session.
- **CLI contract (shared with 08, 12, 13, 14):** `src/cleanroomsdk/verify/cli.py` defines `register(subparsers)` adding `verify` (`--room`, `--catalog`, `--tests V01,V02,...`, `--target`). Returns 0 when every applicable test passed or was skipped for a recorded reason, else 10.

## Known issues
- **Dev subset (D5 step 4):** same-metastore self-invite has one human identity, so V03 (non-runner) and V07 (data boundary) are `not_applicable` on dev (they need a real second party: tst/prd). V04 (outputs read-only) and V05 (new schema per run) need a readable output catalog: on the metastore catalog quota error they are `skipped (catalog quota)`.
- Spike f (run 5): overwriting a JAR **in place** does not reset notebook approval. V09 must change the notebook to point at a **new versioned JAR file name** and assert a new etag and `PENDING` review; also record (informational) that an in-place overwrite keeps `APPROVED`.
- Probe notebooks must use in-room names with the creator alias as catalog.
- Egress (V06) applies only to rooms with `egress: restricted`.

## Tasks
1. `verify/probes/`: small probe notebooks (ipynb) shipped as package data: `v01_probe`, `v06_egress_probe` (outbound HTTPS to a non-allowlisted host), `v09_jar_probe` template.
2. `verify/tests.py`: one function per test V01–V09 returning `VerifyResult(id, status: pass|fail|not_applicable|skipped, reason, evidence)`; each creates `crsdk_verify_<run>_<id>` assets and removes them in `finally`; uses `assets.py`, `room.apply` helpers and `runs.notebook.run_notebook` (session 14) for runs.
3. `verify/suite.py`: `run_verify(ctx, manifest, room, target, tests=None) -> VerifyReport`; applicability matrix by target and room type; writes `verify_report.json` to the run folder.
4. `verify/cli.py`: the `register` contract.
5. Tests `tests/unit/test_verify.py`: applicability matrix (dev vs prd), each test's pass and fail path with a fake client, cleanup on exception, quota skip for V04/V05.

## Acceptance Criteria
- [ ] Unit tests pass with no network.
- [ ] On target `dev` with a same-metastore room the plan of tests is V01, V02, V06 (restricted only), V08, V09 runnable; V03, V07 `not_applicable`; V04, V05 runnable or `skipped (catalog quota)`.
- [ ] Every created probe asset is removed in `finally` (asserted by test).
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/verify/**`
- `tests/unit/test_verify.py`

## Dependencies
- Session 07: assets, apply, governance.
- Session 14: `runs.notebook.run_notebook`.
