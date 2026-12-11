# Build 1 report from the external monitor (Devin)

**Date:** 2026-12-10
**Source:** Devin session `9608b77afafc4042ad149f8e669dfb88` (external build monitor, level 4, SP `mkgs-devin`), report delivered 2026-12-10 15:38–15:40 UTC in 12 parts, reproduced below unchanged except for joining the parts and the repeated table headers.
**Branch:** `mg-clean-rooms-sdk-build` at `38ab90b`.
**Requested by:** Matthew (owner), from the Genie Code thread that monitored the build.

## Verification notes (Genie Code, 2026-12-10)

Spot-checked against the Git folder at `38ab90b`; all confirmed:

* `bundles/room_infra/resources/storage.yml` declares a shared `approvals` volume, and `bundles/room_infra/src/deploy_task.py:151` grants on `${catalog}.cleanrooms.approvals`, while `src/cleanroomsdk/approval/file_provider.py:105` writes to `/Volumes/<catalog>/cleanrooms/<room>/approvals/<plan_id>/approval.json` (a per-room volume). Layout mismatch is real (P0 item 2).
* `src/cleanroomsdk/cli.py:187` emits `plan_dir`, while `deploy_task.py:132`/`:185` reads `plan_path` (always `None`), and `planner` is `w.current_user.me().user_name` (the run-as identity). Both real (P1 item 5).
* `skills/cleanroomsdk-builder/SKILL.md:33` still says to use `cr_*_<env>` groups (P0 item 3).
* `tests/unit/test_runs.py:108` builds `CleanRoomAssetNotebook(etag=...)` without `notebook_content` (P0 item 1).

One correction to section 2: in fresh run `286946924782015`, integration run `1464350058035` passed steps 0–3 and 8; step 7 `evidence` succeeded but `status` failed, so step 7 failed overall.

Not independently verified here: commit-to-module attributions, the "39 commits ahead / 200 files changed" count, and the module-level feature descriptions in section 1.

---

# Clean Rooms SDK (`cleanroomsdk`) — Build 1 Summary

Branch `mg-clean-rooms-sdk-build` is at `38ab90b` (39 commits ahead of `origin/main`; 200 files changed; 395 offline tests passing via `scripts/run_tests.sh`).

---

## 1. What We Built

### Package & CLI (`cleanroomsdk` v0.1.0.dev0)
- **Entry point & exit-code contract:** `src/cleanroomsdk/cli.py` and `src/cleanroomsdk/errors.py` (waves 1-0/1-4: `b384071`, `f0532bb`). Typed exit codes: `0` OK, `10` validation, `20` fixed drift, `30` approval rejected, `40` retryable remote, `50` partial apply.
- **11 CLI commands** (5 core + 6 registered via `register(subparsers)`):
  - Core (`src/cleanroomsdk/cli.py`): `validate`, `preflight`, `plan`, `approve`, `apply`.
  - Collaborator (`src/cleanroomsdk/kit/cli.py`): `collaborator` (`generate`, `preflight`, `plan`, `apply`, `review`).
  - Verify (`src/cleanroomsdk/verify/cli.py`): `verify`.
  - Evidence & status (`src/cleanroomsdk/evidence/cli.py`): `evidence`, `status`.
  - Runs (`src/cleanroomsdk/runs/cli.py`): `copy-out`, `run-notebook`.
- **Supporting core modules:** `src/cleanroomsdk/builders.py`, `src/cleanroomsdk/assets.py`, `src/cleanroomsdk/governance.py`, `src/cleanroomsdk/context.py`, `src/cleanroomsdk/util/hashing.py`, `src/cleanroomsdk/util/retry.py` (`1ae0108`).

