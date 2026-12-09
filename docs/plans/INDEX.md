# Build Plan Index — Clean Rooms SDK, Build 1

**Matthew Giglia | Field Engineering** · 2026-12-07 · Framework: `mbp/genie-build-waves` (git mode) · Manifest: [`waves.json`](waves.json) · Vars: [`build-waves.vars.json`](build-waves.vars.json)

## Overview
Build 1 delivers the deterministic `cleanroomsdk` wheel (validate, preflight, plan, approve, apply) and Bundle 1 (schemas, volumes, deployment job, integration job), proven on FEVM dev by a converge wave that creates a same-metastore room from `examples/two_party_approval`, re-runs as a no-op, and deletes it. Build Waves author the code; the SDK runtime contains no Genie or agent calls (L100 §5.3). Build 2 and Build 3 are appended later as new waves in this manifest.

Branch: `mg-clean-rooms-sdk-build` (create from `mg-clean-rooms-sdk-docs`). Target: `dev` only.

### Wave 1-0: Foundation: tests and CI

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 01 | Repo bootstrap, CI and contract test | edit | — | [01_repo_bootstrap_ci_and_contract_test.md](01_repo_bootstrap_ci_and_contract_test.md) |

### Wave 1-1: Core modules in parallel

Manual prerequisites: **P1** FEVM dev setup ([plan](P1_fevm_dev_setup.md))

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 02 | Run context, hashing and live snapshot | edit | 01 | [02_run_context_hashing_and_live_snapshot.md](02_run_context_hashing_and_live_snapshot.md) |
| 03 | Preflight checks P01–P09 | edit | 01 | [03_preflight_checks_p01_p09.md](03_preflight_checks_p01_p09.md) |
| 04 | Approval gate | edit | 01 | [04_approval_gate.md](04_approval_gate.md) |
| 05 | Desired-state builders | edit | 01 | [05_desired_state_builders.md](05_desired_state_builders.md) |

### Wave 1-2: Plan engine

Manual prerequisites: **P2** S2 SDK spike run on FEVM (W00) ([plan](P2_sdk_spike.md))

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 06 | Diff and deterministic plan | edit | 02, 05 | [06_diff_and_deterministic_plan.md](06_diff_and_deterministic_plan.md) |

### Wave 1-3: Apply executor

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 07 | Apply executor | edit | 04, 06 | [07_apply_executor.md](07_apply_executor.md) |

### Wave 1-4: CLI and Bundle 1

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 08 | CLI wiring for preflight, plan, approve, apply | edit | 03, 04, 06, 07 | [08_cli_wiring_for_preflight_plan_approve_ap.md](08_cli_wiring_for_preflight_plan_approve_ap.md) |
| 09 | Bundle 1: room infrastructure and deployment job | edit | 07 | [09_bundle_1_room_infrastructure_and_deploym.md](09_bundle_1_room_infrastructure_and_deploym.md) |

### Wave 1-5: Converge on dev

| Session | Title | Mode | Depends On | Plan |
|---|---|---|---|---|
| 10 | Converge: deploy Bundle 1 to dev and run the integration cycle | converge | 08, 09 | [10_converge_deploy_bundle_1_to_dev_and_run_.md](10_converge_deploy_bundle_1_to_dev_and_run_.md) |

