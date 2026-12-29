# Session 34: `cleanroomsdk skills publish`

**Build 3, wave 3-2 · mode: edit · depends on: 33 · owned paths: `src/cleanroomsdk/skills/publish.py`, `src/cleanroomsdk/skills/cli.py`, `pyproject.toml` (optional extra only), `tests/unit/test_skills_publish*.py`**

## Work
1. `cleanroomsdk skills publish --catalog C --schema S [--reader P ...] [--manager P ...] [--skill NAME ...] [--dry-run] [--json]`:
   * Preflight: the schema exists, is in a standard catalog and has managed storage; the caller has `CREATE VOLUME` (new skills) or `WRITE VOLUME` + `READ VOLUME` (updates); the SDK client has `ai_gateway` (else a clear error naming the minimum databricks-sdk version).
   * Per skill: render (session 33), compare file hashes with the published `skill_manifest.json`; unchanged → skip; new → `create_skill`, upload files to `/Skills/<C>/<S>/<skill>/...`, `finalize_skill`; changed → upload changed files, delete removed files, finalize.
   * Grants: `READ VOLUME` on each skill to every `--reader` (users, groups or service principals), and `MANAGE` to every `--manager` (D16). The caller stays the owner. Never grants on the catalog or schema; prints the `USE CATALOG`/`USE SCHEMA` grants the owner must make if readers lack them.
   * Output: a publish report (JSON and markdown) with each skill's action, version and hashes; written to the state volume and recorded in the evidence tables (session 32) when available.
2. `skills list --catalog C --schema S` and `skills verify` (published content equals a fresh render).
3. `skills unpublish --skill NAME` requires `--allow-destructive` and refuses skills that are in a Delta Share.
4. Put the newer databricks-sdk floor needed for `ai_gateway` in an optional extra (`cleanroomsdk[skills]`), so the core wheel's SDK floor (tested in CI as `sdk-min`) does not move.
5. Exit codes from `errors.ExitCode`, as every other command.

## Done when
* Unit tests with a fake client: create, no-op, update, removed file, grant calls, dry-run makes no calls, missing schema and missing privilege errors.
* `run_tests.sh` passes (both CI SDK matrix ends: the skills tests skip cleanly when `ai_gateway` is absent).