### Manifest Schema 1.2 & Validation
- **Schemas & loader:** `src/cleanroomsdk/manifest/schema/cleanroom.schema.json`, `src/cleanroomsdk/manifest/schema/cleanroom.collaborator.schema.json`, `src/cleanroomsdk/manifest/loader.py`, `src/cleanroomsdk/manifest/model.py` (`b384071`, `81b1b48`). Supports variable substitution with typed coercion (booleans, null, JSON lists/objects, integers) and D3 principal lists (`owners`, `approvers`) with non-blocking deprecation warnings for legacy `owner_group`.
- **Offline rules (`A01`–`A18`):** `src/cleanroomsdk/manifest/rules.py` validates party count (1–9 invitees), UC-safe aliases, region limits, packaged-room rules, FQDN egress allowlists, runner aliases, regulated compliance standards, JAR UDF env >= 4 / shared volume / semver naming, plus 1.2 rules `A16` (approvers / SoD), `A17` (plain `output_catalog` name), and `A18` (`catalog.schema` copy-out target).
- **Live preflight (`A05`, `P01`–`P09`):** `src/cleanroomsdk/manifest/preflight.py` (`1ae0108`) checks creator cloud match, `CREATE CLEAN ROOM`, OpenSharing, serverless, region support, Delta/Iceberg assets, owner privileges, workspace compliance profile, notebook/JAR paths, and UDF JAR sha256 + Java 17 bytecode (`MIN_CLASS_MAJOR = 61`). `P09` is also re-run before notebook execution.

### Plan / Approval (D1) / Apply Flow
- **Snapshot & deterministic diff:** `src/cleanroomsdk/room/snapshot.py`, `src/cleanroomsdk/room/diff.py`, `src/cleanroomsdk/room/plan.py` (`7063fdc`, `81b1b48`). Classifies every field via `FIELD_CLASS`: `FIXED` drift raises exit `20` after writing `plan.json`/`plan.md`; `DESTRUCTIVE` actions require `allow_destructive`; output catalog is create-once; room owner is excluded from grant diffs; per **D8**, undeclared live auto-approval rules emit `unmanaged_auto_approval_rule` warnings and are never deleted.
- **D1 two-run approval gate:** `src/cleanroomsdk/approval/file_provider.py` (`1ae0108`, `970ad7f`). Supports both the main job-parameter path (`--approved-plan-sha256`, verifying triggering principal via `jobs.get_run().creator_user_name` and writing `approval.json` as evidence) and offline `cleanroomsdk approve`. Enforces hash match, live-snapshot staleness, TTL, `approval.approvers` membership, separation of duties, and `allow_destructive`. `VolumeFileStore` auto-creates the managed room volume on first write.
- **Ordered idempotent apply:** `src/cleanroomsdk/room/apply.py` (`c89c53a`, `970ad7f`, `81b1b48`). Re-checks gate and staleness, runs actions in `seq` order, asserts fixed settings post-create, handles raw `.ipynb` FILE export via temp notebook import/delete, records `skipped_quota` on FEVM's 5,000-catalog limit (D4), writes `run_record.json` after every action, and supports `--resume-from-run-id` after exit `50`.

### Collaborator Kit, Verify, Evidence/Status, Copy-Out & Runs
- **Collaborator kit:** `src/cleanroomsdk/kit/generator.py` and `src/cleanroomsdk/kit/partner.py` (`f0532bb`, `81b1b48`). Generates per-partner kits (bundle + notebook template) to `/Volumes/<catalog>/cleanrooms/<room>/kits/<alias>/`. Partner side reuses `diff`/`apply_plan` against `<room>_<alias>` on same-metastore self-invites, plus `collaborator review` for notebook/JAR approvals.
- **Verify suite (`V01`–`V09`):** `src/cleanroomsdk/verify/suite.py` and `src/cleanroomsdk/verify/tests.py` (`f0532bb`, `cf85ceb`). Disposable `crsdk_verify_*` probe notebooks (including `v04_output_probe.ipynb`) with LIFO `finally` cleanup, writing `verify_report.json`.
- **Evidence pack & status board:** `src/cleanroomsdk/evidence/pack.py`, `src/cleanroomsdk/evidence/exporters.py`, `src/cleanroomsdk/evidence/status.py` (`c89c53a`, `81b1b48`). Writes immutable per-run packs (`manifest`, `preflight`, `plan`, `approval`, `room_snapshot`, `assets`, `revisions`, `task_runs`, `jar_udfs`, `grants`, `events.parquet`, `audit.parquet`, `verify_report`, `status_board.json`, hashed `summary.md` with task-run vs system-table coverage).
- **Notebook runs & copy-out:** `src/cleanroomsdk/runs/notebook.py`, `src/cleanroomsdk/runs/copy_out.py`, `src/cleanroomsdk/runs/room_ops_render.py` (`7063fdc`, `81b1b48`, `cf85ceb`, `38ab90b`). `run-notebook` pins approved etags, merges manifest job parameters under caller `--param`, runs P09 JAR re-checks, falls back to `clean_room_task_runs.list` for `output_schema_info`, and captures `collaborator_job_run_info` errors. `copy-out` deep-clones (CTAS fallback) output tables with `cleanroomsdk.*` lineage properties, auto-creates missing target schemas once, and skips with exit `0` on D4 catalog quota.

