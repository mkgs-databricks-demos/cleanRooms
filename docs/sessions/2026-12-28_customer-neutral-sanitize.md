# Make the repo customer-neutral for the distribution fork

Interactive · 2026-12-28 · Matthew Giglia | Field Engineering · branch `mg-genie-project-memory-refresh` (no commits made)

## Goal
Prepare the repo for the distribution fork `github.com/matthew-gigl-db/cleanRoomsSDK` (main only): no internal workspace, catalog, metastore, service principal, user, customer, person or third-party names or ids in tracked files; environment values become required variables or placeholders; a guard test keeps it that way.

## Decisions (owner, 2026-12-28)
* A. Renamed files are created as neutral copies; the owner deletes the old files by hand (tools cannot rename or delete).
* B. `catalog` is a required variable with no default in every bundle.
* C. The external monitoring/review agent is called "the external review agent".
* D. Real run/job ids in comments become `<run-id>` / `<job-id>` or neutral wording; tests use fake values.

## What was replaced (by category)
* Internal workspace name and host: "the dev workspace", "a test workspace on a second metastore", `<workspace-host>`.
* Internal catalogs: `<catalog>` in docs; `example_dev` in tests; required `catalog` variable (no default) in `bundles/room_infra`, `bundles/room_ops`, `bundles/collaborator_kit`, the kit bundle template and `basic_clean_room`.
* User email and user-named schemas or paths: `<user-email>`, `dev_<user>`, `owner@example.com` in tests.
* Workspace, metastore, sharing, service principal, warehouse and bundle ids: placeholders in docs (`<metastore-id>`, `<workspace-id>`, `<warehouse-id>`, `<service-principal-application-id>`); low-entropy fakes in tests (`3333...`, `4444...`, `5555...`, `0000aaaa0000aaaa`).
* Job and run ids: `<job-id>`, `<run-id>`; tests use `1000000000001`-style values.
* Dated demo room names: `crsdk_demo_<yyyymmdd>`; live manifests use `crsdk_demo_live` / `crsdk_demo_rehearsal_live`; tests use `crsdk_demo_example`.
* People and customer names: roles ("the project owner", "the second-metastore tester"); customer names removed from L100.
* Third-party room aliases and org names seen on a shared metastore (SDK spike research JSON): `party_a`...`party_e`, `<organization-name>`; central clean room ids `<central-clean-room-id>`.
* External review agent name: "the external review agent".
* Distribution URL: manifest schema `$id` and README point at the distribution repo.

## New variables and defaults
* `catalog` (all bundles): required, no default. Example: `databricks bundle deploy -t dev --var catalog=<catalog> --var evidence_warehouse_id=<warehouse-id>`.
* `basic_clean_room/databricks.yml`: per-target `workspace.host`, `catalog`, `higher_level_service_principal` values removed (the bundle `uuid` is kept); `higher_level_service_principal` defaults to `""` (pass it for creator/collab targets); target `collab_hls_fde` renamed `collab_same_metastore`.
* `tests/integration/run_dev_cycle.py`: `--catalog` is required.
* Notebook widgets now default to `""`: `setup/fevm_dev_setup` (`catalog`, with an assert), `setup/verify_second_metastore` (`creator_global_metastore`, `partner_a_demo_metastore`, `expected_host`, `dev_catalog`; checks print "not set" when empty), `spikes/s2_sdk_spike` (`jar_volume`, `pasted_sharing_identifier`), `examples/demo_oq/live/creator_live` (`room_name`, `catalog` with asserts; `warehouse_id` optional), and saved widget values cleared in `examples/demo_oq/seed/creator_seed` and the two `basic_clean_room` sample-data notebooks.
* `PROJECT_MEMORY.md` is neutral; environment values moved to `PROJECT_MEMORY.local.md`, which is git-ignored.

## Renamed files (new neutral copy; old file to delete by hand)
* `docs/plans/P1_fevm_dev_setup.md` → `docs/plans/P1_dev_setup.md`
* `docs/research/fevm_dev_setup_report.md` → `docs/research/dev_setup_report.md`
* `docs/sessions/2026-12-10_build1-devin-report.md` → `docs/sessions/2026-12-10_build1-external-monitor-report.md`
* `setup/fevm_dev_setup.py` → `setup/dev_setup.py`: content scrubbed in place; rename with `git mv setup/fevm_dev_setup.py setup/dev_setup.py` (keeps history).

