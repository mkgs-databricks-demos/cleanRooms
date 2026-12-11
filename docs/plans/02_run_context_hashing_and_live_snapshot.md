# Session 02: Run context, hashing and live snapshot

Wave 1-1 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Implement RunContext, canonical hashing and LiveSnapshot.read() with recorded fixtures (L300 §3.1).

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200-B (state model); L300 §3.1–§3.2.

## Known issues
- SDK is now 0.173.0 (spike run 2026-12-09); `CleanRoomRemoteDetail` gained/exposes `creator`, `enable_shared_output`, `central_clean_room_id`. Include `creator` in the snapshot; treat `central_clean_room_id` as volatile-but-identifying.
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. `util/hashing.py`: `canonical_json(obj)` (sort_keys, separators=(',',':'), default=str) and `sha256_of(obj)`.
2. `util/retry.py`: `retry(fn, *, attempts=5, base=2, cap=32, jitter=0.2, retry_on=is_retryable)` where `is_retryable` covers HTTP 429/5xx and `TEMPORARILY_UNAVAILABLE`; unit-tested with a fake clock.
3. `context.py`: `RunContext` dataclass (workspace client factory, target, run_id = UTC timestamp + 6 hex, paths for runs/plans/approvals/evidence/kits under `/Volumes/<catalog>/cleanrooms/<room>/`, logger).
4. `room/snapshot.py`: `LiveSnapshot` (frozen) with fields room, assets, rules, grants, output_catalog; `LiveSnapshot.read(w, room_name)` calling clean_rooms.get (absent room → room=None), clean_room_assets.list, clean_room_auto_approval_rules.list, grants.get(securable_type='CLEAN_ROOM'); strip volatile fields (created_at, updated_at, added_at, status on room); sort lists; `.sha256()`; `.to_dict()` / `.from_dict()`.
5. Record JSON fixtures under `tests/fixtures/live/`: absent room, empty active room, room with 2 assets + 1 rule + 2 grants. If `docs/research/*_sdk_spike.md` exists, shape them from its recorded `as_dict()` output.
6. Unit tests with a fake WorkspaceClient (simple stub classes) — no network.

## Acceptance Criteria
- [ ] Unchanged re-read gives an identical hash.
- [ ] Changing only a volatile field does not change the hash; changing an asset etag does.
- [ ] ≥8 unit tests pass via scripts/run_tests.sh.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/context.py`
- `src/cleanroomsdk/util/**`
- `src/cleanroomsdk/room/__init__.py`
- `src/cleanroomsdk/room/snapshot.py`
- `tests/unit/test_snapshot.py`
- `tests/fixtures/live/**`

## Dependencies
- Session 01
