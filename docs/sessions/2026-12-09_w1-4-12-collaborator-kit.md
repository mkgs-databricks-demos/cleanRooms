# Wave 1-4 · Session 12 · Collaborator kit (bundle and notebook mode)

Build run 118816615249171 · branch `mg-clean-rooms-sdk-build` · mode `edit` · 2026-12-09

## Scope
Plan `docs/plans/12_collaborator_kit.md` (L200-D, D2): kit generator, partner-side `collaborator preflight / plan / apply / review` reusing builders and the apply engine, bundle-mode template, notebook-mode notebook, `kit.cli.register` contract, unit tests. No live API calls.

## Changes
* `src/cleanroomsdk/kit/partner.py`: `partner_room_name` (`<room>_<alias>` with `--same-metastore`); `partner_manifest` adapts `CollaboratorManifest` to a `ResolvedManifest` with the partner alias as `creator_alias`, so `builders` produce `<alias>.<schema>.<object>` names and `diff_assets` skips the creator's assets. `collaborator_preflight` (K01 visible, K02 ACTIVE, K03 not CSP_MISMATCH, K04 alias, K05 owner or MANAGE, K06 assets build and are readable). `collaborator_plan` reuses `diff_assets`, `diff_output_catalog`, `diff_grants`, `order_actions`, `compute_plan_sha256` and `Plan`; it never diffs the room's fixed settings, owner or comment (creator-owned). `collaborator_apply` calls `room.apply.apply_plan` unchanged (staleness check, run_record, idempotent re-run, `skipped_quota` on the catalog quota). `list_pending_reviews` / `collaborator_review` use `create_clean_room_asset_review` with `NotebookVersionReview` / `JarAnalysisVersionReview`, refuse the author's own assets and a reject without comment, and re-read the etag afterwards.
* `src/cleanroomsdk/kit/generator.py`: `generate_kits(ctx, manifest, store=None, aliases=None) -> list[PurePosixPath]` writes per alias to `RunContext.kits_path(alias)`: `README.md`, `cleanroom.collaborator.yml` (pre-filled room_name, alias, default output catalog), `bundle/` (packaged template + manifest copy), `notebook/collaborator_setup.ipynb`. Templates are read with `importlib.resources`.
* `src/cleanroomsdk/kit/cli.py`: `register(subparsers)` adds `collaborator` with `generate`, `preflight`, `plan`, `apply`, `review`; handlers return int exit codes.
* `src/cleanroomsdk/kit/__init__.py`, `src/cleanroomsdk/kit/templates/collaborator_setup.ipynb` (widgets only; Python API, not shell), `src/cleanroomsdk/kit/templates/bundle/**`.
* `bundles/collaborator_kit/databricks.yml` + `resources/collaborator_apply.job.yml`: variables `room_name`, `alias`, `catalog`, `collaborator_manifest`, `same_metastore`, `run_as` (D7), `cleanroomsdk_wheel`; `dev` target with defaults; job = preflight then apply via `python_wheel_task`.
* `tests/unit/test_kit.py`: 15 tests with an in-memory fake.

## Decisions
* Partner-side gate: `collaborator_gate` returns `GateResult(approval="not_required", source="collaborator")`. The creator's approval policy governs the creator's room; the partner's own run is its consent (L200-D). Destructive actions still need `--allow-destructive`.
* The bundle template lives twice (repo `bundles/collaborator_kit/` for `bundle validate`, packaged `kit/templates/bundle/` for the wheel). `test_packaged_bundle_matches_repo_bundle` fails if they drift.

## Checks
* `scripts/run_tests.sh`: 388 passed, exit 0 (includes `tests/unit/test_kit.py`; first run of the kit tests had 3 failures from a string workspace id in test vars, fixed in the test).
* `databricks bundle validate --strict -t dev` in `bundles/collaborator_kit`: Validation OK.
* Notebook template: valid nbformat 4 JSON, 9 cells, no `hls_fde_dev`, `crsdk_`, `@`, room or alias (also asserted in a unit test).
* Built wheel contains all kit modules and the three template files.

## Notes for other sessions
* Session 08: call `cleanroomsdk.kit.cli.register(subparsers)`; handlers take `client_factory` (and `store` for generate/apply) keyword overrides for tests.
* Session 10 (wave 1-5): notebook mode runs on the partner side with `same_metastore=true`; `collaborator review --room <room> --alias partner_a --same-metastore --asset overlap --decision approve --comment ...` approves from the partner securable.
* Request to session 11 / owner: `load_manifest` keeps a CLI `--var partner_a_workspace_id=<digits>` as a string (`_typed` only coerces JSON literals true/false/null/list/object), which fails the integer `workspace_id` schema. The `examples/README.md` CLI line passing that var may hit this; not verified here.

## Files modified
`src/cleanroomsdk/kit/{__init__,cli,generator,partner}.py`, `src/cleanroomsdk/kit/templates/collaborator_setup.ipynb`, `src/cleanroomsdk/kit/templates/bundle/databricks.yml`, `src/cleanroomsdk/kit/templates/bundle/resources/collaborator_apply.job.yml`, `bundles/collaborator_kit/databricks.yml`, `bundles/collaborator_kit/resources/collaborator_apply.job.yml`, `tests/unit/test_kit.py`.
