# Session 02 (wave 1-1): Run context, hashing and live snapshot

Date: 2026-12-09 · Run: 118816615249171 (job 728432313155127, task w1-1_session) · Mode: edit · Branch: `mg-clean-rooms-sdk-build`

## Scope
Implement RunContext, canonical hashing and LiveSnapshot.read() with recorded fixtures (L300 §3.1).

## Changes
- `src/cleanroomsdk/util/hashing.py`: `canonical_json(obj)` (sort_keys, `(",", ":")` separators, `default=str`) and `sha256_of(obj)`. `bytes`/`str` are hashed as-is; anything else is hashed via canonical JSON.
- `src/cleanroomsdk/util/retry.py`: `retry(fn, *, attempts=5, base=2, cap=32, jitter=0.2, retry_on=is_retryable, sleep=time.sleep, rand=random.random)`. The delay before retry n (0-based) is `min(cap, base**n)` ± jitter. `is_retryable` returns true for the SDK errors `TooManyRequests`, `TemporarilyUnavailable` and `InternalError`, for any HTTP 429/5xx status (`status_code`, `http_status` or `response.status_code`), and for `error_code` values such as `TEMPORARILY_UNAVAILABLE`. When attempts run out, the last error is re-raised.
- `src/cleanroomsdk/util/__init__.py`: re-exports.
- `src/cleanroomsdk/context.py`: `RunContext(target, catalog, room, run_id=new_run_id(), client_factory=WorkspaceClient, logger)`.
  * The client is created lazily, on first use of `ctx.w`.
  * `run_id` is `yyyymmddThhmmssZ-<6 hex>`, in UTC.
  * Path helpers under `/Volumes/<catalog>/cleanrooms/<room>/`: `run_dir`/`runs_path`, `plans_path(plan_id)`, `approvals_path(plan_id)`, `evidence_path(run_id)` and `kits_path(alias)`. Each path part is validated (no `/`, `.` or `..`).
- `src/cleanroomsdk/room/snapshot.py`: `LiveSnapshot` (frozen) with `room`, `assets`, `rules`, `grants`, `output_catalog`, plus `read(w, room_name, retry_opts=None)`, `from_raw`, `to_dict` / `from_dict` (versioned) and `sha256()`.
  * Volatile fields removed: `created_at`, `updated_at` and `status` on the room; `added_at` on assets; `created_at` on rules.
  * `output_catalog` is moved out of the room into its own field.
  * Sorting: assets by `(asset_type, name)`, rules by `rule_id`, grants by principal (privileges sorted and merged per principal). Scalar lists such as runner aliases are sorted, and collaborator lists are sorted by alias.
  * An absent room (`NotFound` on `clean_rooms.get`) gives `room=None` and skips the other reads.
  * Grants are read with `w.grants.get("CLEAN_ROOM", room)` and follow `next_page_token`.
  * Retryable errors that persist raise `RemoteError` (exit 40). Other errors, such as `PermissionDenied`, propagate unchanged.
- `src/cleanroomsdk/room/__init__.py`: exports `LiveSnapshot`.
- `tests/fixtures/live/{absent_room,empty_active_room,room_with_assets}.json`: raw `.as_dict()` payloads shaped from the authoritative spike report `docs/research/2026-12-09_sdk_spike_1209080189a3.md` (room in section a, grants in section d, etag in section f). `room_with_assets` has 2 assets (a notebook and a table), 1 rule, 2 grants and an output catalog.
- `tests/unit/test_snapshot.py`: 17 test functions (22 test cases with parametrization), all offline, using a stub `FakeWorkspaceClient`.

## Decisions
- The snapshot keeps `remote_detailed_info.creator` and `central_clean_room_id`, following the plan's known issues. A room recreated under the same name changes the hash, which the tests check.
- The snapshot keeps the asset `status`, per L300 §3.1. Only the room's `status` is volatile, per plan task 4. A change such as ACTIVE -> PERMISSION_DENIED changes the hash.
- `from_dict` re-normalizes its input, so a hand-edited or reordered `--snapshot` file (session 08 offline mode) gives the same hash.

## Checks
- `pytest -q tests/unit/test_snapshot.py` in a /tmp copy (same method as run_tests.sh): **22 passed**. `scripts/run_tests.sh tests/unit/test_snapshot.py` also exited 0, but that script runs its default test folders too, so its count (35) is not this file's count.
- Acceptance criteria:
  * An unchanged re-read gives an identical hash, for all 3 fixtures.
  * Changing only volatile fields or list order leaves the hash unchanged. Changing an asset etag, asset status, grant, rule, output catalog or `central_clean_room_id` changes it.
  * The plan asked for at least 8 tests; there are 22.
- Full `scripts/run_tests.sh` (wave working tree): 165 passed and 1 failed. The failure is `tests/unit/test_approval.py::test_gate_policy_from_manifest` (ManifestError A01: unresolved variables in an example manifest). That test belongs to session 04, which is running in parallel, so it is not mine to fix. It may resolve when session 04 finishes, or it may need example variables from session 11's area.
- Fixture JSON parses. No live APIs were called and no rooms were created.
- `bundle validate`: not applicable, because no bundle YAML was touched.

## Notes for other sessions
- Session 04 (approval staleness check): `LiveSnapshot.read(w, room).sha256()`.
- Session 06 (diff): `snapshot.room` is the normalized `CleanRoom.as_dict()` without `output_catalog`, which is in `snapshot.output_catalog`. Assets keep their nested `notebook.etag` / `jar_analysis.etag`.
- Sessions 13 and 14 list a "`FileStore`/volumes util" from session 02. That utility is **not** in session 02's manifest scope or plan tasks, so this session did not build it, because the manifest scope takes priority. Whoever plans those sessions must give the volumes util an owner. Session 02 owns `util/**`, so it could be added as a follow-up there.

## Files modified
`src/cleanroomsdk/context.py`, `src/cleanroomsdk/util/__init__.py`, `src/cleanroomsdk/util/hashing.py`, `src/cleanroomsdk/util/retry.py`, `src/cleanroomsdk/room/__init__.py`, `src/cleanroomsdk/room/snapshot.py`, `tests/unit/test_snapshot.py`, `tests/fixtures/live/absent_room.json`, `tests/fixtures/live/empty_active_room.json`, `tests/fixtures/live/room_with_assets.json`
