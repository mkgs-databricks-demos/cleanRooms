# room_infra (Bundle 1)

Deploy this bundle first. It sets up what every clean room deployment needs in one workspace:

* Schemas `cleanrooms` (volumes `runs`, `plans`, `approvals`, `evidence`, `kits`, `artifacts`) and `study_results`
  (copy-out target) in your catalog (`resources/storage.yml`).
* The `cleanroomsdk` wheel, built from the repo root at deploy time.
* Job `cleanroomsdk_deploy`: preflight, plan, approval gate, then apply the room manifest
  (`room_manifest`, default `examples/two_party_approval/cleanroom.yml`). Run 1 stops at the approval gate
  (exit 30); run 2 passes `approved_plan_sha256`. The dev policy skips the gate.
* Job `cleanroomsdk_integration_dev`: the dev integration cycle (creates and deletes a test room). Meant for `dev`.

Grants are applied by the jobs at runtime, never by the bundle. Deploy order: `room_infra`, then `room_ops`
(creator side). Partners deploy `collaborator_kit` in their own workspace.

## Before you start

* Unity Catalog, serverless compute and Clean Rooms enabled; the catalog already exists (the bundle never creates
  a catalog) and you have `USE CATALOG` and `CREATE SCHEMA` on it.
* `dev`: run `setup/dev_setup.py` once (schema `cleanrooms`, volumes, role principals, grants, example data). In
  development mode the bundle's own schemas are prefixed `dev_<user>_`; the SDK reads `/Volumes/<catalog>/cleanrooms/`
  created by the setup notebook.
* `tst` / `prd`: a service principal for the jobs to run as, and the Service Principal User role on it for whoever
  deploys. The service principal needs `CREATE CLEAN ROOM` on the metastore to apply a room.

## Targets

| Target | Mode | Deploys to | Runs as |
|---|---|---|---|
| `dev` (default) | development (`[dev <user>]` prefixes) | `~/.bundle/cleanroomsdk_room_infra/dev` | you |
| `tst` | production | `/Workspace/Shared/.bundle/cleanroomsdk_room_infra/tst` | service principal `run_as` |
| `prd` | production | `/Workspace/Shared/.bundle/cleanroomsdk_room_infra/prd` | service principal `run_as` |

There is no `workspace.host` in any target: the bundle deploys to the workspace you run it from (Deployments panel,
or the CLI profile you pass with `-p`).

## Variables

| Variable | `dev` | `tst` / `prd` | Notes |
|---|---|---|---|
| `catalog` | required | required | No default. Convention `<business_function>_<env>` |
| `run_as` | set (you) | required | Service principal application ID |
| `evidence_warehouse_id` | optional | optional | SQL warehouse for the evidence step; empty = step skipped |
| `room_manifest` | optional | optional | Workspace path of the manifest `cleanroomsdk_deploy` applies |
| `study_results_schema`, `environment_version` | optional | optional | Defaults `study_results`, `4` |

## Deploy

From the CLI, in this folder:

```bash
databricks bundle deploy -t dev --var catalog=<catalog>
databricks bundle deploy -t prd --var catalog=<catalog> --var run_as=<service-principal-application-id>
databricks bundle run cleanroomsdk_deploy -t <target>            # run 1: plan, stops at the approval gate
```

From the workspace **Deployments** panel (it can't pass `--var`), put the values in a git-ignored override file:

```
bundles/room_infra/.databricks/bundle/<target>/variable-overrides.json
```

```json
{"catalog": "<catalog>", "run_as": "<service-principal-application-id>", "evidence_warehouse_id": "<warehouse-id>"}
```

Only include the keys the target needs. `.databricks/` is ignored by the repo's root `.gitignore`; never commit the
file. `--var` and `BUNDLE_VAR_<name>` override it.

Validate before deploying: `databricks bundle validate --strict -t dev` should end with `Validation OK!`. On `tst`
and `prd`, use `databricks bundle validate -t <target>` (without `--strict`): it always reports two warnings, that
the run-as identity may not be able to read files in `/Workspace/Shared` and that the root path is writable by all
workspace users. Review them rather than suppress them: give the service principal read access to the root path.
A custom target with its own `root_path` (below) replaces them with warnings about folder permissions the bundle
doesn't declare, so validate custom production targets without `--strict` too.

## Quick start with Genie Code

Open the repo in the workspace, open Genie Code and ask, for example:

> Set up the room_infra bundle for the `dev` target.

Genie Code asks these questions, writes only the override file, and validates. Answer with values from your own
workspace; Genie Code must not guess them or reuse values from another workspace or customer.

| Genie Code asks | Needed for | Where the answer comes from |
|---|---|---|
| Which target: `dev`, `tst`, `prd` or a custom one? | all | Your environment plan |
| Which catalog? | all | An existing catalog where you have `USE CATALOG` and `CREATE SCHEMA` |
| Which service principal should the jobs run as? | `tst`, `prd`, custom production targets | Application ID of a service principal you have the Service Principal User role on |
| Do you want the evidence step? If so, which SQL warehouse? | optional | A warehouse you can use; skip to leave the step off |
| Which room manifest should `cleanroomsdk_deploy` apply? | optional | Keep the example, or the workspace path of your `cleanroom.yml` |
| For `dev`: has `setup/dev_setup.py` been run for this catalog? | `dev` | If not, run it first |

Then Genie Code:

1. Writes `bundles/room_infra/.databricks/bundle/<target>/variable-overrides.json` with exactly those keys, and
   nothing in `databricks.yml` or another tracked file.
2. Checks the file is ignored (`git check-ignore <path>`).
3. Runs `databricks bundle validate` (`--strict` on `dev` only) and reports the result, including any warnings on
   production targets.
4. Tells you to deploy from the **Deployments** panel. It doesn't deploy `tst`, `prd` or a custom production target
   unless you ask.

## Custom target

To add an environment (for example `uat`) or a different root path, add a target to `databricks.yml` by copying
`prd`:

```yaml
  uat:
    mode: production
    workspace:
      root_path: /Workspace/<folder the service principal can read>/.bundle/${bundle.name}/${bundle.target}
    run_as:
      service_principal_name: ${var.run_as}
```

Then create `bundles/room_infra/.databricks/bundle/uat/variable-overrides.json` with `catalog` and `run_as`, and
validate with `-t uat`. Keep values (catalog, service principal, warehouse) in the override file, not in the target.
To deploy to another workspace, deploy from that workspace or pass a CLI profile (`-p <profile>`) rather than
committing a `workspace.host`. Manifest policies are per target name (`dev`, `tst`, `uat`, `prd`); see
[examples/README.md](../../examples/README.md).
