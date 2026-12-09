# 2026-12-09 — Build 1 replan for the expanded scope

Matthew Giglia | Field Engineering · Genie Code interactive session

## Problem
Owner decisions D1–D7 (committed in `b655d53`) moved the collaborator kit, verify, evidence/status board, copy-out and the `cleanroom-operator` skill into Build 1, dropped groups for principal lists, and set a new done bar. The 10-session plan no longer covered that scope.

## Changes
- New sessions: 11 manifest schema 1.2 (wave 1-0), 14 copy-out + `bundles/room_ops` (1-2), 13 evidence + status board (1-3), 12 collaborator kit, 15 verify, 16 operator skill (1-4).
- Kit moved from session 07 to 12. Session 08 wires every command; sessions 12–15 expose `register(subparsers)`.
- Plans 01, 03, 04, 05, 07, 08, 09, 10 updated for D1 (job-parameter approval), D3 (principals), D4 (`skipped_quota` output catalog / copy-out skip), D5 (8-step cycle), D6 (room sweep), D7 (`run_as` variable).
- Converge session 10: 5 attempts, 180 minutes; gate reads `cycle_result.json`.
- `README.md` status table and `docs/plans/INDEX.md` wave map updated.

## Decisions (accepted by the owner)
- D5 step 4 "verify" = the L200-E negative-test suite, dev subset (V03/V07 not applicable on dev; V04/V05 may be skipped on the catalog quota).
- Schema 1.2 names: `clean_room.owners` (first = room owner, others get MANAGE), `approval.approvers`; other roles come from grants.

## Checks
- `waves_manifest.validate_manifest` and `authorizations.validate_authorizations`: no errors, no warnings.
- Script cross-check: INDEX rows match manifest titles, modes and dependencies; plan headers, owned paths and dependencies match; no within-wave path overlap; dependencies only on earlier waves.

## Risks
- Unattended sessions may refuse `bundle run` of a job that changes grants; session 10's integration job grants on its own test room. If it stops `blocked`, the owner runs the job once.

## Files
`docs/plans/INDEX.md`, `docs/plans/waves.json`, plans 01, 03–05, 07–10, new plans 11–16, `README.md`.
