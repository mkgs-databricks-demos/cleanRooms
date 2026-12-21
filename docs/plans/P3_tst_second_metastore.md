# Manual prerequisite P3: tst on a second metastore (FEVM, us-west-2)

Owner: Matt. Recorded 2026-12-21. Unblocks Build 3 plan [26](26_tst_two_metastore_and_live_approval.md) (deferred wave 2-3), S2 spike probe g, verify V03/V07 across two metastores, and a kit run from a real partner workspace.

**Deadline: CREATE CLEAN ROOM on both metastores expires 2026-12-26.** Finish every room-creating step by end of 2026-12-24; keep 2026-12-25 as a buffer. After expiry the grants must be re-requested by hand.

## Environments

| | Creator (central room) | Collaborator (second metastore) |
|---|---|---|
| Workspace | `fevm-hls-fde` | `mkgs-cleanrooms-uswest` |
| URL | https://fevm-hls-fde.cloud.databricks.com | https://fevm-mkgs-cleanrooms-uswest.cloud.databricks.com |
| Type | FEVM | FEVM AWS Stable Serverless |
| Region | us-east-1 | us-west-2 |
| Workspace ID | `7474657291520070` | **to verify** |
| Metastore | `metastore_aws_us_east_1` | **to verify** (name, ID) |
| Global metastore ID | `aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d` | **to verify** |
| Catalog | `hls_fde_dev` (exists; metastore at its catalog quota) | **to verify** (`hls_fde_dev` is not on this metastore) |
| Repo | Git folder `/Workspace/Users/matthew.giglia@databricks.com/cleanRooms` | Git folder at the same path; pull before every edit and confirm the branch |
| Expires | (existing workspace) | 2027-01-20 (30-day TTL) |
| CREATE CLEAN ROOM | Active on the user, expires 2026-12-26 | Active on the user, expires 2026-12-26 |

Creator values were read on 2026-12-21 from `w.config.host`, `w.get_workspace_id()` and `w.metastores.summary()` in `fevm-hls-fde`. Collaborator values come from the owner and are not yet checked.

**Run-as on FEVM (D7):** both grants are on the user `matthew.giglia@databricks.com` only. FEVM cannot grant metastore privileges to service principals, so every FEVM dev and tst run in both workspaces runs as that user, not a run-as service principal. One identity on both sides also means there is no second human for separation of duties (D12): a planner self-approval can only be shown as rejected with a second principal or the `prd` policy.

## Verify first (do not assume)

Run these in `mkgs-cleanrooms-uswest` and record the results in this file. Steps 1-4 are automated, read-only, in `setup/verify_second_metastore` (pull the Git folder there first; it refuses to run on the creator metastore). It cannot run from `fevm-hls-fde`: one workspace's credentials are not sent to another.

Creator side, checked 2026-12-21 in `fevm-hls-fde`: the user has `CREATE_CLEAN_ROOM` and `READ_METADATA` on `metastore_aws_us_east_1` (no `CREATE_CATALOG`; metastore owner `metastore_admins`), and `ALL_PRIVILEGES` on `hls_fde_dev`.

