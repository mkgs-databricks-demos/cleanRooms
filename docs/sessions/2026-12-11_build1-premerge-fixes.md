# Build 1 pre-merge fixes

**Date:** 2026-12-11 · **Branch:** `mg-clean-rooms-sdk-build` · **Commits:** `ffc70bc`, `452f2db`, `28f18cf`, `28fed4e`, `4cec769`, `b5063ea`, `c7fe675` · **PR:** #4 · **Author:** Genie Code with the project owner · **Builds run:** none (no build or integration job runs; unit/contract tests only)

Follow-up to the [Build 1 report](2026-12-10_build1-external-monitor-report.md) (`0be5909`). All P0 items from section 3 of that report, plus P1 item 5, are fixed and pushed. PR #4 (`mg-clean-rooms-sdk-build` -> `main`) was then opened; its CI checks failed and were fixed in `b5063ea` (item 7), and all 4 CI jobs pass on that commit. `scripts/run_tests.sh` passes 406 tests.

## Summary

| Commit | Report item | Change |
| --- | --- | --- |
| `ffc70bc` | P0-1, P0-3 | Test fake works across SDK versions; builder skill grant text follows D3 |
| `452f2db` | P0-2 | approval.json moved to the shared `approvals` volume |
| `28f18cf` | follow-up to P0-1 | `uv.lock` at databricks-sdk 0.175.0; CI tests the SDK floor and latest |
| `28fed4e` | P1-5 | `deploy_task.py` plan path handoff and separation-of-duties planner |
| `4cec769` | follow-up to P0-2/P0-3 | L300 section 4 and L200-C approver text follow D3 |
| `b5063ea` | PR #4 CI checks | CI 'Validate examples' passes every example variable from one fixture, on dev and prd |
| `c7fe675` | external review agent PR review rec 4 | Unused variables removed from `tests/conftest.py` |

## Problems, root causes and changes

### 1. `FakeAssets` broke on some SDK versions (P0-1) — `ffc70bc`

* **Problem:** `tests/unit/test_runs.py` built `CleanRoomAssetNotebook(etag=...)`; `test_pin_etag_from_manifest` failed on SDK versions where `notebook_content` is a required constructor argument.
* **Root cause:** the required fields of SDK dataclasses differ between releases. The report called this a newer-SDK issue, but this session's SDK 0.122.0 (older than the pinned floor) also requires it, so it is a version-difference problem.
* **Change:** the fake builds the model with `CleanRoomAssetNotebook.from_dict({"etag": ...})`, which works whichever fields a release requires.

### 2. Builder skill still told sessions to grant to groups (P0-3) — `ffc70bc`

* **Problem:** `skills/cleanroomsdk-builder/SKILL.md` said to use the `cr_*_<env>` groups, contradicting D3.
* **Change:** grants go only to the principals the manifest names per role (`clean_room.owners`, `approval.approvers`, `grants[].principal`); no groups.

### 3. Approvals volume layout mismatch (P0-2) — `452f2db`

* **Problem:** `bundles/room_infra/resources/storage.yml` creates `<catalog>.cleanrooms.approvals` and `deploy_task.py` grants on it, but `approval_path()` wrote to `/Volumes/<catalog>/cleanrooms/<room>/approvals/<plan_id>/approval.json` (the room volume). `cleanroomsdk_deploy` would have broken on tst/prd.
* **Decision (owner, 2026-12-10):** use the shared volume. UC grants are per volume, so a dedicated volume lets approvers have WRITE on approvals only, not on the room's plans and evidence.
* **Change:** approval.json is now at `/Volumes/<catalog>/cleanrooms/approvals/<room>/<plan_id>/approval.json`. Both path builders changed: `approval_path()` (used by the gate, `approve`, `deploy_task.py`) and `RunContext.approvals_path()` (used by `evidence`). `VolumeFileStore` creates the `approvals` volume on first write if it is missing. A search found no other code using the old path.

### 4. Lock file behind; CI only tested the newest SDK — `28f18cf`

