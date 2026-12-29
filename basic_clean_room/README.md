# basic_clean_room

The original Databricks Clean Rooms demo, packaged as a Declarative Automation Bundle (DAB).

It generates a small synthetic healthcare star schema in Unity Catalog, publishes a metric view and an
AI/BI dashboard over it, and ships two example notebooks meant to run **inside** a clean room against
that data once it is shared as clean room assets. The same data and notebooks are reused as example
analyses for the Clean Rooms SDK (`cleanroomsdk`) in the parent repo (see `../README.md`).

> The bundle does **not** create the clean room itself. Create the clean room and add assets in the
> Clean Rooms UI, with the Databricks CLI / SDK, or with `cleanroomsdk` (see step 3 below).

## What gets deployed

| Resource | Key | File | Purpose |
|---|---|---|---|
| UC schema | `basic_clean_room_schema` | `resources/basic_clean_room.schema.yml` | `${var.catalog}.${var.schema}`; grants `SELECT`, `READ_VOLUME`, `EXECUTE` to `account users` and `MANAGE`, `ALL_PRIVILEGES` to `run_as_user` |
| Job | `generate_clean_room_sample_data` | `resources/basic_clean_room_generate_sample_data.job.yml` | One-time job: generate sample data, create metric views, refresh the dashboard |
| SQL warehouse | `aibi_warehouse` | `resources/aibi.sql_warehouse.yml` | Serverless PRO, X-Small, 1 cluster, 5 min auto-stop; backs the dashboard and its refresh task |
| AI/BI dashboard | `clean_room_sample_data_bi` | `resources/healthcare_visits.dashboard.yml` | "Healthcare Visits Analytics" over the `mv_visits` metric view (dashboard JSON is inline as `serialized_dashboard`) |

### Job tasks

1. `generate_sample_data` runs `src/sample_data_generation/create sample data`. It builds randomized data, checks
   referential integrity (PK uniqueness, null keys, FK validity) and only then saves the tables, adds table/column
   comments, sets PKs `NOT NULL` and adds PK/FK constraints (`RELY`).
2. `metric_views` runs `src/sample_data_generation/create metric views`. It reads every `*.yml` in
   `fixtures/metric_views/`, replaces `{catalog}` / `{schema}`, and runs `CREATE OR REPLACE VIEW ... WITH METRICS LANGUAGE YAML`.
   The view name is the file name without `.metric_view.yml`.
3. `refresh_dashboard` refreshes the dashboard on the bundle warehouse.

Job parameters `catalog_use` and `schema_use` come from the bundle (`${var.catalog}` and the schema resource name).

## Data model

All tables land in `${var.catalog}.${var.schema}`.

| Table | Type | Rows | Key columns |
|---|---|---|---|
| `visits` | Fact | 1,400 to 1,600 (random) | `visit_id`, `patient_id`, `doctor_id`, `hospital_id`, `diagnosis_id`, `visit_date` |
| `patients` | Dimension | 900 to 1,100 (random) | `patient_id`, `name`, `dob`, `gender` |
| `doctors` | Dimension | 15 to 30 (random) | `doctor_id`, `name`, `specialty` |
| `hospitals` | Dimension | 3 (fixed) | `hospital_id`, `name`, `city` |
| `diagnoses` | Dimension | 15 (fixed, ICD-10) | `diagnosis_id`, `code`, `description` |
| `mv_visits` | Metric view | n/a | Defined in `fixtures/metric_views/mv_visits.metric_view.yml` |

`mv_visits` joins `visits` to all four dimensions. It exposes dimensions such as visit date/month/year, patient
name/gender/age at visit, doctor name/specialty, hospital name/city, and diagnosis code/description, and measures
`total_visits`, `unique_patients`, `unique_doctors`, `unique_hospitals`, `unique_diagnoses`, `visits_per_patient`,
`visits_per_doctor`, `earliest_visit_date` and `latest_visit_date`. Materialization refreshes every 7 days
(`baseline` unaggregated and `daily_visits` aggregated).

The data is randomized on every run. To make it reproducible, un-skip the `random.seed(42)` cell in the
`create sample data` notebook.

## Clean room notebooks

`src/clean_room_notebooks/` holds notebooks to add to a clean room as `NOTEBOOK_FILE` assets. They are synced with
the bundle but are **not** run by any bundle job.

| Notebook | What it does | Parameters |
|---|---|---|
| `example notebook` | Read-only SQL: visits by hospital, by specialty, by diagnosis, patients by gender, visits by month | `source_catalog`, `source_schema` |
| `save aggregations` | Writes the same five aggregations as tables (`visits_by_hospital`, `visits_by_specialty`, `visits_by_diagnosis`, `patients_by_gender`, `visits_by_month`) to the clean room output catalog | `source_catalog`, `source_schema`, `cr_output_catalog`, `cr_output_schema` |

