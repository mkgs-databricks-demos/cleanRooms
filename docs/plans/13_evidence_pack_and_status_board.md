# Session 13: Evidence pack and collaborator status board

Wave 1-3 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-09

## Scope
Implement `evidence` (L200-E evidence pack) and the collaborator status board (L200-D "Status loop back to the creator"), moved into Build 1 by decision D2. Expose CLI registration through the shared contract; session 08 wires it.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md`, `docs/design/L200-E_verify_evidence.md` (Evidence pack), L200-D (status loop), L300 §3.1 (snapshot), §4 (approval file), §5 (task-run evidence fields), `docs/plans/INDEX.md` D2, D5.
- Deterministic core, Python 3.11+, `databricks-sdk>=0.172.0`; exit codes from `errors.py`.
- Unit tests never touch the network: recorded `.as_dict()` fixtures / fake client. Run tests with `scripts/run_tests.sh`.
- This edit session must not call live APIs.
- **CLI contract (shared with 08, 12, 14, 15):** `src/cleanroomsdk/evidence/cli.py` defines `register(subparsers)` adding `evidence` (`--room`, `--run-id`, `--catalog`, `--include-audit/--no-include-audit`) and `status` (`--room`, prints the board, `--json`). Handlers return `int` exit codes.

## Known issues
- `system.access.clean_room_events` is Public Preview and may be unreadable by the run-as user: record `events.parquet` as `skipped` with the reason, never fail the pack for it. Same for `system.access.audit`.
- Output catalog may be missing on the dev workspace (D4 quota): task-run output fields still come from `clean_room_task_runs`.
- `CleanRoomRemoteDetail` (spike run 5): `creator` is output-only; collaborator entries carry `invite_recipient_email`, `organization_name`, `global_metastore_id`. Collaborator "joined" state must be derived from what the API exposes (e.g. the partner side room / assets contributed by that alias); document the rule you use.

## Tasks
1. `evidence/exporters.py`: one function per artifact in the L200-E table (`manifest.resolved.yml` + hash, `preflight_report`, `plan.json/.md` + `approval.json`, `room_snapshot.json`, `assets.json` with etags and review history, `revisions.json`, `task_runs.json`, `jar_udfs.json`, `grants.json`, `events.parquet`, `audit.parquet`, `verify_report.json` when present). Each returns `(name, bytes | None, status, reason)`.
2. `evidence/pack.py`: `write_pack(ctx, manifest, room, run_id) -> Path` to `/Volumes/<catalog>/cleanrooms/<room>/evidence/<run_id>/` via the injected `FileStore`; never overwrite an existing run folder (error); `summary.md` lists every artifact with its sha256 and flags runs present in `task_runs.json` but not in events/audit (and vice versa).
3. `evidence/status.py`: `status_board(w, manifest, room) -> list[CollaboratorStatus]` per alias: invited, joined, assets contributed (count + names), `CSP_MISMATCH`, pending reviews; render as markdown table and JSON (`status_board.json` inside the pack).
4. `evidence/cli.py`: the `register` contract.
5. Tests `tests/unit/test_evidence.py` and golden `tests/golden/evidence_summary.md` (structure only, hashes masked): complete pack from fixtures, skipped system tables, immutability error, status board with one joined partner.

## Acceptance Criteria
- [ ] Unit tests and the golden summary test pass with no network.
- [ ] Every artifact name in L200-E appears in `summary.md` (present or `skipped: <reason>`).
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/evidence/**`
- `tests/unit/test_evidence.py`
- `tests/golden/evidence_summary.md`

## Dependencies
- Session 02: `RunContext`, `LiveSnapshot`, hashing, `FileStore`/volumes util.
- Session 04: approval file contract.
- Session 06: `Plan` rendering.
