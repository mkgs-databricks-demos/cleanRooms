# Session 22 (wave 2-1): study_results provisioning and platform default auto-approval rules

Build 2 · run 430887185384271 · mode edit · branch mg-clean-rooms-sdk-build · 2026-12-12

## Problems

* P1-4: copy-out relied on a hand-made `<catalog>.study_results` schema.
* Wave 2-0: every new room gets a platform default auto-approval rule (one per side of a self-invite), which plans reported only as a generic `unmanaged_auto_approval_rule`.
* Session 21 needs a job parameter for the evidence warehouse.

## Changes

* `src/cleanroomsdk/room/default_rules.py` (new, pure): `classify_rule` / `classify_rules` mark an undeclared live rule `platform_default` when it has the default shape. That means author and runner aliases are both room collaborators and differ, there is no `author_scope`, and the rule owner (when reported) is the runner. When both times are known, the rule must also be created within `DEFAULT_WINDOW_MS` (60 s) of the room (`basis: shape+timing`). Otherwise the rule is `undeclared`, with the reason. Also: `warning_for`, `removal_warning` / `REMOVAL_STEPS` (manual, approved removal via `databricks clean-room-auto-approval-rules delete <room> <rule_id>`), `summary_section` (Markdown for the evidence `summary.md`) and `collaborator_aliases(room)`.
* `src/cleanroomsdk/room/diff.py`: `diff_rules` classifies undeclared rules. Warnings are `unmanaged_auto_approval_rule (platform_default): ...` first, then `unmanaged_auto_approval_rule (undeclared): ...`, then one `auto_approval_rule_removal: ...` note. Nothing is ever deleted (D8), and rule warnings do not feed `plan_sha256`. `UNMANAGED_RULE_WARNING` now comes from `default_rules`.
* `bundles/room_infra/resources/storage.yml`: new schema resource `study_results` (`${var.catalog}` / `${var.study_results_schema}`).
* `bundles/room_infra/databricks.yml`: new variables `study_results_schema` (default `study_results`) and `evidence_warehouse_id` (default empty; dev = `24087b85239cacac`, which I confirmed exists via the SQL Warehouses API as Serverless Starter Warehouse).
* `bundles/room_infra/resources/cleanroomsdk_integration_dev.job.yml`: new job parameters `warehouse_id` (passed as `--warehouse-id`) and `copy_out_to` (`${resources.schemas.study_results.catalog_name}.${resources.schemas.study_results.name}`).
* `tests/unit/test_default_rules.py` (new): classification on recorded rule lists (shape+timing, shape only, late rule, ISO times, five non-default shapes), ordering, `summary_section`, and plan warnings / `plan.md`.

## Decisions and plan conflicts

* Plan says the owner can switch the schema off with a variable. Bundles cannot make a resource conditional on a variable, so the schema is always provisioned and only its name is a variable. Opting out means removing the block in a target-specific copy (noted in `storage.yml`).
* `LiveSnapshot` (session 02, not mine) drops `created_at` from rooms and rules, so the plan classifies by shape only. The evidence pack holds raw payloads and can use shape+timing.
* Warnings keep the D8 prefix so `test_diff.py::test_undeclared_rule_is_warned_not_deleted` and the demo runbook term still match.
* In development mode the provisioned schema name is prefixed (`dev_<user>_study_results`), while `run_dev_cycle.py` still copies to `<catalog>.study_results`. The `copy_out_to` parameter exposes the bundle-managed name, but nothing consumes it yet (see requests).

## Checks

* `bundle validate --strict --target dev` in `bundles/room_infra`: Validation OK.
* `scripts/run_tests.sh tests/unit/test_default_rules.py tests/unit/test_diff.py`: exit 0.
* Full `scripts/run_tests.sh`: exit 1. The 3 reported failures are all in session 23's files: `tests/unit/test_manifest_1_3.py::test_1_2_rejects_data_residency`, `tests/unit/test_schema.py::test_schema_version_1_2` and `test_negative_cases_rejected[unknown schema version]`. They come from the schema 1.3 work, which was still in progress when I ran the suite. With those three excluded, `run_tests.sh` exits 0. I only saw exit codes, not test counts.
* Session 21 has added `--warehouse-id` to `tests/integration/run_dev_cycle.py` (argument present at line 456 when checked), so the new task parameter is accepted.

