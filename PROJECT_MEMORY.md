# Project memory: cleanRooms / Clean Rooms SDK

Shared context for people and agents working in this repo. Keep it short and factual; update it when a fact changes. Last updated 2026-12-28 (current as of `main` = `04b0ac1`).

This file is customer-neutral: no people, customer, workspace, metastore, job or warehouse values. Put the values for your own environment in `PROJECT_MEMORY.local.md` at the repo root; it is git-ignored and is the only file the guard test `tests/contract/test_customer_neutral.py` skips.

## What this is
* `cleanroomsdk`: declarative, deterministic deployment of Databricks Clean Rooms from one `cleanroom.yml` (validate, preflight, plan, approve, apply, verify, evidence, status, copy-out, run-notebook, collaborator kit). The runtime contains no agent calls.
* Builds 1 and 2 are merged to `main` (PR #6, merge commit `e139259`); the live-demo scripts and skills followed in PR #7. On 2026-12-28 PRs #8 (`plan_summary.py` fix), #9 (`cohort_stats` JAR analysis, stale-text fixes, P4) and #10 (Build 3 plans) were merged, then #11 (`clean-rooms-overview.html`, `main` = `04b0ac1`). Build 3 (Unity Catalog skills library installed with the SDK; tst on two metastores) is planned in [docs/plans/INDEX.md](docs/plans/INDEX.md): plans 31-38, prerequisites P3 (Genie One skills spike) and P4 (tst on a second metastore), design L200-G; decisions D13-D19 confirmed 2026-12-28 (summary in the plans index).
* Owner: Matthew Giglia (Field Engineering).
* Repos: development happens in the dev repo; the customer-facing distribution repo is `github.com/matthew-gigl-db/cleanRoomsSDK` (a fork that carries `main` only). A one-page overview is in `clean-rooms-overview.html`.
* Genie Code skills in `skills/` ([skills/README.md](skills/README.md)): `cleanroom-operator` (creator), `cleanroom-collaborator` (partner, draft of Build 3 plan 37), `cleanroomsdk-builder` (build waves only). Register the parent `skills/` folder in Genie Code (Customizations > Skills > New > Add from workspace folder) and keep only your side's skill on: the operator skill only explains partner commands. Build 3 replaces the operator and collaborator workspace skills with published UC skills of the same names (D17, D18).

## Conventions
* Never commit to `main`; feature branches `<initials>-genie-<short-description>`, merged by PR.
* No customer or attendee names, protocol titles or row text in repo files; cite OQ steps as "OQ 2.4".
* Approvals are human (D1): run 2 of the deployment job is triggered by an approver; with separation of duties the planner cannot approve. No tool or skill approves on anyone's behalf.
* Rooms named `crsdk_demo_*` are demonstration rooms: never deleted by the integration sweep, and deleted only with the owner's explicit approval. Test rooms are `crsdk_build_*`, `crsdk_spike_*`, `crsdk_probe_*`.
* Session logs: `docs/sessions/YYYY-MM-DD_short-description.md`. Plans: `docs/plans/INDEX.md` and `waves.json` (Genie Build Waves format).

## Environment
Every bundle requires `catalog` (no default): pass `--var catalog=<catalog>` or set `BUNDLE_VAR_catalog`. The evidence SQL warehouse is optional (`--var evidence_warehouse_id=<warehouse-id>`). See [README.md](README.md) and [examples/README.md](examples/README.md).

Each bundle folder has a deploy README (targets, variables, Deployments-panel override file `.databricks/bundle/<target>/variable-overrides.json`, Quick start with Genie Code questions, custom target): [bundles/room_infra](bundles/room_infra/README.md), [bundles/room_ops](bundles/room_ops/README.md), [bundles/collaborator_kit](bundles/collaborator_kit/README.md) (identical copy ships in every kit's `bundle/`), [basic_clean_room](basic_clean_room/README.md). `tests/contract/test_bundle_readmes.py` fails if a bundle's README is missing, doesn't name a target, or lacks the override/Genie Code steps.

| Item | Where |
|---|---|
| Catalog | `<catalog>` with schemas `cleanrooms`, `study`, `study_results` |
| State volumes | `/Volumes/<catalog>/cleanrooms/` (per-room `runs/`, `plans/`, `kits/`, `evidence/`) |
| Jobs | `cleanroomsdk_deploy` (bundles/room_infra), `cleanroomsdk_integration_dev` (dev only), room-ops jobs (bundles/room_ops) |
| Workspace, metastore, job, warehouse ids | `PROJECT_MEMORY.local.md` (git-ignored) |

## Demonstration rooms
Demonstration rooms are named `crsdk_demo_<yyyymmdd>` (primary), with `_spare`, `_twoparty` and `_live` variants; the partner side of a room is `<room>_partner_a`. The live scripts are [docs/demo/LIVE_SCRIPT.md](docs/demo/LIVE_SCRIPT.md) (terminal) and [docs/demo/GENIE_LIVE_SCRIPT.md](docs/demo/GENIE_LIVE_SCRIPT.md) (Genie Code). The literal collaborator manifests in `examples/demo_oq/live/` use `crsdk_demo_live` and `crsdk_demo_rehearsal_live`; set `room_name` to your room before use. The names of the rooms in your environment go in `PROJECT_MEMORY.local.md`.

The second-metastore collaborator used for the demonstration (`partner_a`) was on AWS us-west-2. The tst collaborator workspace for Build 3 is a different us-west-2 workspace (see P4); whether it shares that metastore is not yet checked.

## Things that bite
* **Git folder notebooks:** after a pull, notebooks can be stored without an extension; resolve paths with `util/workspace_paths.resolve_notebook`, and check the real extension before writing a path in bundle YAML.
* **Tests in a Git folder:** pytest cannot write `__pycache__`; run with `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, or from a local copy.
* **Catalog quota:** `create_output_catalog` can fail on the metastore's 5,000-catalog quota; the SDK records `skipped_quota` and continues.
* **Runner-only output:** `overlap` writes to `cr_output_schema`, which only the runner reads. On two metastores the creator cannot read a partner-run result; only `cr_shared_output_schema` tables reach every collaborator.
* **No invitation step:** an invited collaborator's room appears in its metastore; there is nothing to accept. The kit README and the K01 preflight message say so (fixed 2026-12-21).
* **Kit notebook and variables:** the kit notebook loads the collaborator manifest without `--var` values; the partner output catalog name comes from the manifest's `room_name`. Use the literal manifests in `examples/demo_oq/live/`.
* **Shared copy-out target:** the integration cycle copies out to `<catalog>.study_results`, replacing `overlap_counts` (its lineage then points at a `crsdk_build_*` room). Re-copy from the demo room before showing it.
* **Run records need a `cleanrooms` schema:** every command writes under `/Volumes/<catalog>/cleanrooms/<room>/`; the SDK creates the per-room volume but not the schema, so a partner's catalog needs `CREATE SCHEMA IF NOT EXISTS <catalog>.cleanrooms` first.
* **Terminal use:** in a serverless shell `python -m venv` fails (no ensurepip); a plain `pip install <Git folder>` puts `cleanroomsdk` on the PATH, and auth comes from the environment. `cleanroomsdk evidence` took about 7 minutes on 2026-12-13.
* **`databricks` CLI in a shell:** in a notebook or Genie Code serverless shell it refuses non-interactive use ("only supported for interactive use from the web terminal"); the SDK and `cleanroomsdk` work there. The operator skill's `databricks current-user me` input step must use Genie Code's own CLI tool or ask the user.
* **Exit 40 is not always transient:** "Caller collaborator is not permitted to run this notebook" exits 40. It is a room rule; don't retry. `explain_exit.py` and both skills' exit-code tables say so (fixed 2026-12-21).
* **Collaborator manifests and `--catalog`:** `${catalog}` in a collaborator manifest is filled from `--catalog` (CLI and kit notebook alike).
* **Clean room privileges:** only creating a room needs `CREATE CLEAN ROOM` on the metastore. Updating an existing room (adding or removing assets and notebooks) needs room owner or `MODIFY CLEAN ROOM`; granting needs owner or `MANAGE`. A redeploy whose plan does not create the room does not need the metastore privilege.
* **`basic_clean_room` target rename (2026-12-28):** the old same-metastore collaborator target (its earlier name is in the 2026-12-28 sanitize session log) became `collab_same_metastore`, so its state path changed. Destroy or bind the old deployment's schema, job, dashboard and warehouse before deploying the new target, or the deploy fails on the existing schema or creates duplicates.
* **`--strict` validate on production targets:** `tst`/`prd` of `room_infra`, `room_ops` and `collaborator_kit` always warn about the `/Workspace/Shared` root path (run-as identity may not read it; writable by all users). A custom `root_path` swaps these for folder-permission warnings, so validate production and custom targets without `--strict`; `dev` passes `--strict`.
* **`room_ops_render` needs every manifest variable:** pass each `${var.*}` with `--var`, or it fails with `A01 unresolved variables`.
* **Platform default auto-approval rule:** every new room gets one; the SDK reports it as undeclared and never deletes it (D8).
* **Unbound notebook parameters:** `overlap` and `jar_greet` read `:min_cell_size`; a run without `--param min_cell_size=11` fails with `UNBOUND_SQL_PARAMETER`. The creator side shows only INTERNAL_ERROR ("Workload failed due to a user error"); the text is in the runner's own job run (`cleanroomsdk <room> <notebook>`). `jobs[]` defaults apply only when `run-notebook` gets the creator manifest, so partner runs must pass the parameter.
* **JAR analyses:** no Jobs task type (databricks-sdk 0.176.0), so they run from the room page only; their runs are not in `clean_room_events`; the manifest schema has no sha256 pin for them (P09 covers `jar_udfs` only). `cohort_stats` (`examples/demo_oq/jar_analysis`) writes to the shared output schema so the creator can read it.
* **JAR UDF syntax:** `ENVIRONMENT (java_dependencies = '[...]', environment_version = '4')`, lowercase. The clean-room docs example (`DEPENDENCIES`, `ENVIRONMENT_VERSION`) is rejected with `UNEXPECTED_ENVIRONMENT_SETTINGS` (tested 2026-12-14).
* **Unity Catalog skills:** no bundle resource; publish with the SDK (`ai_gateway.create_skill`, Files API upload, `finalize_skill`). The serverless default databricks-sdk lacked `w.ai_gateway` on 2026-12-13. Genie Code reads UC skills only after each user switches them on (Customizations > Skills; no API). A plain `DROP SCHEMA` on a skills-only schema deletes its skills (2026-12-22).

## Open items (2026-12-28)
* Demo call 2026-12-14 went well; the JAR part was skipped. `jar_greet`'s cross-metastore failures were the unbound `min_cell_size`, found from the partner's job run; a re-run with the parameter is not done yet (run ids in `PROJECT_MEMORY.local.md`).
* Partner steps 6 and 8 ran on a second metastore on 2026-12-13 (partner tester, Genie Code): all matched; `overlap` SUCCESS.
* `cohort_stats` JAR analysis (on `main` since PR #9): built and checked offline, JAR seeded into `<catalog>.study.jars`; not yet run in a room (needs a click on Run by `partner_a`). Existing demo rooms plan 1 action (add it) with the new manifest.
* GENIE_LIVE_SCRIPT's creator requests have not been run end to end with `cleanroom-operator` registered; the partner requests ran with `cleanroom-collaborator` on 2026-12-13.
* Re-copy `<catalog>.study_results.overlap_counts` from the demo room before showing it (data step, not done).
* Open branch: `mg-genie-project-memory-refresh` (this refresh, the D13-D19 decisions and the customer-neutral sanitize, [docs/sessions/2026-12-28_customer-neutral-sanitize.md](docs/sessions/2026-12-28_customer-neutral-sanitize.md); and the bundle deploy READMEs, [docs/sessions/2026-12-29_bundle-deploy-readmes.md](docs/sessions/2026-12-29_bundle-deploy-readmes.md); pushed 2026-12-29, PR to open). Old copies of renamed files deleted and the setup notebook moved to `setup/dev_setup.py`; 547 tests pass. PRs #4-#11 are merged. The Git folder still has four merged local branches (`mg-genie-build-3-plans`, `mg-genie-demo-oq-creator-runner`, `mg-genie-jar-analysis-demo`, `mg-genie-plan-summary-cli-json`) to delete by hand with `git branch -d`.
* Build 3 decisions D13-D19 confirmed 2026-12-28. Still to check in P3: Genie One can start a job (D14 channel A; else D14 is reopened) and a second user can switch on and load a UC skill (D17).
* Genie One code sandbox (2026-12-20): runs Python 3.12 and shell; workspace auth, package install, `jobs.run_now` and volume access from it are not yet verified (Build 3 question).
* Second metastore for tst (2026-12-21): a second us-west-2 workspace (expires 2027-01-20), repo at the same Git folder path. CREATE CLEAN ROOM on the user on both metastores **expired 2026-12-26**: re-request it before any P4 run. tst on the dev workspace runs as the user. The us-west-2 values (metastore, workspace ID, catalog) are not yet verified: run `setup/verify_second_metastore` there. Verify-first list, proposed tst targets and run order: [docs/plans/P4_tst_second_metastore.md](docs/plans/P4_tst_second_metastore.md).
* Build 3 start: retarget the build job and `waves.json` from the deleted `mg-clean-rooms-sdk-build` branch.
