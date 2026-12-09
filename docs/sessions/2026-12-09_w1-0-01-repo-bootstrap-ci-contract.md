# Session 01 (wave 1-0): Repo bootstrap, CI and contract test

Date: 2026-12-09 · Run: 118816615249171 (job 728432313155127, task w1-0_session) · Mode: edit · Branch: `mg-clean-rooms-sdk-build`

## Scope
Add `scripts/run_tests.sh`, a GitHub Actions CI workflow, the SDK contract test, and `.build-status/` to `.gitignore`. Do not change `src/`.

## Changes
- `scripts/run_tests.sh` (new): copies the repo to `mktemp -d /tmp/cleanroomsdk-tests.XXXXXX` with rsync (tar fallback if rsync is missing), excluding `.git`, `docs`, `spikes`, `basic_clean_room`, `.build-status`; `pip install -q -e .[dev]`; runs `PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -q -p no:cacheprovider -m "not integration"` over whichever of `tests/unit tests/contract tests/golden tests/integration` exist; extra args are passed to pytest; exits with pytest's code.
- `.github/workflows/ci.yml` (new): push + pull_request; matrix Python 3.11/3.12; `pip install -e .[dev]`; `pytest -q tests/unit tests/contract`; then `cleanroomsdk validate` on every `examples/*/cleanroom.yml` with `-t prd --catalog main_cr` and the `VARS` from `tests/conftest.py`.
- `tests/contract/test_sdk_shapes.py` (new): asserts field names via `dataclasses.fields()` for CleanRoom, CleanRoomRemoteDetail, CleanRoomCollaborator, CleanRoomAsset, CleanRoomAssetNotebook, CleanRoomAssetJarAnalysis, CleanRoomAutoApprovalRule, CleanRoomOutputCatalog, NotebookVersionReview, jobs.CleanRoomsNotebookTask, settings.EgressNetworkPolicyInternetAccessPolicy; plus `catalog.SecurableType.CLEAN_ROOM`. Field sets taken from L300 §0/§2 and confirmed against the installed SDK (0.174.0).
- `tests/contract/test_package_data.py` (new): builds the wheel into a /tmp dir (`pip wheel --no-deps`, `--no-build-isolation` when hatchling is installed) and asserts `cleanroomsdk/manifest/schema/cleanroom.schema.json` plus every `*.ipynb/*.json/*.yml` under `src/cleanroomsdk/` is in it.
- `pyproject.toml`: replaced the per-file `force-include` of the schema with pattern-based `artifacts` (`src/cleanroomsdk/**/*.{ipynb,json,yml}`) on the wheel target. Dependencies unchanged; no `contract` marker added (not needed: contract tests are unmarked).
- `.gitignore`: already contained `.build-status/`; no change.

## Decisions
- `artifacts` instead of `force-include` so later sessions' kit templates, verify probe notebooks and the collaborator schema ship without per-file entries and even if a `.gitignore` pattern matches them.
- CI validates with target `prd` and catalog `main_cr` to mirror the `load` fixture and `tests/unit/test_cli.py`. The wave gate also asks for target `dev` with the dev variables from `examples/README.md`; that is session 11's area (examples) and is not wired into CI here.

## Checks
- `scripts/run_tests.sh` from build_root: exit 0, 58 passed (unit + contract; `tests/golden` and `tests/integration` absent, skipped cleanly).
- Contract tests alone: 13 passed.
- Package data patterns: in a scratch /tmp copy, added a `.yml`, `.json` and `.ipynb` under new `src/cleanroomsdk/` subfolders; all four data files were in the built wheel and the test passed.
- `ci.yml` parses with PyYAML (steps: checkout, setup-python, Install, Unit and contract tests, Validate examples); every referenced path exists. The CI validate loop run locally: both examples `OK` (at the time of the run, with session 11 editing examples in parallel).
- `bundle validate`: not applicable (no bundle YAML touched).

## Notes for other sessions
- Uncommitted `setup/fevm_dev_setup.py` modification in the working tree predates this session and is not owned by 01.
- Session 11: if schema 1.2 changes the example variables, update `tests/conftest.py`'s `VARS`; CI's `--var` list mirrors it and would need the same change (owned by 01: request a follow-up).

## Files modified
`scripts/run_tests.sh`, `.github/workflows/ci.yml`, `tests/contract/test_sdk_shapes.py`, `tests/contract/test_package_data.py`, `pyproject.toml`