## Guard test
`tests/contract/test_customer_neutral.py` scans every tracked and untracked, not ignored file (`git ls-files -co --exclude-standard`) under `CLEANROOMSDK_SCAN_ROOT` (`scripts/run_tests.sh` sets it to the repo, since the /tmp test copy omits `docs/`). Rules: corporate email (including masked forms), internal environment terms, 13-16 digit ids outside `tests/fixtures/` (fakes allowed: at most 3 distinct digits, two known fake ids, 13-digit epoch milliseconds; notebook `commandId` metadata ignored), sharing identifiers with a real-looking UUID, and a denylist of names stored as sha256 hashes. Skips `*.jar`, `uv.lock`, `PROJECT_MEMORY.local.md` and the renamed originals. `test_renamed_originals_deleted` fails until the old files are gone; `test_local_memory_is_git_ignored` checks the ignore rule. Findings print `path:line rule`, never the value. The allowlist has one file: this session log, for the internal-term and name rules only, because it names the old file paths.

## Results
* `scripts/run_tests.sh`: 541 passed, 1 failed (`test_renamed_originals_deleted`, expected until the old files are deleted). Before this session: 536 passed; the 6 new tests are the guard.
* `tests/unit/test_diff.py::test_golden_plan[create_from_scratch]`: golden plan id and hash updated, because the plan note text changed ("metastore catalog quota").
* `cleanroomsdk validate -m <manifest> -t dev|prd --catalog main_cr` with `scripts/example_vars.py` values: OK for `demo_oq`, `packaged_jar_provider` and `two_party_approval` on both targets.
* `clean-rooms-overview.html`: no names or ids.
* Inventory search after the changes: hits only in the four renamed originals and in the guard test's own split patterns. Every changed `.json`, `.ipynb` and `.yml` file parses.
* Not checked: `databricks bundle validate` (offline only), notebook runs.

## Redeploys and permissions
* `basic_clean_room` deploys only a schema, a sample-data job, a dashboard and a SQL warehouse; it never creates a clean room. A redeploy needs `USE CATALOG` and `CREATE SCHEMA` on the catalog (or ownership of the existing schema) and the right to create the warehouse and dashboard. It does not need `CREATE CLEAN ROOM` on the metastore.
* `bundles/room_infra` (`cleanroomsdk_deploy`): redeploying the bundle with `--var catalog=...` changes no room. A later deploy-job run needs `CREATE CLEAN ROOM` on the metastore only if its plan creates a room; adding or removing assets in an existing room needs room owner or `MODIFY CLEAN ROOM`, and grants need owner or `MANAGE`. The metastore privilege expired 2026-12-26, so re-request it before creating any new demonstration or test room.
* Target rename: `collab_hls_fde` is now `collab_same_metastore`, and the state path includes the target name. Before the first deploy of the new target, either destroy the old deployment (from a checkout of `main` before this change: `databricks bundle destroy -t collab_hls_fde`) or bind the existing schema, job, dashboard and warehouse to the new target with `databricks bundle deployment bind`. Otherwise the deploy fails on the existing schema or creates duplicates.
* Workspace Deployments panel: it cannot pass `--var`, so it fails with "no value assigned to required variable catalog". Put the values in `basic_clean_room/.databricks/bundle/<target>/variable-overrides.json` (git-ignored by `basic_clean_room/.gitignore`), for example `{"catalog": "<catalog>", "higher_level_service_principal": "<service-principal-application-id>"}`. Done for `creator` on 2026-12-28; `bundle validate --strict -t creator` OK.

## Late fixes in this session
* Three real central clean room ids in the SDK spike research reports became `<central-clean-room-id>`; one in `tests/fixtures/live/empty_active_room.json` (and its assertion in `tests/unit/test_snapshot.py`) became a fake id.
* `PROJECT_MEMORY.md`: added the clean-room privilege and target-rename notes; open items updated.
* `basic_clean_room/README.md`: new section "Variable override files (Deployments panel)" with the file path and format, which variables each target needs, and step-by-step instructions for Genie Code (ask the user for values, never guess or reuse another environment's, keep values out of tracked files, check `git check-ignore`, `bundle validate --strict`, don't deploy production targets unasked). "How to run the demo" step 1 and the stale "Known limitations" bullet about per-target hosts and catalogs were updated to match.
* The owner deleted the three old files and ran the `git mv`. Final run: 542 passed (guard included).

