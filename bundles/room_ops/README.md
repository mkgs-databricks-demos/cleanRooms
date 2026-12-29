# room_ops (Bundle 2)

Creator-side room operations. One run job per `jobs[]` entry in the room manifest: run the clean room notebook
(`clean_rooms_notebook_task`, etag pinned), then `cleanroomsdk copy-out` to `<catalog>.study_results` before the
room's outputs expire.

The committed `resources/two_party_approval.jobs.yml` is generated from `examples/two_party_approval/cleanroom.yml`
(job `cr_run_overlap`, notebook `overlap`). For your own manifest, regenerate it instead of editing it by hand:

```bash
python -m cleanroomsdk.runs.room_ops_render -m <path/to/cleanroom.yml> -t <target> --catalog <catalog> \
  --var room_name=<room> [--var <manifest variable>=<value> ...] -o bundles/room_ops/resources/<room>.jobs.yml
```

Pass every `${var.*}` the manifest uses with `--var` (the same values as for `cleanroomsdk plan`); a missing one
fails with `A01 unresolved variables`. The generated file declares one `<notebook>_etag` variable per etag-pinned notebook (no default outside `dev`), and
adds a `verify_jars_<notebook>` task for notebooks with JAR UDFs.

## Before you start

* `bundles/room_infra` deployed for the same catalog, and the room created (`cleanroomsdk_deploy` or
  `cleanroomsdk apply`).
* The `cleanroomsdk` wheel uploaded to `/Volumes/<catalog>/cleanrooms/artifacts/` (or set `cleanroomsdk_wheel`).
* `tst` / `prd`: a service principal for the jobs to run as (you need the Service Principal User role on it), and
  the approved etag of each pinned notebook.

## Targets

| Target | Mode | Deploys to | Runs as |
|---|---|---|---|
| `dev` (default) | development (`[dev <user>]` prefixes) | `~/.bundle/cleanroomsdk_room_ops/dev` | you |
| `tst` | production | `/Workspace/Shared/.bundle/cleanroomsdk_room_ops/tst` | service principal `run_as` |
| `prd` | production | `/Workspace/Shared/.bundle/cleanroomsdk_room_ops/prd` | service principal `run_as` |

No target sets `workspace.host`: the bundle deploys to the workspace you run it from (Deployments panel, or the CLI
profile you pass with `-p`).

## Variables

| Variable | `dev` | `tst` / `prd` | Notes |
|---|---|---|---|
| `catalog` | required | required | No default; same catalog as `room_infra` |
| `room_name` | required | required | No default: the clean room the jobs run in. Dev rooms vary, so always ask |
| `run_as` | set (you) | required | Service principal application ID |
| `overlap_etag` (one per pinned notebook) | set to `""` (current version) | required | Approved notebook etag |
| `room_manifest` | optional | optional | Workspace path of the manifest; used only by `verify_jars_<notebook>` tasks (none in the example) |
| `cleanroomsdk_wheel` | optional | optional | Default `/Volumes/<catalog>/cleanrooms/artifacts/cleanroomsdk-0.1.0.dev0-py3-none-any.whl` |

## Deploy

From the CLI, in this folder:

```bash
databricks bundle deploy -t dev --var catalog=<catalog> --var room_name=<room>
databricks bundle deploy -t prd --var catalog=<catalog> --var room_name=<room> \
  --var run_as=<service-principal-application-id> --var overlap_etag=<approved-etag>
databricks bundle run cr_run_overlap -t <target>
```

From the workspace **Deployments** panel (it can't pass `--var`), put the values in a git-ignored override file:

```
bundles/room_ops/.databricks/bundle/<target>/variable-overrides.json
```

```json
{"catalog": "<catalog>", "room_name": "<room>", "run_as": "<service-principal-application-id>", "overlap_etag": "<approved-etag>"}
```

Only include the keys the target needs (`dev`: `catalog`, `room_name`). `.databricks/` is ignored by the repo's
root `.gitignore`; never commit the file. `--var` and `BUNDLE_VAR_<name>` override it.

Validate before deploying: `databricks bundle validate --strict -t dev` should end with `Validation OK!`. On `tst`
and `prd`, use `databricks bundle validate -t <target>` (without `--strict`): it always reports two warnings about
the `/Workspace/Shared` root path (run-as identity may not be able to read it; writable by all workspace users).
Review them: give the service principal read access to the root path. A custom target with its own `root_path`
(below) replaces them with warnings about folder permissions the bundle doesn't declare, so validate custom
production targets without `--strict` too.

## Quick start with Genie Code

Open the repo in the workspace, open Genie Code and ask, for example:

> Set up the room_ops bundle for the `dev` target.

Genie Code asks these questions, writes only the override file, and validates. Answer with values from your own
workspace; Genie Code must not guess them or reuse values from another workspace or customer.

| Genie Code asks | Needed for | Where the answer comes from |
|---|---|---|
| Which target: `dev`, `tst`, `prd` or a custom one? | all | Your environment plan |
| Which catalog? | all | The catalog `room_infra` uses for this target |
| Which clean room should the jobs run in? | all, every time | A room you own (Catalog Explorer > Clean Rooms) |
| Which manifest are the jobs for? Is `resources/` generated from it? | all | Keep the example, or regenerate with `room_ops_render` |
| Which service principal should the jobs run as? | `tst`, `prd`, custom production targets | Application ID of a service principal you have the Service Principal User role on |
| What is the approved etag of each pinned notebook? | `tst`, `prd`, custom production targets | The approved plan or the room's notebook details; never the current version unapproved |
| Is the wheel in `/Volumes/<catalog>/cleanrooms/artifacts/`? | all | If not, upload it or ask for `cleanroomsdk_wheel` |

Then Genie Code:

1. Writes `bundles/room_ops/.databricks/bundle/<target>/variable-overrides.json` with exactly those keys, and
   nothing in `databricks.yml` or another tracked file.
2. Checks the file is ignored (`git check-ignore <path>`).
3. Runs `databricks bundle validate` (`--strict` on `dev` only) and reports the result, including any warnings on
   production targets.
4. Tells you to deploy from the **Deployments** panel. It doesn't deploy `tst`, `prd` or a custom production target
   unless you ask.

## Custom target

Add a target to `databricks.yml` by copying `prd`, for example:

```yaml
  uat:
    mode: production
    workspace:
      root_path: /Workspace/<folder the service principal can read>/.bundle/${bundle.name}/${bundle.target}
    run_as:
      service_principal_name: ${var.run_as}
```

Then create `bundles/room_ops/.databricks/bundle/uat/variable-overrides.json` with `catalog`, `room_name`, `run_as`
and each etag, and validate with `-t uat`. Keep values in the override file, not in the target. To deploy to another
workspace, deploy from that workspace or pass a CLI profile (`-p <profile>`) rather than committing a
`workspace.host`.
