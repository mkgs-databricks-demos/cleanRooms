# collaborator_kit (partner-side bundle)

The bundle a collaborator (partner) deploys in **their own** workspace to join a clean room the creator made. Job
`collaborator_apply` runs `cleanroomsdk collaborator preflight`, then `collaborator apply`: grants, output catalog
and the assets the partner contributes, from `cleanroom.collaborator.yml`.

This folder is the source of the `bundle/` folder in every generated collaborator kit (`cleanroomsdk collaborator
generate`); the copy in `src/cleanroomsdk/kit/templates/bundle/` is kept identical. In a kit, the kit's top-level
`README.md` has your room name, alias and region; this file explains the bundle itself.

## Before you start

* The creator has created the room with your sharing identifier. There is nothing to accept: it appears in Catalog
  Explorer > Clean Rooms.
* Unity Catalog, serverless compute and Clean Rooms enabled in your workspace; a catalog where you have
  `USE CATALOG` and `CREATE SCHEMA` (run records go to `/Volumes/<catalog>/cleanrooms/`).
* `cleanroom.collaborator.yml` next to `databricks.yml` with your assets and grants filled in (a kit's `bundle/`
  already has a copy; in the repo, copy one in or set `collaborator_manifest`).
* The `cleanroomsdk` wheel in `/Volumes/<catalog>/cleanrooms/artifacts/` (or set `cleanroomsdk_wheel`).
* `prd`: a service principal for the job to run as, and the Service Principal User role on it for whoever deploys.

## Targets

| Target | Mode | Deploys to | Runs as | `same_metastore` default |
|---|---|---|---|---|
| `dev` (default) | development (`[dev <user>]` prefixes) | `~/.bundle/cleanroomsdk_collaborator_kit/dev` | you | `"true"` (self-invite test) |
| `prd` | production | `/Workspace/Shared/.bundle/cleanroomsdk_collaborator_kit/prd` | service principal `run_as` | `"false"` |

No target sets `workspace.host`: the bundle deploys to the workspace you run it from (Deployments panel, or the CLI
profile you pass with `-p`).

## Variables

| Variable | `dev` | `prd` | Notes |
|---|---|---|---|
| `room_name` | required | required | No default: the creator's room name (from the creator or the kit README) |
| `alias` | required | required | No default: your alias in the room (from the kit README) |
| `catalog` | required | required | No default: your catalog |
| `run_as` | set (you) | required | Service principal application ID |
| `same_metastore` | `"true"` | `"false"` | `"true"` only when the creator invited its own metastore (partner side is `<room_name>_<alias>`) |
| `collaborator_manifest` | optional | optional | Default `cleanroom.collaborator.yml` in the bundle folder |
| `cleanroomsdk_wheel` | optional | optional | Default `/Volumes/<catalog>/cleanrooms/artifacts/cleanroomsdk-0.1.0.dev0-py3-none-any.whl` |

## Deploy

From the CLI, in this folder:

```bash
databricks bundle deploy -t dev --var room_name=<room> --var alias=<alias> --var catalog=<catalog>
databricks bundle deploy -t prd --var room_name=<room> --var alias=<alias> --var catalog=<catalog> \
  --var run_as=<service-principal-application-id>
databricks bundle run collaborator_apply -t <target>
```

From the workspace **Deployments** panel (it can't pass `--var`), put the values in a git-ignored override file in
this folder:

```
.databricks/bundle/<target>/variable-overrides.json
```

```json
{"room_name": "<room>", "alias": "<alias>", "catalog": "<catalog>", "run_as": "<service-principal-application-id>"}
```

Only include the keys the target needs (`dev`: `room_name`, `alias`, `catalog`). This folder's `.gitignore` ignores
`.databricks/`; never commit the file. `--var` and `BUNDLE_VAR_<name>` override it.

Validate before deploying: `databricks bundle validate --strict -t dev` should end with `Validation OK!`. On `prd`,
use `databricks bundle validate -t prd` (without `--strict`): it always reports two warnings about the
`/Workspace/Shared` root path (run-as identity may not be able to read it; writable by all workspace users).
Review them: give the service principal read access to the root path. A custom target with its own `root_path`
(below) replaces them with warnings about folder permissions the bundle doesn't declare, so validate custom
production targets without `--strict` too.

## Quick start with Genie Code

Open this folder in your workspace, open Genie Code and ask, for example:

> Set up the collaborator kit bundle for the `dev` target.

Genie Code asks these questions, writes only the override file, and validates. Answer with values from your own
workspace and the kit README; Genie Code must not guess them or reuse values from another workspace or customer.

| Genie Code asks | Needed for | Where the answer comes from |
|---|---|---|
| Which target: `dev`, `prd` or a custom one? | all | Your environment plan |
| What is the room name? | all, every time | The creator, or the kit README |
| What is your alias in the room? | all, every time | The kit README |
| Which catalog? | all | An existing catalog in your workspace where you have `USE CATALOG` and `CREATE SCHEMA` |
| Did the creator invite its own metastore (same-metastore test)? | all | The creator; usually no outside `dev` |
| Which service principal should the job run as? | `prd`, custom production targets | Application ID of a service principal you have the Service Principal User role on |
| Is `cleanroom.collaborator.yml` filled in, and is the wheel in `/Volumes/<catalog>/cleanrooms/artifacts/`? | all | If not, fill it in or upload the wheel first |

Then Genie Code:

1. Writes `.databricks/bundle/<target>/variable-overrides.json` in this folder with exactly those keys (adds
   `same_metastore` only if the answer differs from the target's default), and nothing in `databricks.yml` or
   another tracked file.
2. Checks the file is ignored (`git check-ignore <path>`, when the folder is in Git).
3. Runs `databricks bundle validate` (`--strict` on `dev` only) and reports the result, including any warnings on
   production targets.
4. Tells you to deploy from the **Deployments** panel. It doesn't deploy `prd` or a custom production target unless
   you ask.

## Custom target

Add a target to `databricks.yml` by copying `prd`, for example:

```yaml
  tst:
    mode: production
    workspace:
      root_path: /Workspace/<folder the service principal can read>/.bundle/${bundle.name}/${bundle.target}
    run_as:
      service_principal_name: ${var.run_as}
```

Then create `.databricks/bundle/tst/variable-overrides.json` with `room_name`, `alias`, `catalog` and `run_as`, and
validate with `-t tst`. Keep values in the override file, not in the target. To deploy to another workspace, deploy
from that workspace or pass a CLI profile (`-p <profile>`) rather than committing a `workspace.host`.