### Bundles & Operator Skill
- **Bundle 1 (`bundles/room_infra`):** `bundles/room_infra/databricks.yml`, `cleanroomsdk_deploy` (8-task D1 job via `bundles/room_infra/src/deploy_task.py`), `cleanroomsdk_integration_dev`, and `storage.yml` (`f0532bb`).
- **Bundle 2 (`bundles/room_ops`):** `bundles/room_ops/databricks.yml` and rendered `two_party_approval.jobs.yml` (`7063fdc`).
- **Collaborator kit bundle (`bundles/collaborator_kit`):** `bundles/collaborator_kit/databricks.yml` (`f0532bb`), mirrored into package templates and tested for parity.
- **Operator skill:** `skills/cleanroom-operator/SKILL.md` with `plan_summary.py`, `status_board.py`, and `explain_exit.py` (`f0532bb`), verified by `tests/unit/test_operator_skill.py`. All three bundles pass `bundle validate --strict --target dev`.

### Dev Integration Job & What D5 Proved
- `tests/integration/run_dev_cycle.py` (job `542340254433780`, run `1036000276527012`, commit `cf85ceb`) executed end-to-end on FEVM dev (`hls_fde_dev`) against `examples/two_party_approval` (`crsdk_build_1036000276527012`) and exited `TERMINATED/SUCCESS`:
  - **Steps 0–8 all passed:** stale-room sweep, create/apply, no-op re-plan (with D8 unmanaged rule warning), partner kit generate + partner preflight/plan/apply + notebook review/approve, `verify --target dev`, `run-notebook overlap` with pinned etag and `--param min_cell_size=11`, **real `copy-out`** deep-cloning `overlap_counts` into `hls_fde_dev.study_results` (not quota-skipped), immutable `evidence` pack + `status` board showing `partner_a` joined with 1 asset, and cleanup deleting both creator and partner rooms (`0` `crsdk_*` rooms left).

### Stubbed, Dev-Only, or `not_applicable` on Dev
- **Verify `V03` (non-runner blocked) & `V07` (data boundary):** `not_applicable` on `dev` (`SINGLE_PARTY_TARGETS = {"dev"}` in `src/cleanroomsdk/verify/suite.py`) because FEVM dev uses a single-identity same-metastore self-invite.
- **D1 approval gate & separation of duties:** skipped by `dev` policy (`approval.required: false`) during the live integration run; covered by unit tests (`tests/unit/test_approval.py`, `tests/unit/test_cli.py`) but not yet exercised live on `tst`/`prd` with two human/SP identities.
- **`cleanroomsdk_deploy` job (`deploy_task.py`) & `bundles/room_ops` / `bundles/collaborator_kit` jobs:** validated (`bundle validate --strict -t dev`) but not deployed/run live (the D5 integration job calls the wheel CLI and `kit.partner` Python API directly).
- **`examples/packaged_jar_provider`:** validate-only; `./analyses/score_cohort.ipynb` referenced in `examples/packaged_jar_provider/cleanroom.yml` does not exist.
- **Evidence system tables (`events.parquet`, `audit.parquet`):** skipped gracefully when no `--warehouse-id` / SQL executor is supplied (as in step 7 of `run_dev_cycle.py`).

