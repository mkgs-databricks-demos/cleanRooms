# Session 06 (wave 1-2): Diff and deterministic plan

Run 118816615249171 (job 728432313155127, task w1-2_session) · mode edit · branch `mg-clean-rooms-sdk-build` · 2026-12-09

## Scope
Implement FIELD_CLASS, diff, ordered actions, plan_sha256 and plan.json/plan.md rendering (L200-B, L300 §3.2-§3.3).

## Changes
* `src/cleanroomsdk/room/plan.py` (new)
  * `Action` (seq, phase, op, type, name, rank, field_class, destructive, detail, note) and `Plan` (plan_version, plan_id, created_at, room, target, author, manifest_sha256, live_snapshot_sha256, room_exists, allow_destructive, fixed_settings, fixed_drift, actions, destructive_actions, warnings, plan_sha256).
  * `order_actions`: sorts by (phase, asset_rank, type, name, op) and numbers the actions 1..n. Phases: 0 create_room, 1 room_update, 2 assets, 3 output_catalog, 4 rules, 5 grants. Within one key, remove runs before add.
  * `compute_plan_sha256` = sha256(manifest_sha256 + live_snapshot_sha256 + canonical(actions) + "true"/"false"). `plan_id`, `created_at` and `author` are not hashed.
  * `to_json()` is byte-stable (sorted keys, indent 2, trailing newline). `from_json/from_dict` recompute plan_sha256 and reject an edited plan.json (for session 07).
  * `to_markdown()`: header, then "Settings you can't change later" (fixed settings, live value, match/DRIFT), then "Destructive actions" (WARNING block, applied or NOT applied), then actions by phase, then warnings.
  * `write_plan(plan, write_text)` writes plan.json and plan.md first and then raises `FixedDriftError` (exit 20) if there is fixed drift.
  * `applicable_actions()`: destructive actions only when `allow_destructive`.
* `src/cleanroomsdk/room/diff.py` (new)
  * `FieldClass` enum and the single `FIELD_CLASS` table (L300 §3.2). Every action's class and destructive flag comes from it.
  * `compute_plan(manifest, snapshot, author, allow_destructive=False, *, creator_global_metastore_id=None, target=None, notebook_exporter=None, created_at=None) -> Plan`.
  * Fixed drift: name, cloud, region, egress (mode + sorted FQDN allowlist), package provider, collaborators (alias set; metastore id; email when both sides carry it). Drift is reported, never turned into actions.
  * Room: absent room gives `create room` with the `build_clean_room` request as detail; existing room gives one `update room` for changed owner/comment/enable_shared_output.
  * Assets: desired from `builders.build_assets`; only assets owned by the creator alias are diffed (partner assets are never removed). Add, remove (destructive), local_name change (remove + add, both destructive), update (runners, partitions, JAR fields; notebook content via sha256 when an exporter is given; "approvals reset" note).
  * Output catalog: create-once; another live name is a warning, not a change.
  * Rules: add / delete (destructive). Packaged rules raise ManifestError via `builders.build_rules`.
  * Grants: per principal one `grant` (adds) and one destructive `revoke`; the room owner is never revoked.
* `tests/unit/test_diff.py` (new): 34 tests (incl. 5 golden cases, 5 parametrized fixed fields).
* `tests/golden/plans/{create_from_scratch,no_op,add_asset,remove_asset,fixed_drift}.plan.{json,md}` (new, 10 files). Regenerate with `CRSDK_UPDATE_GOLDEN=1`.

## Decisions and assumptions
* `creator_global_metastore_id` is required only to plan a create (session 05's builder needs it); for an existing room it is optional and, when given, also checked as fixed. Callers (08/07) pass `w.metastores.summary().global_metastore_id`.
* Live notebook assets may carry the file extension (`overlap.ipynb`, as in session 02's fixture) while builders name them by stem; the diff matches notebooks by stem and records `live_name` on updates. Session 07 should use `detail.live_name` when present.
* Without a `notebook_exporter`, notebook content is not compared (a re-plan stays a no-op). Fields the live API does not return (description, environment_version) are only compared when present on both sides.
* `enable_shared_output` is read top-level or from `remote_detailed_info` (session 02 fixture places it there).
* `destructive_actions` is a list of `{seq, op, type, name}`; the approval gate only uses its length.
* `room/__init__.py` is owned by session 02, so diff/plan are not re-exported there; import `cleanroomsdk.room.diff` / `cleanroomsdk.room.plan` directly.

## Checks
* `scripts/run_tests.sh` (wave working tree): 268 passed, 1 failed. `tests/unit/test_diff.py`: 34 PASSED (golden files compared byte for byte, no regeneration).
* The one failure is `tests/unit/test_runs.py::test_pin_etag_from_manifest` (session 14, running in parallel; `CleanRoomAsset.__init__() missing ... 'asset_type'` in its fake). Not in session 06 scope.
* Acceptance: same inputs give byte-identical plan.json (test_same_inputs_byte_identical, test_live_order_does_not_change_plan); golden tests pass; fixed-field change raises FixedDriftError with exit code 20 after plan.json/plan.md were written (test_fixed_drift_exit_20_after_render).
* Approval gate compatibility: `plan_field` reads plan_sha256, live_snapshot_sha256, plan_id, author, created_at, room, destructive_actions from both Plan and its dict.
* No YAML touched, so no `bundle validate`. No live APIs called, no rooms created.

## Requests for other sessions
* Session 14: `test_pin_etag_from_manifest` fails in the full suite (see above).
* Session 07 (apply): load with `Plan.from_json`, iterate `plan.applicable_actions()`, use `detail` (create room request; asset_type/local_name/runners; grant add/remove; rule_id) and `live_name` for notebook updates.
* Session 08 (CLI): call `compute_plan(...)` then `write_plan(plan, store_writer)`; map `FixedDriftError` to exit 20.

## Files modified
* `src/cleanroomsdk/room/diff.py`, `src/cleanroomsdk/room/plan.py`, `tests/unit/test_diff.py`, `tests/golden/plans/*` (10 files)
