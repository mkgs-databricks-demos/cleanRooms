# Deploy READMEs for every bundle, and a test that keeps them

Interactive · 2026-12-29 · Matthew Giglia | Field Engineering · branch `mg-genie-project-memory-refresh` (continues [2026-12-28_customer-neutral-sanitize.md](2026-12-28_customer-neutral-sanitize.md))

## Problem
A customer using the repo could not tell from the files how to deploy each bundle to `dev`, `prd` or their own target. `bundles/room_infra`, `bundles/room_ops` and `bundles/collaborator_kit` had no README, and the Deployments panel (which can't pass `--var`) needs a git-ignored override file nobody had described per bundle.

## Root causes
* Deploy guidance lived only in the root README and plan docs.
* Required variables have no defaults (customer-neutral decision B; `room_name` / `alias` always asked), so a deploy without an override file or `--var` fails.
* `tst`/`prd` always warn under `--strict`, which looked like a broken bundle.

## Changes
* New `README.md` in `bundles/room_infra`, `bundles/room_ops`, `bundles/collaborator_kit`: what it deploys, before you start, targets, variables, deploy (CLI and override file), **Quick start with Genie Code** (questions Genie Code asks, where each answer comes from, what it does next: writes only the override file, checks it is ignored, validates, doesn't deploy production unless asked), custom target. Placeholders only.
* `src/cleanroomsdk/kit/templates/bundle/README.md`: identical copy, so every generated kit's `bundle/` ships it; `pyproject.toml` artifacts add `src/cleanroomsdk/kit/templates/**/*.md`; `tests/unit/test_kit.py` expects `bundle/README.md`.
* Root `README.md`: "Deploying the bundles" links each README in deploy order; override step 4 says production targets validate without `--strict`.
* `basic_clean_room/README.md`: Genie Code question table and a custom-target subsection.
* New `tests/contract/test_bundle_readmes.py`: every folder with a `databricks.yml` needs a `README.md` naming each target as `` `<target>` ``, mentioning `variable-overrides.json` and Genie Code (scans `CLEANROOMSDK_SCAN_ROOT` so `basic_clean_room` is covered); plus a helper test on synthetic gaps.
* `PROJECT_MEMORY.md`: pointer to the bundle READMEs and test; two new "things that bite" (strict validate on production targets; `room_ops_render` needs every manifest variable).

## Findings and decisions
* `--strict -t dev` gives `Validation OK!` for all four bundles; `tst`/`prd` (non-strict) give exactly two root-path warnings.
* A scratch custom target (repo untouched) with its own `root_path` still warns under `--strict` (run-as identity not in bundle permissions; with a `permissions` block, folder permissions not declared). Decision: document non-strict validation for production and custom targets; no strict-clean recipe is claimed.
* `python -m cleanroomsdk.runs.room_ops_render` fails with `A01 unresolved variables` unless every manifest `${var.*}` is passed; documented in the room_ops README.
* The README test was checked on a scratch copy with one README removed and one target un-named: it failed with exactly those two problems.

## Results
547 tests pass (`scripts/run_tests.sh`), wheel contains `cleanroomsdk/kit/templates/bundle/README.md`. Committed and pushed on 2026-12-29; local-only files (`PROJECT_MEMORY.local.md`, every bundle's `.databricks/` override folder, `dist/`, `.build-status/`) stay ignored and untracked.

## Files
`bundles/room_infra/README.md`, `bundles/room_ops/README.md`, `bundles/collaborator_kit/README.md`, `src/cleanroomsdk/kit/templates/bundle/README.md`, `README.md`, `basic_clean_room/README.md`, `pyproject.toml`, `tests/unit/test_kit.py`, `tests/contract/test_bundle_readmes.py`, `PROJECT_MEMORY.md`, `docs/sessions/INDEX.md`, `docs/sessions/2026-12-28_customer-neutral-sanitize.md`.
