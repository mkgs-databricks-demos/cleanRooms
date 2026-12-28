# Session 35: Install skills with the SDK (Bundle 1)

**Build 3, wave 3-3 · mode: edit · depends on: 32, 34, 36 (ops job id) · owned paths: `bundles/room_infra/databricks.yml`, `bundles/room_infra/resources/cleanroomsdk_skills_publish.job.yml`, `bundles/room_infra/resources/skills.yml`, `bundles/room_infra/src/publish_skills_task.py`, `README.md` (install section), `tests/unit/test_bundle_skills*.py`**

## Work
1. Bundle 1 variables:
   * `skills_catalog`, `skills_schema` (D15: required, no default outside dev; dev `hls_fde_dev` / `cleanroomsdk_skills`).
   * `skills_readers` (comma-separated principals; may be empty).
   * `skills_managers` (D16: comma-separated principals given `MANAGE` on each skill; may be empty). The publish job's run-as identity owns the skills; no ownership transfer.
   * `publish_skills` (default `true`), `create_skills_schema` (default `false`), `skills_workspace_copy` (D17, default `false`).
2. `resources/skills.yml`: the skills schema resource, only when `create_skills_schema=true` (otherwise the schema must already exist; preflight checks it), with `lifecycle.prevent_destroy: true` (D15: dropping the schema deletes the skills).
3. Job `cleanroomsdk_skills_publish`: one serverless task that installs `cleanroomsdk[skills]` from the bundle wheel and runs `skills publish` with render inputs taken from the bundle (deploy job id, ops job id, state volume, evidence schema, warehouse id, wheel path, target).
4. Run it after every deploy: a `job_runs` resource (used in another of the owner's projects) or a lifecycle trigger (`on_bundle_deploy`, not yet tried) with the direct engine. Test both in this session and keep the one that works. If neither is available in the CLI version in use, document a single `bundle run cleanroomsdk_skills_publish` step and make the deploy job's preflight warn when the published skills are older than the wheel.
5. Workspace copy for Genie Code (D17): only when `skills_workspace_copy=true`, the same rendered files written to `${workspace.file_path}/skills/`. By default Genie Code uses the UC skills; the README says each user switches them on once in Customizations > Skills.
6. README: an "Install the skills" section with the privileges table from L200-G and the owner grants (`USE CATALOG`, `USE SCHEMA` for readers).
7. `bundle validate --strict` for dev, tst and prd with the new variables.

## Done when
* `bundle validate --strict` passes for all targets; unit tests check the job's parameters map to the render inputs; `run_tests.sh` passes.
