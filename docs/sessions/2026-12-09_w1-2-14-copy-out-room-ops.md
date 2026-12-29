# Session 14 (wave 1-2): copy-out and the room operations bundle

Build 1 · run `<run-id>` · branch `mg-clean-rooms-sdk-build` · mode `edit` · 2026-12-09

## Scope
Copy-out (skips with exit 0 on the dev workspace catalog quota error), run-notebook (`clean_rooms_notebook_task`, pinned etag, P09 re-check), the runs CLI `register()` contract, and Bundle 2 `bundles/room_ops` rendered from the manifest's `jobs[]` (L300 §5). No live API calls.

## Changes
* `src/cleanroomsdk/runs/notebook.py`: `build_submit_task` (pure), `run_notebook(w, room, notebook, etag, params, wait, *, wait_minutes, manifest)` through `w.jobs.submit`. It returns a `NotebookRunResult` with the run and task-run ids, life-cycle and result state, output catalog, `output_schema_name`, expiry and the etag that ran. With a manifest it runs session 03's P09 `check_jar` for every `jar_udfs` entry of the notebook (an error raises `ManifestError`, exit 10, and nothing is submitted). With `pin_etag` (default true) and no `--etag`, it pins the current etag from `clean_room_assets.get(room, NOTEBOOK_FILE, name)`. SDK failures become `RemoteError` (exit 40).
* `src/cleanroomsdk/runs/copy_out.py`: `copy_out(ctx, room, from_catalog, from_schema, to, tables=None, *, sql, etag, method, check_room) -> CopyOutResult`.
  * Lists the output tables with `SHOW TABLES`, then runs `CREATE OR REPLACE TABLE ... DEEP CLONE`, falling back to CTAS if the clone fails.
  * Lineage goes on each copied table as a `COMMENT` and `cleanroomsdk.{room,source,run_id,etag}` table properties.
  * Identifiers are validated and backtick-quoted; literals are escaped.
  * D4 skip, with `status=skipped`, reason `catalog quota: ...` and exit 0:
    * the room's output catalog is missing or `NOT_CREATED`
    * `--from-catalog` is empty
    * the error text matches `estimated count: N, limit: N`
    * `NO_SUCH_CATALOG` and similar "catalog not found" errors
  * Anything else fails with exit 40, including `NOT_ELIGIBLE`, permission errors, a failed copy and an empty output schema.
  * SQL executor choices: the active Spark session (default) or a SQL warehouse (`--warehouse-id`).
* `src/cleanroomsdk/runs/cli.py`: `register(subparsers)` adds:
  * `copy-out`: `--room --from-catalog --from-schema --to [--tables] --etag --run-id --method --warehouse-id --no-room-check --target --catalog --json`
  * `run-notebook`: `--room --notebook [--etag] [--param k=v] --wait-minutes (0 = no wait) [--manifest --var --target --catalog] [--verify-jars-only] --json`
  * Handlers return `int`.
* `src/cleanroomsdk/runs/room_ops_render.py`: renders one job per `jobs[]` entry, `cr_run_<nb>`:
  * optional `verify_jars_<nb>` (P09 before every run, for `jar_udfs` notebooks)
  * `run_<nb>`: `clean_rooms_notebook_task`, etag `${var.<nb>_etag}` when pinned
  * `copy_out`: wheel task fed by `{{tasks.run_<nb>.output.catalog_name|schema_name}}`, `--to ${var.catalog}.<schema>`, `--run-id {{job.run_id}}`
  * JAR analyses and non-notebook entries are skipped and reported.
  * Emits a `variables:` block for the pinned etags (no default). CLI: `python -m cleanroomsdk.runs.room_ops_render`.
* `src/cleanroomsdk/runs/__init__.py`: exports.
* `bundles/room_ops/databricks.yml`: variables `catalog`, `room_name`, `room_manifest`, `run_as` and `cleanroomsdk_wheel`; targets:
  * dev: development mode, run as `${workspace.current_user.userName}`, `catalog: `<catalog>``, `overlap_etag: ""`
  * tst/prd: production mode, run as `service_principal_name: ${var.run_as}`, no default (D7)
* `bundles/room_ops/resources/two_party_approval.jobs.yml`: the committed render of `examples/two_party_approval` (catalog `<catalog>`).
* `tests/unit/test_runs.py`: 36 offline tests covering:
  * the submit request shape
  * run output parsing, no-wait runs and failed runs
  * etag pinning
  * P09 pass, sha256 mismatch (nothing submitted) and the Java < 17 case
  * copy-out success with lineage, CTAS fallback, quota/absent skips (5 cases) and other-error failures (5 cases)
  * name validation
  * the CLI contract, including that the quota skip exits 0
  * the render golden (equals the committed file), the render structure, and JAR UDF / JAR analysis handling

## Decisions and assumptions
* The etag is a bundle variable with no default. Only dev sets it (to `""`), so tst/prd cannot deploy an unpinned job. Assumption: the Jobs API treats an empty etag as unset (runs the current version). Not verified live.
* `{{tasks.<run>.output.catalog_name}}` / `schema_name` come from the Clean Rooms docs ("Databricks supplied output values"). Assumption: `catalog_name` resolves to empty when the room has no output catalog; copy-out also reads the room's output catalog status directly.
* Deep clone of clean room output tables is unverified, which is why CTAS is the fallback.
* `bundles/room_infra` (session 09) does not exist yet. The D7 run-as rules come straight from INDEX D7 and are meant to match whatever 09 writes.
* The wheel path `/Volumes/${var.catalog}/cleanrooms/artifacts/cleanroomsdk-0.1.0.dev0-py3-none-any.whl` is the default of the `cleanroomsdk_wheel` variable. It does not have to exist for `bundle validate`.
* Limitation: `verify_jars_<nb>` passes `--manifest ${var.room_manifest}` but no `--var` values. A manifest whose JAR sha256 is a `${var.*}` needs those values at run time; that is wiring for Build 2.

## Checks
* `scripts/run_tests.sh`: 269 passed, exit 0, whole suite including session 06's `test_diff.py`. `tests/unit/test_runs.py` alone: 36 passed.
* `databricks bundle validate --strict --target dev` in `bundles/room_ops`: Validation OK.
* The quota skip returns exit 0 with `status: skipped` (unit test `test_cli_copy_out_quota_skip_exits_zero`).

## Requests
* Session 08: in `src/cleanroomsdk/cli.py`, call `cleanroomsdk.runs.cli.register(sub)` and remove `copy-out` from `_PENDING`.
* Session 08: `python_wheel_task` ignores the entry point's return value, so `main()` must `sys.exit(<code>)` on a non-zero result. Otherwise a failed copy-out or run-notebook task reports success.
* Session 09 / owner: publish the wheel to the `cleanroomsdk_wheel` default path, or override the variable in the deploy. Pass `room_name`, `catalog` and `<nb>_etag` when deploying `room_ops` outside dev.
