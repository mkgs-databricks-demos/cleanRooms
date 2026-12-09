# Build Plan Index — Clean Rooms SDK, Build 1

**Matthew Giglia | Field Engineering** · 2026-12-07 · Framework: `mbp/genie-build-waves` (git mode) · Manifest: [`waves.json`](waves.json) · Vars: [`build-waves.vars.json`](build-waves.vars.json)

## Overview
Build 1 delivers the deterministic `cleanroomsdk` wheel (validate, preflight, plan, approve, apply) and Bundle 1 (schemas, volumes, deployment job, integration job), proven on FEVM dev by a converge wave that creates a same-metastore room from `examples/two_party_approval`, re-runs as a no-op, and deletes it. Build Waves author the code; the SDK runtime contains no Genie or agent calls (L100 §5.3). Build 2 and Build 3 are appended later as new waves (see `docs/build/BUILD_PLAN.md`).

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

## Decisions (confirm before the first run)
| # | Decision | Proposed default |
|---|---|---|
| D1 | Approval flow | Two-run model: run 1 stops at `approval_gate` (exit 30) after writing the plan; a named approver runs `approve`; run 2 applies. One job definition. |
| D2 | Collaborator kit | Both bundle mode and notebook mode (Build 2). |
| D3 | Groups | **Account-level** groups `cr_owners_<env>`, `cr_approvers_<env>`, `cr_runners_<env>`, `cr_reviewers_<env>` (UC cannot grant to workspace-local groups; confirmed 2026-12-08). Dev may use user emails per role until the account groups exist. |
| D4 | Catalog | A `catalog` bundle variable. FEVM dev uses the existing **`hls_fde_dev`** (the FEVM metastore is at its 5,000-catalog quota); schema `cleanrooms` for SDK state, `study` for example data. Other environments follow `<business_function>_<env>`. |
| D5 | Build 1 done | L100 §10: room created from the manifest with no manual steps; re-run is a no-op (wave 1-5 runtime gate). |
| D7 | Run-as identity | **FEVM dev and demos:** jobs run as the deploying user (Matt has CREATE CLEAN ROOM; the FEVM Vending Machine grants metastore privileges to users only, not service principals). **Customer tst/prd:** a service principal with CREATE CLEAN ROOM granted by the customer's metastore admin. Demo separation of duties is shown with the `prd` policy rejecting a self-approval, not with a second identity. |
| D6 | Integration rooms | `crsdk_build_<run>` names, deleted in `finally`, dev only. |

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
