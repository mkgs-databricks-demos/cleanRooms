# Build Plan Index — Clean Rooms SDK, Build 1

**Matthew Giglia | Field Engineering** · 2026-12-07, replanned 2026-12-09 (decisions D1–D7) · Framework: `mbp/genie-build-waves` (git mode) · Manifest: [`waves.json`](waves.json) · Vars: [`build-waves.vars.json`](build-waves.vars.json)

## Overview
Build 1 delivers the deterministic `cleanroomsdk` wheel (validate, preflight, plan, approve, apply, verify, evidence, status, copy-out, run-notebook, collaborator), manifest schema 1.2 (principals, no groups), Bundle 1 (schema, volumes, deployment job, integration job), Bundle 2 `room_ops`, the collaborator kit (bundle and notebook mode) and the `cleanroom-operator` skill. A converge wave proves it on FEVM dev with the D5 cycle on a same-metastore room from `examples/two_party_approval`. Build Waves author the code; the SDK runtime contains no Genie or agent calls (L100 §5.3). Build 2 and Build 3 are appended later as new waves in this manifest.

Branch: `mg-clean-rooms-sdk-build`. Target: `dev` only. 16 sessions in 6 waves.

### Wave 1-0: Foundation: tests, CI and manifest schema 1.2

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 01 | Repo bootstrap, CI and contract test | edit | — | [01_repo_bootstrap_ci_and_contract_test.md](01_repo_bootstrap_ci_and_contract_test.md) |
| 11 | Manifest schema 1.2: principals, approvers and outputs | edit | — | [11_manifest_schema_1_2_principals_and_outputs.md](11_manifest_schema_1_2_principals_and_outputs.md) |

### Wave 1-1: Core modules in parallel

Manual prerequisites: **P1** FEVM dev setup ([plan](P1_fevm_dev_setup.md))

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 02 | Run context, hashing and live snapshot | edit | 01 | [02_run_context_hashing_and_live_snapshot.md](02_run_context_hashing_and_live_snapshot.md) |
| 03 | Preflight checks P01–P09 | edit | 01, 11 | [03_preflight_checks_p01_p09.md](03_preflight_checks_p01_p09.md) |
| 04 | Approval gate | edit | 01, 11 | [04_approval_gate.md](04_approval_gate.md) |
| 05 | Desired-state builders | edit | 01, 11 | [05_desired_state_builders.md](05_desired_state_builders.md) |

### Wave 1-2: Plan engine and copy-out

Manual prerequisites: **P2** S2 SDK spike run on FEVM (W00) ([plan](P2_sdk_spike.md))

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 06 | Diff and deterministic plan | edit | 02, 05 | [06_diff_and_deterministic_plan.md](06_diff_and_deterministic_plan.md) |
| 14 | Copy-out and the room operations bundle | edit | 02, 03, 05 | [14_copy_out_and_room_ops_bundle.md](14_copy_out_and_room_ops_bundle.md) |

### Wave 1-3: Apply executor and evidence

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 07 | Apply executor | edit | 04, 06 | [07_apply_executor.md](07_apply_executor.md) |
| 13 | Evidence pack and collaborator status board | edit | 02, 04, 06 | [13_evidence_pack_and_status_board.md](13_evidence_pack_and_status_board.md) |

### Wave 1-4: CLI, Bundle 1, collaborator kit, verify and operator skill

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 08 | CLI wiring for all Build 1 commands | edit | 03, 04, 06, 07, 13, 14 | [08_cli_wiring_for_preflight_plan_approve_ap.md](08_cli_wiring_for_preflight_plan_approve_ap.md) |
| 09 | Bundle 1: room infrastructure, jobs and the dev integration cycle | edit | 07, 13, 14 | [09_bundle_1_room_infrastructure_and_deploym.md](09_bundle_1_room_infrastructure_and_deploym.md) |
| 12 | Collaborator kit (bundle and notebook mode) | edit | 05, 07, 11 | [12_collaborator_kit.md](12_collaborator_kit.md) |
| 15 | Verify suite (V01–V09) | edit | 07, 14 | [15_verify_suite.md](15_verify_suite.md) |
| 16 | `cleanroom-operator` Genie skill | edit | 07, 13, 14 | [16_cleanroom_operator_skill.md](16_cleanroom_operator_skill.md) |

### Wave 1-5: Converge on dev