1. `w.metastores.summary()` -> metastore name, `metastore_id`, `global_metastore_id`, region; `w.get_workspace_id()`.
2. **Check whether the us-west-2 metastore is the one partner_a used on 2026-12-13/14** (Anna's workspace `7474660691333835` is on us-west-2 metastore `616f89c2-6a5b-4106-9253-2e6f81df10e4`). If it is the same metastore, the two-metastore tests still work, but output-catalog names and leftover demo rooms on that metastore can collide.
3. Sharing identifier: Catalog > gear > Clean Rooms > Copy Clean Room sharing identifier. Expected form `aws:us-west-2:<metastore-uuid>:<workspace-id>:<email>`; it must agree with step 1.
4. Catalogs: `SHOW CATALOGS`, and whether the user can create one (`CREATE CATALOG` on the metastore). The partner needs a catalog for `/Volumes/<catalog>/cleanrooms/` (run records, wheel at `artifacts/`) and, unless overridden, an output catalog `<room>_<alias>_output`.
5. `setup/fevm_dev_setup` with `catalog=<partner catalog>`, `dry_run=true`: the notebook never creates the catalog (it must exist), then creates schema `cleanrooms`, volumes and example data. Use the dry run to confirm Delta Sharing / Clean Rooms are on (the Clean Rooms page loads, `w.clean_rooms.list()` returns) before a real run.
6. On the creator side, expect the us-east-1 catalog quota (D4) to still block new output catalogs: V04/V05 and copy-out may be `skipped (catalog quota)` as on dev.

## Proposed tst settings (not applied)

The bundle target name is passed to the SDK as `--target` (`${bundle.target}` in the deploy, kit and room_ops jobs), so the target must be named `tst` to get the tst approval policy and the two-party verify matrix (`SINGLE_PARTY_TARGETS = {"dev"}` in `verify/suite.py`).

**Conflict to decide (proposed D20):** `bundles/room_infra` and `bundles/room_ops` define `tst` with `run_as.service_principal_name: ${var.run_as}`, which cannot work on FEVM (no SP grants). Options:
* **A (recommended):** `tst` runs as the deploying user (`run_as.user_name: ${workspace.current_user.userName}`), documented as an FEVM deviation from D7; a customer tst adds the SP block back through a target override in its own fork.
* **B:** keep `tst` as SP-only and run the FEVM two-metastore tests from the CLI as the user (`cleanroomsdk ... --target tst`), deploying no tst bundle. Simpler, but plan 26 P2-8 (live two-run approval through the deploy job) is then not exercised.

Creator, `bundles/room_infra/databricks.yml` (and `room_ops` the same way):

```yaml
  tst:
    mode: production
    workspace:
      host: https://fevm-hls-fde.cloud.databricks.com
      root_path: /Workspace/Shared/.bundle/${bundle.name}/${bundle.target}
    variables:
      catalog: hls_fde_dev              # proposal: quota blocks hls_fde_tst; decide
      run_as: ${workspace.current_user.userName}
    run_as:
      user_name: ${var.run_as}          # option A (D20)
```

Collaborator, `bundles/collaborator_kit/databricks.yml` (no `tst` target today; the packaged copy `src/cleanroomsdk/kit/templates/bundle/databricks.yml` must stay identical, `tests/unit/test_kit.py` checks it):

```yaml
  tst:
    mode: production
    workspace:
      host: https://fevm-mkgs-cleanrooms-uswest.cloud.databricks.com
      root_path: /Workspace/Shared/.bundle/${bundle.name}/${bundle.target}
    variables:
      catalog: <verified us-west-2 catalog>
      same_metastore: "false"
      run_as: ${workspace.current_user.userName}
    run_as:
      user_name: ${var.run_as}          # option A (D20)
```

`room_name` and `alias` stay without a tst default; the kit fills them.

Manifest variables for the partner (no new names; `examples/two_party_approval` and `demo_oq` already take them): `partner_a_global_metastore_id`, `partner_a_workspace_id`, `partner_a_email`, all from steps 1 and 3. `examples/packaged_jar_provider` hard-codes a fictitious `partner_b` `global_metastore_id` (eu-west-1) and email, so probe g needs a tst copy of that manifest or new `partner_b_global_metastore_id` / `partner_b_email` variables (plus `tests/fixtures/example_vars.json`); check its room `region` against the D11 residency rules before use.

After editing any bundle: `databricks bundle validate --strict -t tst` from each bundle root (web terminal; the CLI refuses in Genie Code serverless shells), then `scripts/run_tests.sh` from a clean copy.

## Run order (both workspaces, done by 2026-12-24)

| Day | Where | Step | Done when |
|---|---|---|---|
| 12-21/22 | us-west-2 | Verify-first steps 1-5; record values above | Identifier, catalog and setup dry run recorded |
| 12-22 | both | Decide D20 and the catalogs; edit the tst targets; `bundle validate --strict`; tests pass | Owner commits on a feature branch |
| 12-22 | us-west-2 | Real setup run (schema `cleanrooms`, volumes, example data); upload the wheel to `/Volumes/<catalog>/cleanrooms/artifacts/` | Setup report OK |
| 12-22 | us-east-1 | Room A (approval, two-party, `crsdk_tst_<yyyymmdd>`): `validate`, `preflight`, `plan` with `--target tst`; run 1 stops at the gate (exit 30); run 2 approves (tst policy: required, no separation of duties) and creates the room; kit generated | Deploy run IDs recorded; room ACTIVE |
| 12-23 | us-west-2 | Kit, notebook mode first, then bundle mode `-t tst`: `collaborator preflight` (K01 room visible, K03 no CSP mismatch), `plan`, `apply` (partner asset, grants, output catalog), `collaborator review` approves the creator notebook | Status board on the creator shows partner_a joined with assets |
| 12-23 | us-east-1 | `verify --target tst` on room A: V03 (creator blocked from a partner-only runner notebook) and V07 (direct query of the other party's source table refused) now runnable; read `v07` first to confirm which side's identity it uses | V03, V07 pass; report saved |
| 12-23 | both | Run the example notebook from the runner side with `--param min_cell_size=11`; `copy-out` (or quota skip); `evidence` | Evidence pack written |
| 12-24 | us-east-1 | Room B (packaged, probe g): creator = provider sharing the JAR volume + UDF notebook, us-west-2 = consumer and only runner | Room ACTIVE, assets ACTIVE |
| 12-24 | us-west-2 | Probe g: consumer triggers the UDF notebook (`clean_rooms_notebook_task`), checks the provider's code stays hidden; JAR analysis runs from the UI only (open question 1) | Result written to `docs/research/<date>_sdk_spike_probe_g.md` |
| 12-24 | both | Update `docs/demo/coverage_matrix.md` rows marked "Needs second metastore"; session log; delete rooms A and B (owner approval) | Matrix updated; no `crsdk_tst_*` rooms left |
| 12-25 | - | Buffer only; no new rooms | - |

Record every run ID in the session log. If a grant expires mid-run, stop and re-request; do not retry exit-40 "not permitted" errors.