All parameters are required and have no defaults. `source_catalog` is the collaborator alias that owns the shared
tables and `source_schema` is the shared schema they sit in. For the walkthrough below that is `creator` and
`patient_visits`.

## Targets

| Target | Mode | Workspace | Catalog.schema | Runs as | Role in demo |
|---|---|---|---|---|---|
| `dev` (default) | development | your workspace | `<catalog>.dev_<user>_clean_room_sample_data` | Current user (`${workspace.current_user.userName}`) | Development |
| `creator` | production | your workspace | `<catalog>.clean_room_sample_data` | Service principal `<service-principal-application-id>` | Clean room creator |
| `collab` | production | partner workspace | `<catalog>.clean_room_sample_data` | Service principal `<service-principal-application-id>` | Invited collaborator |
| `collab_same_metastore` | production | your workspace | `<catalog>.clean_room_sample_data` | Service principal `<service-principal-application-id>` | Invited collaborator (same metastore) |

In `dev`, development mode prefixes resource names with `[dev <user>]` and the schema with `dev_<user>_`. The
dashboard uses viewer credentials (`dashboard_embed_credentials: false`). The production targets embed the owner's
credentials, grant `account users` `CAN_READ` on the dashboard, and use `[creator]` / `[collab]` name prefixes.

### Variables

| Variable | Default | Notes |
|---|---|---|
| `catalog` | none (required) | Pass `--var catalog=<catalog>` or set `BUNDLE_VAR_catalog` |
| `schema` | `clean_room_sample_data` | |
| `run_as_user` | none | User email or service principal application ID for job `run_as`, grants and permissions. `dev` uses the deploying user |
| `higher_level_service_principal` | `""` | Service principal application ID; creator/collab targets must pass `--var higher_level_service_principal=<service-principal-application-id>` |
| `serverless_environment_version` | `4` | Serverless environment for notebook tasks |
| `dashboard_embed_credentials` | `false` | `true` = owner credentials, `false` = viewer credentials |

### Example deploy

```bash
databricks bundle deploy -t creator --var catalog=<catalog> --var higher_level_service_principal=<service-principal-application-id>
```

### Variable override files (Deployments panel)

The workspace **Deployments** panel can't pass `--var`. Without a value for `catalog` it shows "Could not generate
bundle summary" with `no value assigned to required variable catalog`. Put the values in one file per target:

```
basic_clean_room/.databricks/bundle/<target>/variable-overrides.json
```

```json
{
  "catalog": "<catalog>",
  "higher_level_service_principal": "<service-principal-application-id>"
}
```

* `dev` needs only `catalog`. `creator`, `collab` and `collab_same_metastore` need both values.
* `.databricks/` is git-ignored (`basic_clean_room/.gitignore`), so your values stay out of the repo. Don't commit them.
* A value passed with `--var` or `BUNDLE_VAR_<name>` overrides the file.
* The file sits in the workspace copy of the bundle. Each user who deploys from their own Git folder needs their own.

#### Ask Genie Code to create them

Open this folder in the workspace, open Genie Code and ask, for example:

> Create the variable override files for the basic_clean_room bundle for the `creator` target.

Genie Code asks these questions. Answer with values from your own workspace:

| Genie Code asks | Needed for | Where the answer comes from |
|---|---|---|
| Which target: `dev`, `creator`, `collab`, `collab_same_metastore` or a custom one? | all | Your role in the demo (table above); `collab` is deployed in the partner workspace |
| Which catalog? | all | An existing catalog where you have `USE CATALOG` and `CREATE SCHEMA` |
| Which service principal should the job run as? | every target except `dev` | Application ID of an active service principal you have the Service Principal User role on |
| For `creator` / `collab`: do `/Workspace/creator` or `/Workspace/collab` exist, with read/write for that service principal? | `creator`, `collab` | If not, create them first (Prerequisites) |

Instructions for Genie Code (and anyone doing this by hand):

1. Read `databricks.yml` and list the targets and the variables that have no default (`catalog`) or an empty
   default the target needs (`higher_level_service_principal` for every target except `dev`).
2. Ask the user for each value. Don't guess, and don't reuse values from another workspace or customer. Suggest
   candidates only from the user's own workspace: catalogs where the user has `USE CATALOG` and `CREATE SCHEMA`,
   and active service principals the user can deploy as (Service Principal User role).
3. Create `basic_clean_room/.databricks/bundle/<target>/variable-overrides.json` with exactly those keys, as in the
   example above. Don't put the values in `databricks.yml`, the README or any other tracked file.
4. Confirm the file is git-ignored (`git check-ignore`), then run
   `databricks bundle validate --strict --target <target>` from `basic_clean_room/`. It should end with
   `Validation OK!`.
5. Tell the user they can deploy from the **Deployments** panel. Deploying a production target is the user's
   decision: don't deploy on their behalf unless they ask.

### Custom target