* **Problem:** `pyproject.toml` allows `databricks-sdk>=0.172.0` with no upper bound, so `run_tests.sh` and CI already install the newest release (0.175.0), while `uv.lock` pinned 0.173.0. Nothing tested the 0.172.0 floor, which is where the `notebook_content` kind of break shows up.
* **Change:**
  * `uv lock --upgrade-package databricks-sdk` moved only that package to 0.175.0 (same package proxy; dependency list unchanged; `uv lock --check` clean).
  * `.github/workflows/ci.yml` matrix is now Python 3.11/3.12 x SDK `min`/`latest` (4 jobs). `min` reads the floor from `pyproject.toml`, so raising it later needs no CI change. A step prints the installed SDK version.
* **Verified:** CI's test command on Python 3.12 passed 389 tests on both 0.172.0 and 0.175.0. Python 3.11 and GitHub Actions itself were not run.

### 5. `deploy_task.py` plan path and planner (P1-5) — `28fed4e`

* **Problem (a):** `plan --json` emits `plan_dir`, but the plan phase read `plan_path`, which was always empty. The gate then built approval.json from `plan_ref.json`, which lacks `created_at` and `live_snapshot_sha256`.
* **Problem (b):** the planner was `w.current_user.me()`, the job's run-as identity, which is the same principal on every run. Separation of duties could never fire, so the same person could plan and approve.
* **Root cause of a naive fix failing:** run 2 runs the plan phase again and gets a new `plan_id` (it includes `created_at`) with the same `plan_sha256`. Using only run 2's triggering principal as planner would make the approver always "the planner", so every approval would be rejected.
* **Change:**
  * The plan reference stores `<plan_dir>/plan.json`.
  * The first run that produces a plan hash (normally run 1) records its triggering principal once in `/Volumes/<catalog>/cleanrooms/<room>/plans/by-sha256/<plan_sha256>.json`; later runs keep that record. The gate compares the approver with it, ignoring case.
  * The gate fails closed (exit 30) when separation of duties is on and no planner is recorded, or when the plan reference has no plan path.
* **Tests:** new `tests/unit/test_deploy_task.py` (7 tests, in-memory Jobs and Files fakes). Against the previous `deploy_task.py`, 5 fail, including the same person triggering both runs with separation of duties on (old gate returned 0).

### 6. Design docs still described group-based approvers — `4cec769`

* **Problem:** `docs/design/L300_clean_rooms_sdk.md` section 4 and `docs/design/L200-C_approval_gate.md` said `cr_approvers_<env>` controls approvals, with SCIM group checks and an `approver_groups` field.
* **Change:** both docs now say approvers are the user and service-principal identities in `approval.approvers`, which alone have WRITE on the shared approvals volume; the run-as identity has READ only. The L300 example record shows `approvers_list_sha256` (what the code writes) instead of `approver_groups`, and the job-path planner is described as in item 5. A search found no remaining group or SCIM wording in either doc.

### 7. PR #4 CI checks failed at 'Validate examples' — `b5063ea`

* **Problem:** after PR #4 was opened, all 4 CI jobs (Python 3.11/3.12 x SDK min/latest) failed about 30 s in (Actions run 48808041766 on `6370b30`; the earlier run on `4cec769` failed the same way). Install, the SDK step and the unit/contract tests passed; `cleanroomsdk validate examples/two_party_approval/cleanroom.yml` failed with `A01 unresolved variables` (9 variables) and exit code 10.
* **Diagnosis:** by the external review agent (read-only review session `<session-id>`, issues and recommendations only), reproduced by Genie Code with the exact `ci.yml` `--var` list.
* **Root cause:** commit `b384071` moved `two_party_approval` to manifest schema 1.2, adding `owner_principal`, `approver_principal`, `runner_principal`, `reviewer_principal`, `browser_principal`, `partner_a_global_metastore_id`, `partner_a_email`, `regulated` and `expected_compliance_standards`. The `--var` list in `.github/workflows/ci.yml` was not updated. CI had never run on this branch before the PR, and `scripts/run_tests.sh` does not run that step (the unit tests supply their own variables), so nothing caught it.
* **Change **(external review agent recs 1-3, user approved):**
  * One source of offline example variables: new `tests/fixtures/example_vars.json` (`shared` plus one block per example), using separate principals, `regulated: true` and `["HIPAA"]`, so prd validation has no A16 self-approval warning. These are the values `tests/unit/test_builders.py` already used; it now reads them from the fixture.
  * New `scripts/example_vars.py` prints the `--var` arguments for an example.
  * CI 'Validate examples' validates every example on both dev and prd with those arguments, under `set -euo pipefail`. The unused `vendor_x_workspace_id` and `partner_c_workspace_id` are no longer passed.
  * New `tests/contract/test_example_vars.py` fails if an example uses a `${var.*}` the fixture lacks, naming the missing variable.
  * `README.md` quick start uses the same script, so its command works, and points to `examples/README.md` for real dev values.
