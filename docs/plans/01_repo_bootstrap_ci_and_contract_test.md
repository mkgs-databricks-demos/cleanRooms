# Session 01: Repo bootstrap, CI and contract test

Wave 1-0 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Add scripts/run_tests.sh, a GitHub Actions CI workflow, the SDK contract test, and .build-status/ to .gitignore. Do not change src/.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L300 §1 (layout), §7 (test matrix).

## Known issues
- **Replan 2026-12-09:** session 11 runs in this same wave and changes the manifest package, examples and their unit tests; do not edit those files. Later sessions add `tests/golden/` and `tests/integration/` (with a non-`integration`-marked dry-run test) and ship non-Python package data (`*.ipynb`, `*.json`, `*.yml` under `src/cleanroomsdk/`: kit notebook template, verify probe notebooks, collaborator schema).
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. Create `scripts/run_tests.sh`: rsync the repo (excluding .git, docs, spikes, basic_clean_room, .build-status) to a mktemp dir under /tmp, `python -m pip install -q -e .[dev]`, `PYTHONDONTWRITEBYTECODE=1 python -B -m pytest -q -p no:cacheprovider -m "not integration"` over whichever of `tests/unit tests/contract tests/golden tests/integration` exist (skip missing directories so the script works in every wave); exit with pytest's code.
2. Create `.github/workflows/ci.yml`: on push and pull_request; matrix Python 3.11 and 3.12; `pip install -e .[dev]`; `pytest -q tests/unit tests/contract`; then `cleanroomsdk validate` on both `examples/*/cleanroom.yml` with the same --var values used in `tests/conftest.py`.
3. Create `tests/contract/test_sdk_shapes.py`: for each SDK class used (CleanRoom, CleanRoomRemoteDetail, CleanRoomCollaborator, CleanRoomAsset, CleanRoomAssetNotebook, CleanRoomAssetJarAnalysis, CleanRoomAutoApprovalRule, CleanRoomOutputCatalog, NotebookVersionReview, jobs.CleanRoomsNotebookTask, settings.EgressNetworkPolicyInternetAccessPolicy) assert the expected field names (L300 §0/§2) exist via `dataclasses.fields()`; also assert `catalog.SecurableType.CLEAN_ROOM` exists.
4. Add `.build-status/` to `.gitignore` (keep existing entries).
5. Add `contract` to pytest markers in `pyproject.toml` only if needed; do not change dependencies.
6. `pyproject.toml`: make sure every `*.ipynb`, `*.json` and `*.yml` file under `src/cleanroomsdk/` ships in the wheel (hatch include / force-include patterns, not per-file), and add `tests/contract/test_package_data.py` that builds the wheel in /tmp and asserts `cleanroomsdk/manifest/schema/cleanroom.schema.json` is in it.

## Acceptance Criteria
- [ ] `scripts/run_tests.sh` exits 0 with all existing unit tests plus the contract tests passing, and still works when `tests/golden` or `tests/integration` don't exist yet.
- [ ] `ci.yml` parses as YAML and references only files that exist.
- [ ] `.gitignore` contains `.build-status/`.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `scripts/**`
- `.github/**`
- `tests/contract/**`
- `.gitignore`
- `pyproject.toml`

## Dependencies
- none