To add another environment or role, copy the closest target in `databricks.yml` (`creator` or
`collab_same_metastore`) under a new name, keep `mode: production`, and point `workspace.root_path` at a folder the
service principal can read. Then create `basic_clean_room/.databricks/bundle/<new target>/variable-overrides.json`
with `catalog` and `higher_level_service_principal` and validate with `-t <new target>`. Keep values in the override
file, not in the target. To deploy to another workspace, deploy from that workspace or pass a CLI profile
(`-p <profile>`) rather than committing a `workspace.host`.

## Prerequisites

* Unity Catalog, serverless compute and Clean Rooms enabled in the workspace(s).
* The `run_as_user` needs `USE CATALOG` and `CREATE SCHEMA` on the target catalog.
* `creator` and `collab` targets deploy to `/Workspace/creator/...` and `/Workspace/collab/...`. Create those folders
  first and give the run-as principal read/write access. `collab_same_metastore` deploys to `/Workspace/.bundle/...`.
* For production targets, create the service principal and set `higher_level_service_principal` to its application
  ID. To run as a user instead, switch the commented `user_name` lines in `databricks.yml`.
* Creating a clean room requires the `CREATE CLEAN ROOM` privilege on the metastore.

## How to run the demo

1. **Deploy.** In the workspace, create the [variable override file](#variable-override-files-deployments-panel)
   for your target, then open the **Deployments** panel, pick the target and click **Deploy**. From a terminal:
   `databricks bundle deploy --target <target> --var catalog=<catalog>` (plus
   `--var higher_level_service_principal=...` for production targets).
2. **Generate the data.** Run the `Basic Clean Room - Generate Sample Data` job from the **Deployments** panel, or
   `databricks bundle run generate_clean_room_sample_data --target <target>`. Then open the dashboard to check the data.
3. **Create the clean room (creator workspace).** In **Catalog > Clean Rooms**, create a clean room and invite the
   collaborator by sharing identifier. Add `visits`, `patients`, `doctors`, `hospitals` and `diagnoses` as table
   assets under the shared schema `patient_visits`.
4. **Add the notebooks.** Add `example notebook` and/or `save aggregations` from `src/clean_room_notebooks/` as
   clean room notebooks, and pick which collaborator(s) can run them.
5. **Review and run (collaborator).** The collaborator reviews and approves the notebook, then runs it with
   `source_catalog=creator` and `source_schema=patient_visits`. For `save aggregations`, enable output tables and
   also pass `cr_output_catalog` / `cr_output_schema`. Output tables show up in the runner's workspace.

## Layout

```
basic_clean_room/
  databricks.yml                     # bundle, variables, targets
  resources/                         # schema, job, warehouse, dashboard
  fixtures/metric_views/             # one YAML per metric view ({catalog}/{schema} placeholders)
  src/sample_data_generation/        # create sample data, create metric views (job tasks)
  src/clean_room_notebooks/          # notebooks to add to a clean room
  pyproject.toml, .vscode/           # local development only (databricks-connect 17.3 = serverless env 4)
```

The dashboard definition lives only in `resources/healthcare_visits.dashboard.yml` (`serialized_dashboard`).

## Known limitations

* The bundle does not create the clean room or add assets to it. Use the Clean Rooms UI or `cleanroomsdk`.
* `databricks.yml` sets no workspace host, catalog or service principal. The host comes from your CLI profile,
  `DATABRICKS_HOST` or the workspace you deploy from; the catalog and service principal come from `--var`,
  `BUNDLE_VAR_<name>` or the variable override files.
* After you change a clean room notebook, add it to the clean room again. Clean rooms keep their own copy of a
  notebook.

## Changelog

2026-12-09 review cleanup:

* Removed the unused `style` variable and the comment about a clean-room-creation job that never existed.
* `dev` now runs as the deploying user. `higher_level_service_principal` no longer has a hard-coded default.
* Removed the unused `vector_search` job environment and renamed task `metric_veiws` to `metric_views`.
* Replaced the hard-coded `creator.patient_visits` in the clean room notebooks with required `source_catalog` /
  `source_schema` parameters.
* Moved the duplicate `src/dashboards/Basic Clean Rooms Dashboard.json` to Trash.
* Fixed the outdated default catalog/schema text in the `create sample data` intro.
* Cleaned up template leftovers in `pyproject.toml`: removed `databricks-dlt`, the `main` script and the build
  backend, and moved `databricks-connect` to 17.3 to match serverless environment 4.

## Documentation

* [Clean Rooms overview](https://docs.databricks.com/aws/en/clean-rooms/)
* [Declarative Automation Bundles in the workspace](https://docs.databricks.com/aws/en/dev-tools/bundles/workspace-bundles)
* [Bundle configuration reference](https://docs.databricks.com/aws/en/dev-tools/bundles/reference)
* [Unity Catalog metric views](https://docs.databricks.com/aws/en/metric-views/)