## basic_clean_room deployments after the sanitize
* Variable override files created for `dev`, `creator`, `collab` and `collab_same_metastore` with the owner's values (git-ignored; `git check-ignore` confirms all four). `bundle validate --strict` OK for every target.
* `creator`: deployed by the owner from the Deployments panel. Checked: schema `<catalog>.creator_clean_room_sample_data` exists and the run-as service principal has `ALL_PRIVILEGES` and `MANAGE`; the job runs as the service principal (not run yet, so no tables); dashboard active; warehouse running.
* `collab`: its catalog is in the partner workspace, so the override file here is not used. Create it again in the partner workspace's Git folder (`.databricks/` is not synced by Git).
* `collab_same_metastore`: the schema, job, dashboard and warehouse of the old `collab_hls_fde` deployment were bound to the new target with `databricks bundle deployment bind`, then the target was deployed. Result:
  * Dashboard recreated: its parent path moved to the new target folder, which forces a recreate, so it has a new id and URL. The old dashboard is in Trash.
  * Job updated in place (same id): task `metric_veiws` became `metric_views`, the unused `vector_search` environment was dropped, notebook paths moved to the new target folder, and the refresh task points at the new dashboard.
  * Schema kept with its data (7 tables and views); schema grants and dashboard and warehouse permissions added. Warehouse unchanged.
  * `bundle plan -t collab_same_metastore` afterwards: 0 to add, 0 to change, 0 to delete, 7 unchanged.
* Old state folder `/Workspace/.bundle/basic_clean_room/collab_hls_fde` moved to Trash (restorable). Not `bundle destroy`: its state still listed the bound resources, so a destroy could have deleted them. `bundle plan` still shows 0 changes afterwards.

## Override files for the other bundles
Problem: `bundles/room_infra`, `bundles/room_ops` and `bundles/collaborator_kit` have the same required variables but no override-file instructions, and their `.databricks/` was ignored only by the `.gitignore` the CLI writes inside `.databricks/` after a first bundle command. In a fresh clone, an override file created by hand before any bundle command could be committed. Generated collaborator kits had no ignore rule at all.

Changes:
* Root `.gitignore`: `.databricks/` (covers every bundle folder in the repo).
* `bundles/collaborator_kit/.gitignore` and its packaged copy `src/cleanroomsdk/kit/templates/bundle/.gitignore` (identical, as `test_packaged_bundle_matches_repo_bundle` requires), so every generated kit's `bundle/` carries the rule. `pyproject.toml` artifacts: added `src/cleanroomsdk/kit/templates/**/.gitignore`; a wheel built from a /tmp copy contains it.
* `src/cleanroomsdk/kit/generator.py`: kit README gains a Deployments-panel line with the override path and a JSON example; docstring notes the `.gitignore`.
* Root `README.md`: new section "Variable override files (Deployments panel)" with the values each bundle and target needs and the same Genie Code steps as `basic_clean_room/README.md`.
* Tests: `test_kit.py` expects `bundle/.gitignore` in a generated kit and the override path in its README; `test_customer_neutral.py` adds `test_bundle_override_files_are_git_ignored` (every folder with a `databricks.yml` must be covered by a repo `.gitignore`; the CLI-written one does not count) and `test_bundle_ignore_rule_catches_missing` (negative cases).

Checks: `scripts/run_tests.sh` 544 passed; `git check-ignore -v --no-index` shows the root or bundle `.gitignore` as the rule for all five bundle folders; `bundle validate --strict -t dev --var catalog=<catalog>` OK for `room_infra`, `room_ops` and `collaborator_kit`.

