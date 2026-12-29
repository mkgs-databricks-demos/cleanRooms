# Session 14: Copy-out and the room operations bundle

Wave 1-2 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-09

## Scope
Implement `copy-out` (read a run's output tables from the room's output catalog and deep-clone/CTAS them into the governed `copy_outputs_to` schema with lineage) and `run-notebook` (submit a `clean_rooms_notebook_task` with a pinned etag and wait), plus Bundle 2 `bundles/room_ops` that generates one run job per manifest `jobs[]` entry with a `copy_out` task (L300 §5). Moved into Build 1 by D2. Expose CLI registration through the shared contract; session 08 wires it.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md`, L300 §5 (Bundle 2 notebook-run task, copy-out, task-run evidence fields) and §5.1 (JAR UDF pattern), `docs/plans/INDEX.md` D4, D5.
- Deterministic core, Python 3.11+, `databricks-sdk>=0.172.0`; exit codes from `errors.py`.
- Unit tests never touch the network. Run tests with `scripts/run_tests.sh`. No live API calls in this session.
- **CLI contract (shared with 08, 12, 13, 15):** `src/cleanroomsdk/runs/cli.py` defines `register(subparsers)` adding `copy-out` (`--room`, `--from-catalog`, `--from-schema`, `--to catalog.schema`, `--tables` optional) and `run-notebook` (`--room`, `--notebook`, `--etag` optional, `--param k=v`..., `--wait-minutes`). Handlers return `int`.

## Known issues
- **D4 (probe 2026-12-09):** on the dev workspace, `create_output_catalog` fails with "estimated count: 5000, limit: 5000". Without an output catalog, output tables are not readable. `copy-out` must detect a missing/NOT_CREATED output catalog (or that error text) and return a `CopyOutResult(status="skipped", reason="catalog quota")` with exit code 0, so the integration cycle records it as skipped, not failed. Any other error is a failure.
- Output tables expire (30 days); each run gets a new output schema (`output_info.output_schema_name`).
- Spike f: a JAR overwrite in place does not reset approval. `run-notebook` pins `etag` when the manifest job has `pin_etag: true` and, when the notebook uses `jar_udfs`, calls session 03's P09 check before submitting (fail on sha256 mismatch).
- JAR analyses have no Jobs task type: `room_ops` skips them.

## Tasks
1. `runs/notebook.py`: `run_notebook(w, room, notebook, etag, params, wait)` via `w.jobs.submit(tasks=[SubmitTask(clean_rooms_notebook_task=CleanRoomsNotebookTask(...))])`, returns task run state, `output_schema_name`, expiry, etag.
2. `runs/copy_out.py`: `copy_out(ctx, room, from_catalog, from_schema, to, tables=None) -> CopyOutResult` (list tables, `CREATE TABLE ... DEEP CLONE` or CTAS via an injected SQL executor, lineage comment/tag with room, run, etag); quota/absent-catalog skip as above.
3. `runs/cli.py`: the `register` contract.
4. `bundles/room_ops/`: `databricks.yml` (variables `catalog`, `room_name`, `room_manifest`, `run_as`; targets dev/tst/prd mirroring `bundles/room_infra` D7 run-as rules) and one job per `jobs[]` entry: `run_<notebook>` (`clean_rooms_notebook_task`, etag pinned when configured) → `copy_out` (python_wheel_task `cleanroomsdk copy-out` with `{{tasks.run_<n>.output.*}}`). Generate the job YAML from the manifest with `runs/room_ops_render.py` and commit the rendered example for `examples/two_party_approval`.
5. Tests `tests/unit/test_runs.py`: submit request shape, copy-out success with a fake SQL executor, quota skip, other errors fail, room_ops render golden.

## Acceptance Criteria
- [ ] Unit tests pass with no network.
- [ ] `databricks bundle validate --strict -t dev` passes in `bundles/room_ops`.
- [ ] Quota skip returns exit 0 with `status: skipped`.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/runs/**`
- `bundles/room_ops/**`
- `tests/unit/test_runs.py`

## Dependencies
- Session 02: `RunContext`, retry, volumes util.
- Session 03: P09 JAR check (import `manifest.preflight`).
- Session 05: builders (asset names).