* **Verified:** the validate step run from `ci.yml` passes both examples on dev and prd with no warnings; the README quick start passes; CI's test command passes 400 tests; `scripts/run_tests.sh` passes 406; removing a variable from the fixture fails the contract test. On GitHub, all 4 jobs pass on `b5063ea`.

### 8. Unused test variables (external review agent PR review rec 4) — `c7fe675`

* **Change:** removed `vendor_x_workspace_id` and `partner_c_workspace_id` from `VARS` in `tests/conftest.py`. Nothing outside `docs/` used them (other `partner_c` / `partner_cat` matches are an alias and a catalog name). `scripts/run_tests.sh` still passes 406 tests.

## Decisions

* **Shared approvals volume** (owner, 2026-12-10), item 3.
* **SDK range:** keep the `>=0.172.0` floor (no code needs 0.175-only features), lock to the latest release, and test both ends in CI (user approved).
* **Planner of record** for separation of duties on the job path is the first triggering principal per plan hash (item 5).
* **Example variables** (item 7): one fixture for CI, the README and `test_builders.py`. `tests/unit/test_loader_rules.py` keeps its own dev self-invite values (owner is also approver, as in `examples/README.md`), which its rule checks use.
* **External review of the PR #4 checks** (user instruction): The external review agent reviewed read-only and reported issues and recommendations only; Genie Code verified them and applied recs 1-3, then 4, after the user approved each.

## Corrections

* An earlier note in this session said `test_p09_recheck_passes_and_blocks_on_mismatch` fails on SDK 0.175. That was wrong: it failed only in an ad-hoc run (repo copy with `PYTHONPATH=src`) and passes under `run_tests.sh`, which also uses 0.175. Cause not found.
* The first CI-leg run failed `test_wheel_contains_package_data` on both SDK versions because the `uv` test environments had no `pip`; the test calls `python -m pip wheel`. CI's `setup-python` includes `pip`, and the test passes once it is installed.

## Not verified

* None of these fixes has run live. The dev policy skips the approval gate, and the `cleanroomsdk_deploy`, `room_ops` and `collaborator_kit` jobs have only passed `bundle validate`.
* The run-as identity is assumed to have write access to the room's `plans` folder for the planner record; it already writes plans and plan references there.
* No job YAML changed, so `bundle validate` was not re-run.
* Python 3.11 was tested only by GitHub Actions (item 7), not in the workspace.

## Still open (from the Build 1 report)

* P1-4: decide whether setup provisions ``<catalog>`.study_results` or copy-out keeps creating it (needs `CREATE SCHEMA` on tst/prd).
* P1-6: `examples/packaged_jar_provider/analyses/score_cohort.ipynb` is missing, so that example fails `preflight`.
* P1-7: `tests/integration/run_dev_cycle.py` step 7 passes no `--warehouse-id`, so evidence `events.parquet`/`audit.parquet` are skipped.
* P2-8: live two-run approval on tst with a run-as service principal and a second approver.
* P2-9: true two-party run across two workspaces/metastores, so V03 and V07 execute.
* PR #4 to `main`: checks pass; review and manual merge pending. A demo runbook.

## Files modified

* `tests/unit/test_runs.py`
* `skills/cleanroomsdk-builder/SKILL.md`
* `src/cleanroomsdk/approval/file_provider.py`
* `src/cleanroomsdk/context.py`
* `tests/unit/test_approval.py`
* `tests/unit/test_snapshot.py`
* `uv.lock`
* `.github/workflows/ci.yml`
* `bundles/room_infra/src/deploy_task.py`
* `tests/unit/test_deploy_task.py` (new)
* `docs/design/L300_clean_rooms_sdk.md`
* `docs/design/L200-C_approval_gate.md`
* `tests/fixtures/example_vars.json` (new)
* `scripts/example_vars.py` (new)
* `tests/contract/test_example_vars.py` (new)
* `tests/unit/test_builders.py`
* `README.md`
* `tests/conftest.py`