One converge session on runtime target `integration_dev` (max 5 attempts, 180 minutes).

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 10 | Converge: deploy Bundle 1 to dev and run the integration cycle | converge | 08, 09, 12, 15, 16 | [10_converge_deploy_bundle_1_to_dev_and_run_.md](10_converge_deploy_bundle_1_to_dev_and_run_.md) |

## Decisions (confirmed by the owner 2026-12-09)
| # | Decision | Confirmed |
|---|---|---|
| D1 | Approval flow | Two runs of one job definition. Run 1 writes the plan and stops at `approval_gate` (exit 30). **Run 2 takes the job parameter `approved_plan_sha256`**: the triggering principal is the approver (must be in `approval.approvers`, and not the planner when `separation_of_duties` is on); the gate then writes `approval.json` itself as evidence. `cleanroomsdk approve` stays as the offline alternative (writes `approval.json` that run 2 reads). Dev policy (`required: false`) skips the gate. |
| D2 | Collaborator kit | **In Build 1.** Bundle mode and notebook mode. Kit generator + `collaborator preflight / plan / apply / review`, both delivery modes. Wave 1-5 runs notebook mode for real on the self-invited partner side (same metastore); bundle mode gets `bundle validate` only; two-metastore test stays in tst. Build 1 also takes **`verify`, `evidence` (with the collaborator status board), `copy-out` and the `cleanroom-operator` skill** (previously Build 2). |
| D3 | Principals | **No groups in Build 1.** The manifest lists users and service principals per role (owners, approvers, runners, reviewers, browsers); grants target those principals directly. Schema change: `approval.approvers` list and an owners list replacing `owner_group`. |
| D4 | Catalog and output | A `catalog` bundle variable; FEVM dev uses **`hls_fde_dev`** (schemas `cleanrooms`, `study`); other environments `<business_function>_<env>`. `output_catalog` stays a real catalog name (default `<room>_output`, created right after the room via `create_output_catalog`); `copy_outputs_to` is a `catalog.schema` the SDK reads the output tables into. **Probe 2026-12-09:** on FEVM `create_output_catalog` fails with "estimated count: 5000, limit: 5000". So on that error the integration cycle records copy-out as `skipped (catalog quota)`, not failed, and continues. |
| D5 | Build 1 done | One wave 1-5 integration run on dev passes all of: (1) preflight, plan, gate (dev policy), apply creates the room; (2) re-plan is a no-op; (3) kit generated, notebook mode runs on the partner side (grants + one partner asset) and `collaborator review` approves the notebook; (4) `verify` passes its dev subset (V01, V02, V06, V08, V09 run; V03/V07 need a real second party and are `not_applicable` on dev; V04/V05 need the output catalog and may be `skipped (catalog quota)`); (5) the example notebook runs; (6) copy-out passes or is skipped on the catalog quota; (7) `evidence` writes the bundle and the status board shows partner_self joined with assets contributed; (8) the room is deleted in `finally`. Plus offline checks: the `cleanroom-operator` skill loads and lists its commands; bundle-mode kit passes `bundle validate`. |
| D6 | Integration rooms | `crsdk_build_<run>` names, deleted in `finally`, dev only. The integration job first sweeps rooms owned by the run-as user named `crsdk_build_*`, `crsdk_spike_*` or `crsdk_probe_*` and older than 6 hours. |
| D7 | Run-as identity | `run_as` is a **bundle variable**: dev = the deploying user (has CREATE CLEAN ROOM; FEVM grants metastore privileges to users only); tst/prd = a service principal application ID with **no default** (the customer's metastore admin grants CREATE CLEAN ROOM). Demo separation of duties: the `prd` policy rejects a self-approval. |
| D8 | Undeclared auto-approval rules (owner, 2026-12-09, from run 118816615249171) | The diff **ignores** auto-approval rules that exist on the live room but are not declared in the manifest (for example the `partner_a -> creator` rule seen after the same-metastore self-invite, likely platform-created). The plan never proposes deleting them; it lists them as an `unmanaged_auto_approval_rule` warning in `plan.md`/`plan.json`, and the evidence pack records them. They do not count against the no-op re-plan. Rules declared in the manifest are still created, updated and (with `allow_destructive`) deleted as before. |

**Replanned 2026-12-09:** sessions 11–16 added (schema 1.2, kit, evidence + status, copy-out + room_ops, verify, operator skill); plans 01, 03, 04, 05, 07, 08, 09, 10 updated for D1–D7; the kit moved from 07 to 12. D5 step 4 reads "verify" as the L200-E negative-test suite (dev subset), not a drift check.

## Shared Files
| File | Owner | Others |
|---|---|---|
| `src/cleanroomsdk/cli.py` | Session 08 | 12, 13, 14, 15 expose `register(subparsers)` in their own `*/cli.py`; 08 calls them |
| `src/cleanroomsdk/util/**` | Session 02 | 07, 13, 14 use retry, volumes/`FileStore` |
| `src/cleanroomsdk/manifest/{schema/**,model.py,loader.py,rules.py}` | Session 11 | 03, 04, 05, 12, 14 import; nobody else edits |
| `src/cleanroomsdk/assets.py`, `governance.py`, `room/apply.py` | Session 07 | 12 and 15 reuse the exported helpers |
| `examples/**` | Session 11 | 10 may fix during converge |
| `tests/golden/**` | Session 06 (plans) | 13 owns `tests/golden/evidence_summary.md` (later wave) |
| `src/cleanroomsdk/errors.py` | Already committed | Everyone imports, nobody edits in Build 1 |
| `pyproject.toml`, `.gitignore` | Session 01 | — |

## Cross-Session Dependencies
- 05 → 06: `build_clean_room`, `build_assets`, `build_rules`, `build_grant_changes`, asset rank.
- 02 → 06/07: `LiveSnapshot`, `sha256_of`, `RunContext`, `util/retry.retry`.
- 04 → 07/08: `ApprovalProvider.check(...) -> GateResult`.
- 06 → 07/08: `Plan` (to_json, to_markdown, plan_sha256, actions).
- 07 → 09: executor entry point used by the job's wheel tasks.
- 11 → 03/04/05/12/14: `ResolvedManifest.owners/owner/approvers/output_catalog`, `principals_by_role()`, collaborator manifest loader.
- 07 → 12/15: `apply_plan` (room name taken from the plan), `assets.add_asset/remove_asset/wait_active`, `governance.apply_grants`, `skipped_quota` output-catalog status.
- 14 → 15/09: `runs.notebook.run_notebook`, `runs.copy_out.copy_out` (quota skip = exit 0).
- 13 → 09/16: `evidence`, `status --json` (status board).
- **CLI contract:** commands `validate, preflight, plan, approve, apply, verify, evidence, status, copy-out, run-notebook, collaborator`; each non-08 group registers via `register(subparsers)` and returns `int` exit codes (plan 08).

## Owner-only steps (never session work)
Grants outside a session's own runtime target (P1), creating the tst/prd run-as service principal and its CREATE CLEAN ROOM grant (D7), `bundle destroy`, and deleting leftover rooms that the D6 sweep does not cover.

---

# Build 2

**Decisions:** D9: the customer OQ demonstration prep is wave 2-0, run interactively because it depends on live colleague actions, Sunday timing and confidentiality rules. D10: no customer or attendee names, protocol title or row text in any repo file; cite steps as "OQ 2.4". D11: research recommendations R1, R2, R3, R6 and R7 in Build 2; R4 and R5 with the tst work. D12: a second principal acts as approver (D1 run 2) and for the negative OQ steps.

Branch: Build 2 waves 2-1 to 2-4 run on the manifest `branch` (`mg-clean-rooms-sdk-build`) unless the owner changes it; wave 2-0 work is on `mg-genie-demo-prep`. 6 sessions in 3 runnable waves (2-1, 2-2, 2-4), plus wave 2-0; Build 1 waves are marked `archived` in `waves.json`.

### Wave 2-0: Customer OQ demonstration prep (interactive, done 2026-12-11/12; not in `waves.json`)

Record: [`docs/sessions/2026-12-12_demo-prep.md`](../sessions/2026-12-12_demo-prep.md), [`docs/demo/RUNBOOK.md`](../demo/RUNBOOK.md), [`docs/demo/coverage_matrix.md`](../demo/coverage_matrix.md). `examples/demo_oq`; primary room `crsdk_demo_20261213` (CLI), spare `crsdk_demo_20261212_spare` (deploy job run 44935782482713). Fixed: notebook path resolution (integration run 607660143682978 passed after the fix), deploy-task exit handling and share_assets, evidence run-id matching.

### Wave 2-1: Held-over items, default rules and schema 1.3

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 21 | Held-over example notebook and integration-cycle evidence | edit | — | [21_held_over_examples_and_cycle_evidence.md](21_held_over_examples_and_cycle_evidence.md) |
| 22 | study_results provisioning and platform default auto-approval rules | edit | — | [22_study_results_and_platform_default_rules.md](22_study_results_and_platform_default_rules.md) |
| 23 | Manifest schema 1.3 with data residency and an approved-region catalogue | edit | — | [23_manifest_schema_1_3_data_residency.md](23_manifest_schema_1_3_data_residency.md) |

### Wave 2-2: Residency checks and evidence

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 24 | Residency preflight checks | edit | 23 | [24_residency_preflight_checks.md](24_residency_preflight_checks.md) |
| 25 | Residency evidence | edit | 23 | [25_residency_evidence_and_coverage.md](25_residency_evidence_and_coverage.md) |

### Wave 2-3: tst on two metastores (deferred to Build 3; not in `waves.json`)

Deferred 2026-12-12 (owner decision): Build 2 runs waves 2-1, 2-2 and 2-4 without the second collaborator. Plan 26 is kept for Build 3. Manual prerequisites: a second metastore and workspace; the tst run-as service principal and a separate approver.

**Second metastore available 2026-12-21:** manual prerequisite **P4** ([plan](P4_tst_second_metastore.md)). Collaborator workspace `mkgs-cleanrooms-uswest` (https://fevm-mkgs-cleanrooms-uswest.cloud.databricks.com, FEVM AWS Stable Serverless, us-west-2, expires 2027-01-20), repo Git folder at `/Workspace/Users/matthew.giglia@databricks.com/cleanRooms` (same path as in `fevm-hls-fde`). CREATE CLEAN ROOM is active on the user on both metastores (us-east-1 and us-west-2) **until 2026-12-26**, then must be re-requested. FEVM grants it to users only, so tst runs as the user, not a service principal (D7; proposed D20 in P4). There is still no separate approver principal.

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 26 | tst on two metastores, live approval and compliance checks | converge | 21, 22, 24, 25 | [26_tst_two_metastore_and_live_approval.md](26_tst_two_metastore_and_live_approval.md) |

### Wave 2-4: Converge Build 2

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 27 | Converge Build 2 on dev (and tst when wave 2-3 ran) | converge | 21, 22, 23, 24, 25 | [27_converge_dev_and_tst.md](27_converge_dev_and_tst.md) |

---

# Build 3

**Goal:** installing the SDK also installs its skills into a Unity Catalog skills library in a catalog and schema the installer chooses, so people with the right privileges can use the SDK from Genie One, including on the OQ demonstration rooms. Plus the tst two-metastore work deferred from Build 2. Design: [L200-G Unity Catalog skills library](../design/L200-G_uc_skills_library.md).

**Status:** planned 2026-12-13, not started. Build 2 merged to `main` (PR #6, e139259); Build 3 plans merged in PR #10.

**Decisions (confirmed by the owner 2026-12-28; details in L200-G):** D13 no skill approves or triggers run 2; D14 channel A (jobs) for actions, channel B (sandbox) only for `validate` and read-only commands, the ops task checks the user's room role, P3 confirms; D15 skills catalog and schema are required variables (dev `hls_fde_dev.cleanroomsdk_skills`), a bundle-created schema has `prevent_destroy`; D16 the deploy identity owns the skills, optional `skills_managers` get `MANAGE`; D17 Genie Code uses the UC skills, workspace copy optional (`skills_workspace_copy`, default off); D18 `cleanroom-*` names, the old workspace `skills/cleanroom-operator` and `skills/cleanroom-collaborator` are removed in sessions 36 and 37; D19 skills stop before actions on a wheel version mismatch and warn on read-only questions.

## Before the build (owner)
1. **Branch:** create a new feature branch (for example `mg-clean-rooms-sdk-build-3`) from `main`. The build job and `waves.json` still point at the deleted `mg-clean-rooms-sdk-build`; retarget as in the genie-build-waves README "Retarget after merge".
2. **`waves.json`:** archive waves 2-1, 2-2 and 2-4; add waves 3-1 to 3-5 below with their `owned_paths`; add the session 38 owner authorizations (listed in plan 38); then re-run the setup job (authorizations are rendered at setup).
3. **Previews:** account "Enhanced Unity AI Gateway" and workspace "Unity Gateway skills in Genie".
4. **P3 spike** ([plan](P3_genie_one_skills_spike.md)) before wave 3-2.
5. **Skills library schema** (if not created by the bundle) with managed storage, and the reader principal or group for `skills_readers`.
6. **tst prerequisites** for wave 3-4 (plan 26): a second metastore and workspace, the tst run-as service principal with CREATE CLEAN ROOM, a separate approver.
7. **Protected resources:** the three `crsdk_demo_*` rooms stay off-limits to every session (as in plan 27).

### Wave 3-1: Foundations (parallel)

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 31 | Room registry and recorded inputs | edit | — | [31_room_registry.md](31_room_registry.md) |
| 32 | Evidence and status as governed tables | edit | — | [32_evidence_and_status_tables.md](32_evidence_and_status_tables.md) |
| 33 | Skills source tree and renderer | edit | — | [33_skills_source_tree_and_renderer.md](33_skills_source_tree_and_renderer.md) |

### Wave 3-2: Publisher and skills

Manual prerequisite: **P3** Genie One and UC skills spike ([plan](P3_genie_one_skills_spike.md)) for sessions 36 and 37.

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 34 | `cleanroomsdk skills publish` | edit | 33 | [34_skills_publish_cli.md](34_skills_publish_cli.md) |
| 36 | `cleanroom-author` and `cleanroom-operator` skills, and the ops job | edit | 31, 32, 33 | [36_author_and_operator_skills.md](36_author_and_operator_skills.md) |
| 37 | `cleanroom-runner`, `cleanroom-auditor` and `cleanroom-collaborator` skills | edit | 31, 32, 33 | [37_runner_auditor_collaborator_skills.md](37_runner_auditor_collaborator_skills.md) |

### Wave 3-3: Install skills with the SDK

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 35 | Install skills with the SDK (Bundle 1) | edit | 32, 34, 36 | [35_bundle_skills_install.md](35_bundle_skills_install.md) |

### Wave 3-4: tst on two metastores (gated; carried over from Build 2 wave 2-3)

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 26 | tst on two metastores, live approval and compliance checks | converge | 21, 22, 24, 25 | [26_tst_two_metastore_and_live_approval.md](26_tst_two_metastore_and_live_approval.md) |

Runs only when the tst prerequisites are ready; otherwise wave 3-5 runs without it.

### Wave 3-5: Converge Build 3

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 38 | Converge Build 3 on dev (skills installed with the SDK) | converge | 31–37 | [38_converge_build_3.md](38_converge_build_3.md) |

## Shared files (Build 3)
| File | Owner | Others |
|---|---|---|
| `src/cleanroomsdk/cli.py` | Session 31 (adds the `rooms` and `skills` register calls) | 33 and 34 put their commands in `src/cleanroomsdk/skills/cli.py` |
| `src/cleanroomsdk/skills/cli.py` | Session 33 (render) | 34 extends it in wave 3-2 (publish, list, verify, unpublish) |
| `bundles/room_infra/resources/storage.yml` | Session 32 (evidence schema) | — |
| `bundles/room_infra/databricks.yml` | Session 35 | 32 may add `evidence_schema`; 36 adds the ops job in its own resource file |
| `skills/templates/**` | 33 (tree and operator port) | 36, 37 own their skill folders |

## Carry-over and backlog (not sessions yet)
* **Spare demo room:** its partner side has no `reference_features` and no runs (status check 2026-12-13), so it is not a full fallback. Owner decision.
* **`jar_greet` across metastores:** failed in the two-party room (task run 844503844731861) but passes in the same-metastore primary room; needs the error text from the partner side. Feeds plan 26.
* **OQ coverage matrix:** evidence coverage was 6/12 rows at Build 2; update after wave 3-4.
* **Genie Build Waves framework lessons:** authorizations for jobs that are not a session's runtime target; protected resources; owned-path gaps; in-place tests with ignored caches (proposals in `mbp/genie-build-waves/docs/plans/2026-12-13_build-efficiency-proposals.md`).
* **Local branches:** `mg-clean-rooms-sdk-build` and `mg-genie-demo-prep` are merged and can be deleted from the Git folder.