Decision (user): `room_ops` `room_name` has no dev default any more (the `crsdk_build_example` value was removed from `bundles/room_ops/databricks.yml`). Dev rooms vary, so Genie Code asks which room every time it writes the override file; the root README table and step 2 say so. Check: `bundle validate -t dev` without it fails with `no value assigned to required variable room_name`; with `--var room_name=<room>` it is OK; 544 tests pass. Same change for `bundles/collaborator_kit` (user): dev defaults `room_name: crsdk_build_example` and `alias: partner_a` removed from `bundles/collaborator_kit/databricks.yml` and its packaged copy `src/cleanroomsdk/kit/templates/bundle/databricks.yml` (still identical), so generated kits no longer carry them; root README table updated. Check: `bundle validate -t dev --var catalog=<catalog>` fails with `no value assigned to required variable room_name`; with `room_name` and `alias` it is OK; 544 tests pass. Plan docs under `docs/plans/` that mention dev defaults are historical and unchanged.

## Bundle READMEs (deploy guide per bundle)
* New `README.md` in `bundles/room_infra`, `bundles/room_ops` and `bundles/collaborator_kit`, each with: what it deploys, before you start, targets, variables, deploy (CLI and Deployments panel override file), **Quick start with Genie Code** (the questions Genie Code asks, where each answer comes from, what it then does), and a custom-target recipe. Placeholders only.
* `src/cleanroomsdk/kit/templates/bundle/README.md` is an identical copy (required by `test_packaged_bundle_matches_repo_bundle`), so every generated kit's `bundle/` folder ships it; `pyproject.toml` artifacts gained `src/cleanroomsdk/kit/templates/**/*.md` (wheel checked: contains it); `tests/unit/test_kit.py` expects `bundle/README.md`.
* Root README: "Deploying the bundles" links each bundle README in deploy order; step 4 says production targets validate without `--strict`. `basic_clean_room/README.md`: Genie Code question table and a custom-target subsection.
* Verified: `--strict -t dev` gives `Validation OK!` for all three bundles; `tst`/`prd` (non-strict) give exactly the two root-path warnings. A scratch custom target with its own `root_path` (repo untouched) still warns under `--strict` (run-as identity not in bundle permissions; with a `permissions` block, folder permissions not declared), so the READMEs say to validate custom production targets without `--strict` and don't claim a strict-clean recipe. `room_ops_render` needs every manifest `${var.*}` (else `A01`); documented. Tests: 544 passed.
* New test `tests/contract/test_bundle_readmes.py` (user asked): every folder with a `databricks.yml` (found with `git ls-files`, scanning `CLEANROOMSDK_SCAN_ROOT` so `basic_clean_room` is included) must have a `README.md` that names each of its targets as `` `<target>` ``, mentions `variable-overrides.json` and has Genie Code set-up steps; plus a helper test with synthetic gaps. Checked on a scratch copy with one README removed and one target un-named: the test failed with exactly those two problems. Tests: 547 passed.

## Open items
* `basic_clean_room` target `collab` is not redeployed: create its override file in the partner workspace and deploy from there.
* The name denylist includes a short token that also matches internal catalog names; keep it, or narrow it if it flags a legitimate word.
* `docs/plans/waves.json` still lists Build 2 waves (unchanged by this session).

## Appendix: changed locations (path: new-file line numbers; values not shown)
New files: `docs/plans/P1_dev_setup.md`, `docs/research/dev_setup_report.md`, `docs/sessions/2026-12-10_build1-external-monitor-report.md`, `tests/contract/test_customer_neutral.py`, this file.