## Requests

* Session 25 (`src/cleanroomsdk/evidence/pack.py`): add `default_rules.summary_section(default_rules.classify_rules(rules, aliases=default_rules.collaborator_aliases(room_raw), room_created_at=room_raw.get('created_at')))` to `render_summary` (rules are already read in `collect_artifacts`). Until then, the evidence shows the classification only in `plan.md` / `plan.json`.
* Session 27: pass `--copy-out-to {{job.parameters.copy_out_to}}` from the integration job once `run_dev_cycle.py` accepts it, and make copy-out use it instead of `<catalog>.study_results`. The deploy job and `bundles/room_ops` should also take the target from `${resources.schemas.study_results.*}`.
* Owner: add the `REMOVAL_STEPS` text to the operator runbook (`docs/demo/RUNBOOK.md` OQ 2.7 / L300). Optionally, have `LiveSnapshot` keep rule and room `created_at` outside the hashed snapshot so plans can use shape+timing.

## Files modified

`src/cleanroomsdk/room/default_rules.py`, `src/cleanroomsdk/room/diff.py`, `tests/unit/test_default_rules.py`, `bundles/room_infra/databricks.yml`, `bundles/room_infra/resources/storage.yml`, `bundles/room_infra/resources/cleanroomsdk_integration_dev.job.yml`. Nothing deployed (edit mode); the schema resource exists after the next deploy (wave 2-4).

## Re-validation in run 859924645062431 (already completed)

The owner's fresh run of wave 2-1 (after fix bfde2d4) ran this session again. The session 22 work was already committed in the wave commit bf50cbb (`wave(2-1): 21, 22`). `git status` shows no uncommitted changes in this session's owned paths; the only uncommitted files belong to session 23. Nothing was edited in this run.

* Branch: the Git folder is on `mg-clean-rooms-sdk-build` (checked read-only with runGit status).
* `bundle validate --strict --target dev` in `bundles/room_infra`: Validation OK.
* `scripts/run_tests.sh tests/unit/test_default_rules.py tests/unit/test_diff.py`: 73 passed, exit 0.
* Full `scripts/run_tests.sh`: 477 passed, exit 0. I ran it on a /tmp copy of the working tree that leaves out `.git`, `.build-status`, `dist` and `.databricks` caches, because an in-place run trips on the gitignored `bundles/collaborator_kit/.databricks` cache. `tar` warned that some folders changed while it copied them, because other wave 2-1 sessions were writing at the time. The copy may therefore have missed in-flight edits from session 23. The gate's own run is the authoritative one.

The requests above to sessions 25 and 27 and to the owner still stand.

## Re-validation in run 598033224056625 (already completed, 2026-12-13)

The monitor's fresh run of wave 2-1 (after fix cf72a5c) ran this session again. The session 22 work is still the code committed in bf50cbb. HEAD is cf72a5c. `git status` shows no uncommitted changes in this session's owned paths; the only uncommitted files belong to session 23 (manifest files, `regions.json`, `regions.py`, `tests/unit/test_manifest_1_3.py`). Nothing was edited in this run.

* Branch: the Git folder is on `mg-clean-rooms-sdk-build` (checked read-only).
* `bundle validate --strict --target dev` in `bundles/room_infra`: Validation OK.
* `scripts/run_tests.sh tests/unit/test_default_rules.py tests/unit/test_diff.py`: 73 passed, exit 0.
* Full `scripts/run_tests.sh`: 477 passed, exit 0. As before, I ran it on a /tmp copy of the working tree without `.git`, `.build-status`, `dist` and `.databricks`. I suppressed tar's stderr, so I cannot say whether in-flight session 23 edits were copied. I did not run the suite in place, so the cf72a5c fix for in-place runs was not exercised here. The gate's run is the authoritative one.

The requests to sessions 25 and 27 and to the owner still stand.
