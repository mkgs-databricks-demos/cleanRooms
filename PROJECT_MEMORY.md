# Project memory: cleanRooms / Clean Rooms SDK

Shared context for people and agents working in this repo. Keep it short and factual; update it when a fact changes. Last updated 2026-12-28.

## What this is
* `cleanroomsdk`: declarative, deterministic deployment of Databricks Clean Rooms from one `cleanroom.yml` (validate, preflight, plan, approve, apply, verify, evidence, status, copy-out, run-notebook, collaborator kit). The runtime contains no agent calls.
* Builds 1 and 2 are merged to `main` (PR #6, merge commit `e139259`); the live-demo scripts and skills followed in PR #7. On 2026-12-28 PRs #8 (`plan_summary.py` fix), #9 (`cohort_stats` JAR analysis, stale-text fixes, P4) and #10 (Build 3 plans) were merged, then #11 (`clean-rooms-overview.html`, `main` = `04b0ac1`). Build 3 (Unity Catalog skills library installed with the SDK; tst on two metastores) is planned in [docs/plans/INDEX.md](docs/plans/INDEX.md): plans 31-38, prerequisites P3 (Genie One skills spike) and P4 (tst on a second metastore), design L200-G; decisions D13-D19 confirmed 2026-12-28 (summary in the plans index).
* Owner: Matthew Giglia (Field Engineering).
* Genie Code skills in `skills/` ([skills/README.md](skills/README.md)): `cleanroom-operator` (creator), `cleanroom-collaborator` (partner, draft of Build 3 plan 37), `cleanroomsdk-builder` (build waves only). Register the parent `skills/` folder in Genie Code (Customizations > Skills > New > Add from workspace folder) and keep only your side's skill on: the operator skill only explains partner commands. Build 3 replaces the operator and collaborator workspace skills with published UC skills of the same names (D17, D18).

## Conventions
* Never commit to `main`; feature branches `<initials>-genie-<short-description>`, merged by PR.
* No customer or attendee names, protocol titles or row text in repo files; cite OQ steps as "OQ 2.4".
* Approvals are human (D1): run 2 of the deployment job is triggered by an approver; with separation of duties the planner cannot approve. No tool or skill approves on anyone's behalf.
* Rooms named `crsdk_demo_*` are demonstration rooms: never deleted by the integration sweep, and deleted only with the owner's explicit approval. Test rooms are `crsdk_build_*`, `crsdk_spike_*`, `crsdk_probe_*`.
* Session logs: `docs/sessions/YYYY-MM-DD_short-description.md`. Plans: `docs/plans/INDEX.md` and `waves.json` (Genie Build Waves format).

## Environment (FEVM dev)
| Item | Value |
|---|---|
| Workspace | `fevm-hls-fde`, workspace id `7474657291520070` |
| Metastore | `aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d` |
| Catalog | `hls_fde_dev` (schemas `cleanrooms`, `study`, `study_results`) |
| State volumes | `/Volumes/hls_fde_dev/cleanrooms/` (per-room `runs/`, `plans/`, `kits/`, `evidence/`) |
| SQL warehouse (evidence) | `24087b85239cacac` |
| Deployment job `cleanroomsdk_deploy` | `629657313816355` |
| Integration job `cleanroomsdk_integration_dev` | `542340254433780` |
| Build Waves jobs | build `728432313155127`, setup `1072157802209498`, smoke `71878338718830` |

## Demonstration rooms (all ACTIVE on 2026-12-13)
| Room | Notes |
|---|---|
| `crsdk_demo_20261213` | Primary same-metastore room (CLI); partner side `crsdk_demo_20261213_partner_a` |
| `crsdk_demo_20261212_spare` | Spare (deployment job run `44935782482713`); its partner side has no assets or runs |
| `crsdk_demo_20261213_twoparty` | Two metastores; partner had not added `reference_features` |
| `crsdk_demo_20261213_live` | Rehearsal for the live script; created 2026-12-13 by the CLI (plan `2026-12-13T21-48-58Z_889588`, apply run `20261213T214946Z-29616e`); inputs in `runs/creation_inputs.json` |
| `crsdk_demo_20261214_live` | Planned: created live on the call, from terminal commands ([docs/demo/LIVE_SCRIPT.md](docs/demo/LIVE_SCRIPT.md)) or Genie Code requests ([docs/demo/GENIE_LIVE_SCRIPT.md](docs/demo/GENIE_LIVE_SCRIPT.md)) |

The 2026-12-13/14 second-metastore collaborator (Anna, `partner_a`) is on AWS us-west-2 (metastore `aws:us-west-2:616f89c2-6a5b-4106-9253-2e6f81df10e4`, workspace `7474660691333835`). The tst collaborator workspace for Build 3 is a different one (`mkgs-cleanrooms-uswest`, see P4); whether it shares that metastore is not yet checked.

## Things that bite
* **Git folder notebooks:** after a pull, notebooks can be stored without an extension; resolve paths with `util/workspace_paths.resolve_notebook`, and check the real extension before writing a path in bundle YAML.
* **Tests in a Git folder:** pytest cannot write `__pycache__`; run with `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`, or from a local copy.
* **Catalog quota:** `create_output_catalog` can fail on the FEVM 5,000-catalog quota; the SDK records `skipped_quota` and continues.
* **Runner-only output:** `overlap` writes to `cr_output_schema`, which only the runner reads. On two metastores the creator cannot read a partner-run result; only `cr_shared_output_schema` tables reach every collaborator.
* **No invitation step:** an invited collaborator's room appears in its metastore; there is nothing to accept. The kit README and the K01 preflight message say so (fixed 2026-12-21).
* **Kit notebook and variables:** the kit notebook loads the collaborator manifest without `--var` values; the partner output catalog name comes from the manifest's `room_name`. Use the literal manifests in `examples/demo_oq/live/`.
* **Shared copy-out target:** the integration cycle copies out to `hls_fde_dev.study_results`, replacing `overlap_counts` (on 2026-12-13 its lineage pointed at `crsdk_build_239140979092710`). Re-copy from the demo room before showing it.
* **Run records need a `cleanrooms` schema:** every command writes under `/Volumes/<catalog>/cleanrooms/<room>/`; the SDK creates the per-room volume but not the schema, so a partner's catalog needs `CREATE SCHEMA IF NOT EXISTS <catalog>.cleanrooms` first.
* **Terminal use:** in a serverless shell `python -m venv` fails (no ensurepip); a plain `pip install <Git folder>` puts `cleanroomsdk` on the PATH, and auth comes from the environment. `cleanroomsdk evidence` took about 7 minutes on 2026-12-13.
* **`databricks` CLI in a shell:** in a notebook or Genie Code serverless shell it refuses non-interactive use ("only supported for interactive use from the web terminal"); the SDK and `cleanroomsdk` work there. The operator skill's `databricks current-user me` input step must use Genie Code's own CLI tool or ask the user.
* **Exit 40 is not always transient:** "Caller collaborator is not permitted to run this notebook" exits 40. It is a room rule; don't retry. `explain_exit.py` and both skills' exit-code tables say so (fixed 2026-12-21).
* **Collaborator manifests and `--catalog`:** `${catalog}` in a collaborator manifest is filled from `--catalog` (CLI and kit notebook alike).
* **Platform default auto-approval rule:** every new room gets one; the SDK reports it as undeclared and never deletes it (D8).
* **Unbound notebook parameters:** `overlap` and `jar_greet` read `:min_cell_size`; a run without `--param min_cell_size=11` fails with `UNBOUND_SQL_PARAMETER`. The creator side shows only INTERNAL_ERROR ("Workload failed due to a user error"); the text is in the runner's own job run (`cleanroomsdk <room> <notebook>`). `jobs[]` defaults apply only when `run-notebook` gets the creator manifest, so partner runs must pass the parameter.
* **JAR analyses:** no Jobs task type (databricks-sdk 0.176.0), so they run from the room page only; their runs are not in `clean_room_events`; the manifest schema has no sha256 pin for them (P09 covers `jar_udfs` only). `cohort_stats` (`examples/demo_oq/jar_analysis`) writes to the shared output schema so the creator can read it.
* **JAR UDF syntax:** `ENVIRONMENT (java_dependencies = '[...]', environment_version = '4')`, lowercase. The clean-room docs example (`DEPENDENCIES`, `ENVIRONMENT_VERSION`) is rejected with `UNEXPECTED_ENVIRONMENT_SETTINGS` (tested 2026-12-14).
* **Unity Catalog skills:** no bundle resource; publish with the SDK (`ai_gateway.create_skill`, Files API upload, `finalize_skill`). The serverless default databricks-sdk lacked `w.ai_gateway` on 2026-12-13. Genie Code reads UC skills only after each user switches them on (Customizations > Skills; no API). A plain `DROP SCHEMA` on a skills-only schema deletes its skills (2026-12-22).

## Open items (2026-12-28)
* Demo call 2026-12-14 9:00 ET went well; the JAR part was skipped. `jar_greet`'s cross-metastore failures (task run `844503844731861`; runs `850329365425541`, `670998167197072`) were the unbound `min_cell_size`, found from Anna's job run; a re-run with the parameter is not done yet.
* Partner steps 6 and 8 ran on a second metastore on 2026-12-13 (Anna, Genie Code): all matched; `overlap` SUCCESS.
* `cohort_stats` JAR analysis (on `main` since PR #9): built and checked offline, JAR seeded into `hls_fde_dev.study.jars`; not yet run in a room (needs a click on Run by `partner_a`). Existing demo rooms plan 1 action (add it) with the new manifest.
* GENIE_LIVE_SCRIPT's creator requests have not been run end to end with `cleanroom-operator` registered; the partner requests ran with `cleanroom-collaborator` on 2026-12-13.
* Re-copy `hls_fde_dev.study_results.overlap_counts` from the demo room before showing it (data step, not done).
* Open branch: `mg-genie-project-memory-refresh` (this refresh and the D13-D19 decisions; PR not yet opened). PRs #4-#11 are merged. The Git folder still has four merged local branches (`mg-genie-build-3-plans`, `mg-genie-demo-oq-creator-runner`, `mg-genie-jar-analysis-demo`, `mg-genie-plan-summary-cli-json`) to delete by hand with `git branch -d`.
* Build 3 decisions D13-D19 confirmed 2026-12-28. Still to check in P3: Genie One can start a job (D14 channel A; else D14 is reopened) and a second user can switch on and load a UC skill (D17).
* Genie One code sandbox (2026-12-20): runs Python 3.12 and shell; workspace auth, package install, `jobs.run_now` and volume access from it are not yet verified (Build 3 question).
* Second metastore for tst (2026-12-21): `mkgs-cleanrooms-uswest` (us-west-2, expires 2027-01-20), repo at the same Git folder path. CREATE CLEAN ROOM on the user on both metastores **expired 2026-12-26**: re-request it before any P4 run. FEVM tst runs as the user. The us-west-2 values (metastore, workspace ID, catalog) are not yet verified: run `setup/verify_second_metastore` there. Verify-first list, proposed tst targets and run order: [docs/plans/P4_tst_second_metastore.md](docs/plans/P4_tst_second_metastore.md).
* Build 3 start: retarget the build job and `waves.json` from the deleted `mg-clean-rooms-sdk-build` branch.