* `.gitignore`: 9-10
* `PROJECT_MEMORY.md`: 3-5, 11, 21-22, 24, 26-32, 34, 39, 43, 56-58, 60-61, 64
* `README.md`: 14, 20-22, 62-66
* `basic_clean_room/README.md`: 74-77, 87, 90, 94-99, 105
* `basic_clean_room/databricks.yml`: 19, 40(del), 57(del), 74, 98(del), 100, 115, 139(del), 141, 147, 153, 177(del), 179
* `basic_clean_room/pyproject.toml`: 4
* `basic_clean_room/src/sample_data_generation/create metric views.ipynb`: 177-178, 199, 210-211, 226, 237-238
* `basic_clean_room/src/sample_data_generation/create sample data.ipynb`: 684, 711, 745
* `bundles/collaborator_kit/databricks.yml`: 37(del)
* `bundles/room_infra/databricks.yml`: 30, 50(del), 52-53
* `bundles/room_infra/resources/storage.yml`: 3
* `bundles/room_infra/src/deploy_task.py`: 259, 267-268
* `bundles/room_ops/databricks.yml`: 15, 31(del)
* `docs/demo/GENIE_LIVE_SCRIPT.md`: 8, 39, 43, 54-55, 220, 247, 249
* `docs/demo/LIVE_SCRIPT.md`: 10, 23, 56, 81, 98, 104-106, 127, 152, 165, 176, 188, 218, 244, 259, 281, 283, 286, 306, 318, 352, 358
* `docs/demo/RUNBOOK.md`: 3, 5, 7, 13, 15, 55, 75
* `docs/demo/coverage_matrix.md`: 5, 15, 38
* `docs/demo/screens/README.md`: 7, 9-10, 14
* `docs/design/L100_clean_rooms_sdk.md`: 4, 48, 64, 234, 242
* `docs/design/L200-A_manifest_validation.md`: 73
* `docs/design/L200-B_plan_apply_engine.md`: 54
* `docs/design/L200-C_approval_gate.md`: 46
* `docs/design/L200-D_collaborator_kit.md`: 34
* `docs/design/L200-E_verify_evidence.md`: 48
* `docs/design/L200-F_genie_skills.md`: 29
* `docs/design/L200-G_uc_skills_library.md`: 64-67, 69, 93
* `docs/design/L300_clean_rooms_sdk.md`: 297, 301-302, 305, 317, 328, 337
* `docs/plans/03_preflight_checks_p01_p09.md`: 21
* `docs/plans/05_desired_state_builders.md`: 25
* `docs/plans/07_apply_executor.md`: 21
* `docs/plans/09_bundle_1_room_infrastructure_and_deploym.md`: 20, 23, 28, 38
* `docs/plans/10_converge_deploy_bundle_1_to_dev_and_run_.md`: 20-22, 24, 30
* `docs/plans/11_manifest_schema_1_2_principals_and_outputs.md`: 6, 17-19
* `docs/plans/13_evidence_pack_and_status_board.md`: 17
* `docs/plans/14_copy_out_and_room_ops_bundle.md`: 15
* `docs/plans/15_verify_suite.md`: 15
* `docs/plans/26_tst_two_metastore_and_live_approval.md`: 10
* `docs/plans/27_converge_dev_and_tst.md`: 7, 9
* `docs/plans/33_skills_source_tree_and_renderer.md`: 6
* `docs/plans/35_bundle_skills_install.md`: 7
* `docs/plans/38_converge_build_3.md`: 5
* `docs/plans/INDEX.md`: 6, 19, 30, 68, 71-72, 113, 134, 154, 214
* `docs/plans/P2_sdk_spike.md`: 3, 6
* `docs/plans/P3_genie_one_skills_spike.md`: 3, 9, 13
* `docs/plans/P4_tst_second_metastore.md`: 1, 3, 11-13, 15, 17-19, 23, 25, 29, 31, 34, 37, 44-46, 54, 57, 69
* `docs/plans/build-waves.vars.json`: 4, 6-9
* `docs/plans/waves.json`: 7-8, 27, 29, 76, 101-103, 191, 227, 616-617
* `docs/research/2026-12-09_cross_region_gdpr_clinical_trials.md`: 5, 97
* `docs/research/2026-12-09_sdk_spike.md`: 16-17, 27-30, 55-227 (JSON block, 60 lines), 299, 301, 307
* `docs/research/2026-12-09_sdk_spike_120907094f02.md`: 14, 25-28, 53-225 (JSON block, 60 lines), 242, 248-250, 255-256, 265-266, 334, 342
* `docs/research/2026-12-09_sdk_spike_1209072811af.md`: 25-28, 53-225 (JSON block, 60 lines), 242, 248-250, 255-256, 265-266
* `docs/research/2026-12-09_sdk_spike_1209080189a3.md`: 25-28, 53-225 (JSON block, 60 lines), 242, 248-250, 255-256, 265-266
* `docs/sessions/2026-12-07_build0-design-and-diagrams.md`: 9
* `docs/sessions/2026-12-07_build1-s1-scaffold.md`: 21
* `docs/sessions/2026-12-09_basic-clean-room-review-cleanup.md`: 23, 34
* `docs/sessions/2026-12-09_build1-readiness-review.md`: 11, 14, 19, 23
* `docs/sessions/2026-12-09_w1-0-01-repo-bootstrap-ci-contract.md`: 3, 28
* `docs/sessions/2026-12-09_w1-0-11-manifest-schema-1-2.md`: 3, 6, 15, 23, 30
* `docs/sessions/2026-12-09_w1-1-02-run-context-hashing-snapshot.md`: 3
* `docs/sessions/2026-12-09_w1-1-03-preflight-checks.md`: 3, 19, 41, 46
* `docs/sessions/2026-12-09_w1-1-04-approval-gate.md`: 3
* `docs/sessions/2026-12-09_w1-1-05-desired-state-builders.md`: 3
* `docs/sessions/2026-12-09_w1-2-06-diff-and-deterministic-plan.md`: 3
* `docs/sessions/2026-12-09_w1-2-14-copy-out-room-ops.md`: 3, 6, 33, 35
* `docs/sessions/2026-12-09_w1-3-07-apply-executor.md`: 3
* `docs/sessions/2026-12-09_w1-3-13-evidence-status-board.md`: 3, 33
* `docs/sessions/2026-12-09_w1-4-08-cli-wiring.md`: 3
* `docs/sessions/2026-12-09_w1-4-09-bundle-1-room-infra.md`: 3, 9, 18
* `docs/sessions/2026-12-09_w1-4-12-collaborator-kit.md`: 3, 23
* `docs/sessions/2026-12-09_w1-4-15-verify-suite.md`: 3
* `docs/sessions/2026-12-09_w1-4-16-cleanroom-operator-skill.md`: 3
* `docs/sessions/2026-12-09_w1-5-10-converge-integration-dev-run2.md`: 3, 6, 8, 21-24
* `docs/sessions/2026-12-09_w1-5-10-converge-integration-dev-run3.md`: 1, 9, 21-23, 26, 32-33, 37
* `docs/sessions/2026-12-09_w1-5-10-converge-integration-dev.md`: 3, 8, 13-16, 19, 21
* `docs/sessions/2026-12-11_build1-premerge-fixes.md`: 3, 5, 17, 65, 67, 75, 85, 101
* `docs/sessions/2026-12-12_demo-prep.md`: 6, 15-17, 22-23, 26, 37
* `docs/sessions/2026-12-12_w2-1-21-held-over-examples-evidence.md`: 3, 19
* `docs/sessions/2026-12-12_w2-1-21-revalidation.md`: 1, 6, 26
* `docs/sessions/2026-12-12_w2-1-22-study-results-default-rules.md`: 3, 7, 16, 25, 37, 44, 55
* `docs/sessions/2026-12-12_w2-1-23-manifest-schema-1-3-residency.md`: 3, 5, 7, 20
* `docs/sessions/2026-12-13_w2-1-21-revalidation-run3.md`: 1, 6, 19, 22
* `docs/sessions/2026-12-13_w2-1-23-revalidation.md`: 1, 3, 5, 9, 20-21
* `docs/sessions/2026-12-13_w2-2-24-residency-preflight-checks.md`: 3
* `docs/sessions/2026-12-13_w2-2-25-residency-evidence.md`: 3
* `docs/sessions/2026-12-13_w2-4-27-converge-dev-run2.md`: 3, 5, 12-15, 27-28, 30, 33-34, 40
* `docs/sessions/2026-12-13_w2-4-27-converge-dev.md`: 3, 9-12, 17, 24, 26, 30, 33
* `docs/sessions/2026-12-14_jar-analysis-demo.md`: 11, 28-30, 35
* `docs/sessions/2026-12-14_live-demo-scripts-and-genie-skills.md`: 31-32
* `docs/sessions/2026-12-14_plan-summary-cli-json.md`: 30
* `docs/sessions/2026-12-21_stale-text-fixes.md`: 20, 23
* `docs/sessions/2026-12-28_build-3-decisions.md`: 18
* `docs/sessions/INDEX.md`: 3 (this entry), 13-16, 22
* `examples/README.md`: 7, 22-26, 34-43, 49-53, 55-56, 62
* `examples/demo_oq/live/creator_live.ipynb`: 61-62, 66, 88-89, 405
* `examples/demo_oq/live/partner_a.live.collaborator.yml`: 1-2, 10
* `examples/demo_oq/live/partner_a.rehearsal.collaborator.yml`: 1-2, 10
* `examples/demo_oq/seed/creator_seed.ipynb`: 200, 269
* `examples/two_party_approval/cleanroom.yml`: 3, 7
* `examples/two_party_approval/partner_a.collaborator.yml`: 2
* `pyproject.toml`: 37
* `scripts/run_tests.sh`: 33-34
* `setup/fevm_dev_setup.py`: 4, 7-8, 12, 25, 44, 105, 247, 252, 256
* `setup/verify_second_metastore.ipynb`: 18, 38-46, 56, 64-65, 71-74, 130-132, 183
* `skills/README.md`: 15, 28
* `skills/cleanroom-collaborator/SKILL.md`: 15
* `skills/cleanroom-operator/SKILL.md`: 13, 59
* `skills/cleanroomsdk-builder/SKILL.md`: 3, 12
* `spikes/README.md`: 7
* `spikes/s2_sdk_spike.py`: 7, 34, 149, 503
* `src/cleanroomsdk/evidence/exporters.py`: 174, 319
* `src/cleanroomsdk/governance.py`: 8, 32
* `src/cleanroomsdk/kit/partner.py`: 4
* `src/cleanroomsdk/kit/templates/bundle/databricks.yml`: 37(del)
* `src/cleanroomsdk/manifest/schema/cleanroom.collaborator.schema.json`: 3
* `src/cleanroomsdk/manifest/schema/cleanroom.schema.json`: 3
* `src/cleanroomsdk/manifest/sharing_id.py`: 3, 5
* `src/cleanroomsdk/room/apply.py`: 290
* `src/cleanroomsdk/room/diff.py`: 342, 393
* `src/cleanroomsdk/runs/copy_out.py`: 8, 207
* `src/cleanroomsdk/runs/notebook.py`: 116
* `src/cleanroomsdk/runs/room_ops_render.py`: 19, 44
* `src/cleanroomsdk/verify/suite.py`: 9
* `src/cleanroomsdk/verify/tests.py`: 285
* `tests/fixtures/example_vars.json`: 2, 21
* `tests/fixtures/live/empty_active_room.json`: 6, 12, 19-21, 26-27, 34-35
* `tests/fixtures/live/room_with_assets.json`: 6, 20-21, 26-28, 35-36, 64
* `tests/golden/plans/create_from_scratch.plan.json`: 108, 201-202
* `tests/golden/plans/create_from_scratch.plan.md`: 3, 5, 49
* `tests/integration/README.md`: 1, 22-25, 34, 37
* `tests/integration/run_dev_cycle.py`: 3, 326, 328, 386, 453-454, 482
* `tests/integration/test_dry_run.py`: 25, 33-34, 36-37
* `tests/unit/test_approval.py`: 19
* `tests/unit/test_demo_oq_live.py`: 14-15
* `tests/unit/test_deploy_task_exit.py`: 3, 43
* `tests/unit/test_evidence.py`: 31, 34-35, 50, 107, 136, 247, 317
* `tests/unit/test_evidence_coverage_partner.py`: 3, 18-19, 31, 39, 42, 44, 46, 54, 56, 62, 72-73, 84, 92, 96, 108, 114
* `tests/unit/test_evidence_residency.py`: 65, 109
* `tests/unit/test_evidence_run_ids.py`: 3, 15, 18, 22
* `tests/unit/test_kit.py`: 194, 199, 201, 213, 220, 245, 396, 400
* `tests/unit/test_loader_rules.py`: 20, 265, 267
* `tests/unit/test_preflight.py`: 53
* `tests/unit/test_runs.py`: 27, 30-31, 37, 57, 59, 153, 211, 213, 215, 224, 233, 239, 242, 261, 270, 275, 314, 381, 385, 387, 389-390, 396, 398, 402, 407, 430, 449, 454, 469
* `tests/unit/test_schema.py`: 138
* `tests/unit/test_snapshot.py`: 166, 168, 172, 199, 212
* `tests/unit/test_verify.py`: 27, 30-31, 35
* `tests/unit/test_workspace_paths.py`: 3
