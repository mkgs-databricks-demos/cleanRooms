# Wave 1-1 · Session 03: Preflight checks P01–P09

Matthew Giglia | Field Engineering · 2026-12-09 · build job `<job-id>`, run `<run-id>` · branch `mg-clean-rooms-sdk-build` · mode `edit`

## Scope
Live preflight checks P01–P09 (plus A05) as pure functions over an injected WorkspaceClient, with unit tests using fakes. No CLI wiring (session 08). No live API calls in this session.

## Changes
* `src/cleanroomsdk/manifest/preflight.py` (new):
  * `PreflightFinding(Finding)`: a `rules.Finding` subclass with a `hint` field, so the existing Finding/Severity types are reused.
  * One function per check, each `(w, manifest, ...) -> list[PreflightFinding]`:
    * `check_a05_cloud`: manifest cloud vs `metastores.summary().cloud`.
    * `check_p01_create_clean_room`: metastore admin (summary owner = caller or one of the caller's groups), else `grants.get_effective("metastore", id, principal)` must hold CREATE_CLEAN_ROOM. The principal can be overridden.
    * `check_p02_open_sharing`: `delta_sharing_scope == INTERNAL_AND_EXTERNAL`.
    * `check_p03_serverless`: an overridable probe. The default passes when a serverless SQL warehouse is visible and warns when none is; a probe returning False is an error. The hint names the account-admin action.
    * `check_p04_region`: a static `SUPPORTED_REGIONS` list that can be overridden. It also errors when the manifest region differs from the creator metastore region.
    * `check_p05_tables`: `tables.get` for table/view assets. Missing assets are errors. Tables must be Delta (or Delta UniForm Iceberg) or MANAGED Iceberg. A declared type that doesn't match the real one (table vs view) is a warning.
    * `check_p06_owner_privileges`: under D3, every `m.owners` principal needs USE CATALOG, USE SCHEMA, and SELECT (tables/views) or READ VOLUME (volumes), read through effective grants. ALL_PRIVILEGES or owning the securable also counts. The hint is the exact GRANT statement.
    * `check_p07_compliance`: `settings.compliance_security_profile.get()`. A disabled profile counts as no standards. Expected standards that are missing are errors. Extra workspace standards are warnings. It never applies anything and has no per-target special case; the dev workspace example (`[]`, CSP disabled) passes.
    * `check_p08_paths`: notebook paths resolve against the manifest's directory. They pass if they exist on the local file system or in the workspace (`workspace.get_status`, also tried without the `.ipynb`/`.py`/`.sql` extension). JAR-analysis paths must be under `/Volumes/` and exist (`files.get_metadata`).
    * P09 is standalone: `check_jar(w, path, sha256)`, `verify_jar_udfs(w, m)` (alias `check_p09_jars`), `jar_volume_path()` and `class_file_major()`. It downloads the JAR with `files.download` and compares its sha256. The highest class-file major version must be ≥ 61 (Java 17). Bad zip files and JARs with no class files are errors.
  * `run_preflight(ctx, manifest, options=None)`: runs A05 and P01–P09 in order. An SDK `DatabricksError` raised inside a check becomes an error finding for that check. `ctx` can be session 02's `RunContext` (uses `.w`), any object with `w`/`workspace_client`/`client` (an attribute or a factory), or a WorkspaceClient.
  * `render_report(findings) -> (dict, markdown)`: the dict has `ok`, `errors`, `warnings`, `checks[]` (pass/warn/fail per code) and `findings[]` with hints. The markdown puts the Result line first, then a Failures table (errors, then warnings, each with its fix hint), then the per-check table. `has_errors()` is a helper.
* `tests/unit/test_preflight.py` (new): 46 tests on a `FakeW` stub, with no network calls. Every check has at least one passing and one failing test. Also covered: P09 overwrite (sha mismatch), old bytecode, a file that isn't a zip, a JAR with no classes, the highest-major rule, an API error turning into a finding, report ordering and hints, and a real `RunContext(client_factory=FakeW)`.

## Decisions
* A05 keeps code `A05` as a preflight finding, as the plan says.
* P09 checks the highest class-file major in the JAR, because shaded dependencies may target older Java versions.
* P03 treats "no serverless warehouse visible" as a warning, not an error, because the default probe can't prove serverless is absent. A stricter probe can be injected.
* P04 adds the metastore-region match: the central room runs in the creator's metastore region (spike: room region = metastore region us-east-1).
* The region list in `SUPPORTED_REGIONS` is static and wasn't checked against live docs in this session. It can be overridden through `PreflightOptions.supported_regions`.

## Checks
| Check | Result |
|---|---|
| `scripts/run_tests.sh` (full suite, from build_root) | pass: 212 passed, exit 0 |
| `scripts/run_tests.sh -k preflight` | pass: 46 passed |
| Each check has a passing and a failing unit test | pass |
| Report markdown lists failures first with fix hints | pass (`test_render_report_failures_first_with_hints`) |
| `bundle validate` | skipped: no bundle YAML touched |
| Live preflight against the dev workspace | not run: edit session (wave 1-5 converge covers it) |

## Notes for other sessions
* 08 (CLI): `preflight` should call `run_preflight(ctx, m)` and write `render_report()` to `preflight_report.json` / `.md`. It should exit 10 when `has_errors(findings)` is true.
* 14 (`run-notebook`): call `verify_jar_udfs(w, m)` (or `check_jar` for each JAR) right before every run, and fail on any error.
* 10 (converge): P03 may warn on the dev workspace if no serverless warehouse is visible to the caller. P06 needs the dev owner to hold the listed privileges on ``<catalog>`.study.*`.

## Files modified
`src/cleanroomsdk/manifest/preflight.py` (new), `tests/unit/test_preflight.py` (new).