---

## 2. How the Build Went

- **Budget used:** **3 of 10** repairs/fresh runs (`1` repair + `2` fresh runs from `w1-5_sync`). Monitor commits: `0`.

| Run / Repair ID | Scope | Outcome | Notes / Root Causes |
|---|---|---|---|
| `118816615249171` (attempt 0) | Waves 1-0..1-5 | Wave 1-0 **FAIL** | Sessions 01 & 11 passed (`b384071`), but gate failed on stray file `setup/fevm_dev_setup.py` (EOF newline only in workspace Git folder). **Owner decision:** Matthew committed `5cac65e`. |
| Repair `962716522887303` (**1 of 10**) | Wave 1-0..1-5 | Waves 1-0..1-4 **PASS**; Wave 1-5 **FAIL** | Waves 1-0..1-4 passed cleanly (`1ae0108`, `7063fdc`, `c89c53a`, `f0532bb`; 388 tests). Wave 1-5 session 10 failed after 4 attempts (integration run `90128264086278`): `__file__` missing on serverless, missing per-room volume, raw `.ipynb` FILE HTML export unsupported, plus 4 convergence gaps (`enable_shared_output`, notebook `runners`, owner grants in `desired_grants`, and a platform-created `partner_a->creator` auto-approval rule), string `workspace_id` var vs schema A01, `pending_actions` reading count instead of `plan.json`, and `verify` missing `--manifest`. **Owner decision (D8):** ignore undeclared auto-approval rules as `unmanaged_auto_approval_rule` warnings; pushed `970ad7f`. |
| Fresh run `286946924782015` (**2 of 10**) | Wave 1-5 (`w1-5_sync`..`build_verdict`) | Wave 1-5 **FAIL** | Steps 0–3, 7 (`evidence`), 8 passed, but integration run `1464350058035` failed on V04/V05 (`output_schema_name` null), step 5 (`overlap.ipynb` partner-side user error), and step 7 (`status` missing `--var`), and `pytest` failed 1 pre-D8 test (`tests/unit/test_diff.py::test_rule_delete_is_destructive`, outside session 10's owned paths). Matthew committed session 10's 8 files + D8 test update (`81b1b48`) and recorded the run diagnosis (`14473a2`). |
| Fresh run `763660820126706` (**3 of 10**) | Wave 1-5 (`w1-5_sync`..`build_verdict`) | **BUILD_PASSED** | Session 10 converged in 3 attempts (`cf85ceb`): fixed manifest job param merging + `--param min_cell_size=11`, added `v04_output_probe.ipynb` + `clean_room_task_runs.list` output-schema fallback, added `CREATE SCHEMA IF NOT EXISTS` retry in `copy_out.py` (attempt 1 hit `SCHEMA_NOT_FOUND` on `hls_fde_dev.study_results`), and removed `sys.exit(0)` on serverless `spark_python_task` (attempt 2 failed on `SystemExit: 0`). Attempt 3 (`1036000276527012`) passed all 9 steps. Matthew then added 7 unit tests in `38ab90b` (395 passed). |

---

## 3. Recommended Next Steps (Prioritized)

### P0 — Fix Before Merging to `main`
1. **Fix `test_pin_etag_from_manifest` / `FakeAssets` for newer `databricks-sdk`:** `tests/unit/test_runs.py` line 108 constructs `CleanRoomAssetNotebook(etag=self.etag)` without `notebook_content`, which breaks on newer `databricks-sdk` releases where `notebook_content` is required. Pass `notebook_content=""` (and check `test_sdk_shapes.py` in CI against latest `databricks-sdk`).
2. **Reconcile `approvals` volume layout between `storage.yml` / `deploy_task.py` and `VolumeFileStore`:** `bundles/room_infra/resources/storage.yml` creates `<catalog>.cleanrooms.approvals` and `bundles/room_infra/src/deploy_task.py` line 151 grants `READ_VOLUME`/`WRITE_VOLUME` on `${catalog}.cleanrooms.approvals`, whereas `src/cleanroomsdk/approval/file_provider.py` line 105 writes to `/Volumes/<catalog>/cleanrooms/<room>/approvals/<plan_id>/approval.json` (a per-room volume `<room>`). This will break `cleanroomsdk_deploy` on `tst`/`prd` when `governance` runs; align both on one layout and add an integration/smoke test of `cleanroomsdk_deploy`.
3. **Align `skills/cleanroomsdk-builder/SKILL.md` with D3:** `skills/cleanroomsdk-builder/SKILL.md` line 33 still says `"use the cr_*_<env> groups"`, contradicting D3 (principal lists, no groups). Update it so future builder sessions don't re-introduce group grants.

### P1 — Hardening & Open Session Requests
4. **Decide `hls_fde_dev.study_results` provisioning (open session 10 request):** Either provision `study_results` in `setup/fevm_dev_setup.py` (P1 setup) so copy-out doesn't require `CREATE SCHEMA` on the environment catalog in `tst`/`prd`, or document `CREATE SCHEMA` explicitly as a required privilege for the `room_ops` run-as SP.
5. **Fix `deploy_task.py` separation-of-duties + `plan_path` handoff:** In `bundles/room_infra/src/deploy_task.py` lines 184–185: (a) `plan --json` emits `plan_dir`, not `plan_path` (so `ref["plan_path"]` is `None` and `gate()` falls back to `ref`, which lacks `created_at` / `live_snapshot_sha256` if TTL/staleness is checked); (b) `planner` is set to `w.current_user.me().user_name` (the run-as SP on `tst`/`prd`) rather than `triggering_principal(w, a.job_run_id)`, which would weaken SoD if the same human triggers both Run 1 and Run 2.
6. **Add missing `examples/packaged_jar_provider/analyses/score_cohort.ipynb`** (open session 11 request) so the packaged-room example can pass `preflight` (`P08`) as well as `validate`, or explicitly mark the example README as schema-only.
7. **Pass `--warehouse-id` in `run_dev_cycle.py` step 7** (optional on dev) so `events.parquet` and `audit.parquet` + task-run coverage cross-checks are exercised live rather than skipped.

### P2 — `tst` / `prd` Readiness
8. **Exercise D7 run-as SP and D1 two-run approval live on `tst`:** Deploy `bundles/room_infra` and `bundles/room_ops` with `--target tst --var run_as=<sp_app_id>`, verify Run 1 stops at `approval_gate` (exit `30`), a second principal approves via `approved_plan_sha256` (testing SoD), and `cleanroomsdk_deploy` completes all 8 tasks end-to-end.
9. **Run a true two-party test across two metastores/workspaces:** Exercise `bundles/collaborator_kit` on a real partner workspace and run the full `verify` suite including `V03` (non-runner blocked) and `V07` (data boundary).

### PR to `main` Readiness
- **Verdict:** **Ready for a PR to `main` after P0 items 1–3** (small, surgical fixes). Item 5 (`deploy_task.py` `plan_path` & `planner`) is also worth bundling before merging since it affects `cleanroomsdk_deploy` on `tst`/`prd`.
- **What the PR should contain:**
  - `src/cleanroomsdk/`, `bundles/` (`room_infra`, `room_ops`, `collaborator_kit`), `skills/cleanroom-operator/`, `examples/`, `tests/`, `scripts/run_tests.sh`, `pyproject.toml`, `.github/workflows/ci.yml`, and `docs/`.
  - **Exclude / double-check before merge:** confirm no `.build-status/` artifacts or temporary workspace state are tracked, and confirm whether `uv.lock` and `docs/sessions/` summaries should stay in `main` as Build 1 history.