## Decisions (confirmed by the owner 2026-12-09)
| # | Decision | Confirmed |
|---|---|---|
| D1 | Approval flow | Two runs of one job definition. Run 1 writes the plan and stops at `approval_gate` (exit 30). **Run 2 takes the job parameter `approved_plan_sha256`**: the triggering principal is the approver (must be in `approval.approvers`, and not the planner when `separation_of_duties` is on); the gate then writes `approval.json` itself as evidence. `cleanroomsdk approve` stays as the offline alternative (writes `approval.json` that run 2 reads). Dev policy (`required: false`) skips the gate. |
| D2 | Collaborator kit | **In Build 1.** Bundle mode and notebook mode. Kit generator + `collaborator preflight / plan / apply / review`, both delivery modes. Wave 1-5 runs notebook mode for real on the self-invited partner side (same metastore); bundle mode gets `bundle validate` only; two-metastore test stays in tst. Build 1 also takes **`verify`, `evidence` (with the collaborator status board), `copy-out` and the `cleanroom-operator` skill** (previously Build 2). |
| D3 | Principals | **No groups in Build 1.** The manifest lists users and service principals per role (owners, approvers, runners, reviewers, browsers); grants target those principals directly. Schema change: `approval.approvers` list and an owners list replacing `owner_group`. |
| D4 | Catalog and output | A `catalog` bundle variable; FEVM dev uses **`hls_fde_dev`** (schemas `cleanrooms`, `study`); other environments `<business_function>_<env>`. `output_catalog` stays a real catalog name (default `<room>_output`, created right after the room via `create_output_catalog`); `copy_outputs_to` is a `catalog.schema` the SDK reads the output tables into. **Probe 2026-12-09:** on FEVM `create_output_catalog` fails with "estimated count: 5000, limit: 5000". So on that error the integration cycle records copy-out as `skipped (catalog quota)`, not failed, and continues. |
| D5 | Build 1 done | One wave 1-5 integration run on dev passes all of: (1) preflight, plan, gate (dev policy), apply creates the room; (2) re-plan is a no-op; (3) kit generated, notebook mode runs on the partner side (grants + one partner asset) and `collaborator review` approves the notebook; (4) `verify` passes with no drift; (5) the example notebook runs; (6) copy-out passes or is skipped on the catalog quota; (7) `evidence` writes the bundle and the status board shows partner_self joined with assets contributed; (8) the room is deleted in `finally`. Plus offline checks: the `cleanroom-operator` skill loads and lists its commands; bundle-mode kit passes `bundle validate`. |
| D6 | Integration rooms | `crsdk_build_<run>` names, deleted in `finally`, dev only. The integration job first sweeps rooms owned by the run-as user named `crsdk_build_*`, `crsdk_spike_*` or `crsdk_probe_*` and older than 6 hours. |
| D7 | Run-as identity | `run_as` is a **bundle variable**: dev = the deploying user (has CREATE CLEAN ROOM; FEVM grants metastore privileges to users only); tst/prd = a service principal application ID with **no default** (the customer's metastore admin grants CREATE CLEAN ROOM). Demo separation of duties: the `prd` policy rejects a self-approval. |

**Replan pending:** D1–D4, D6 and D7 change plans 04, 05, 07, 08, 09 and 10, and D2/D5 add new sessions (manifest schema 1.2, collaborator kit, verify + evidence, copy-out, operator skill) and a new example notebook asset. Update `waves.json` and these plans before the first run.

## Shared Files
| File | Owner | Others |
|---|---|---|
| `src/cleanroomsdk/cli.py` | Session 08 | Read-only for 03, 04, 06, 07 (they expose functions; 08 wires them) |
| `src/cleanroomsdk/util/**` | Session 02 | 07 uses `util/retry.py` |
| `src/cleanroomsdk/manifest/rules.py` (Finding, Severity) | Already committed (S1) | 03 imports, does not edit |
| `src/cleanroomsdk/errors.py` | Already committed | Everyone imports, nobody edits in Build 1 |
| `pyproject.toml`, `.gitignore` | Session 01 | — |

## Cross-Session Dependencies
- 05 → 06: `build_clean_room`, `build_assets`, `build_rules`, `build_grant_changes`, asset rank.
- 02 → 06/07: `LiveSnapshot`, `sha256_of`, `RunContext`, `util/retry.retry`.
- 04 → 07/08: `ApprovalProvider.check(...) -> GateResult`.
- 06 → 07/08: `Plan` (to_json, to_markdown, plan_sha256, actions).
- 07 → 09: executor entry point used by the job's wheel tasks.

## Owner-only steps (never session work)
Account-level group creation, grants (P1), creating the run-as service principal, `bundle destroy`, and deleting leftover rooms if cleanup ever fails.
