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
