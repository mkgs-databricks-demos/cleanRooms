# 2026-12-09 — Build 1 readiness review (Genie Build Waves)

## Goal
Review the repo before the first Build Waves run of Build 1 (waves 1-0..1-5) and fix what would block it.

## Findings
| # | Finding | Impact | Resolution |
|---|---|---|---|
| 1 | The `cleanRooms` Git folder had **no Git CLI access** (`git_cli_enabled: false`). | The wave integrator stages by path and runs `git ls-remote`; every wave commit would fail. | The owner enabled Git CLI on the folder (verified `git_cli_enabled: true`, `git status` works). Paths in `waves.json` and the vars file stay unchanged. A temporary clone `cleanRooms-build` was made first and is no longer needed. |
| 2 | Uncommitted `basic_clean_room/` changes and the untracked run-5 spike report. | The integrator would have seen strays. | The owner committed and pushed them (`ddbf2b5`). |
| 3 | `skills_catalog` was `TBD_CATALOG`. | Setup could not publish the runner and integrator skills. | `<catalog>.dev_<user>_build_waves` (shared with the other instances; owner decision). |
| 4 | The P2 glob `docs/research/*_sdk_spike.md` matches only run 3, where probes a, f and g failed. | Sessions could read the failed run as authoritative. | Superseded note on the run-3 file pointing to run 5 (`2026-12-09_sdk_spike_1209080189a3.md`); plan 05 and the builder skill name run 5. |
| 5 | Stale references to `docs/build/` (does not exist; `.gitignore` `build/` would also ignore it). | Builder skill told sessions to read `docs/build/waves/`. | Builder skill, `docs/plans/INDEX.md` and README now point at `docs/plans/` and `docs/research/`. |
| 6 | Monitor | The external review agent runs the build at level 4 (owner decision). | `monitor_principal` = the monitor service principal (`<service-principal-application-id>`), `monitor_job_level` = `CAN_MANAGE_RUN` in the vars file. |

## Checks
* `waves_manifest.validate_manifest` and `authorizations.validate_authorizations`: 0 errors, 0 warnings.
* Session 10 tier-1 approvals: `bundle.deploy` on `bundles/room_infra` and `jobs.run_now` on `integration_dev`.
* P1 (`docs/research/dev_setup_report.md`) and P2 are done on the branch.

## Open (owner)
* Confirm decisions D1–D7 in `docs/plans/INDEX.md`.
* Deploy the instance from the web terminal with `scripts/deploy_instance.py` (check-only first), then run setup with `run_smoke=true`, then hand the build to the external review agent.
* Probe g (packaged room consumer run) still needs a second metastore; Build 1 does not depend on it.
* No session owns `src/cleanroomsdk/manifest/rules.py`, so the "no auto-approval rules in packaged rooms" validation rule (spike probe c) is not in Build 1 unless a plan adds it.

## Files modified
* `docs/plans/build-waves.vars.json`, `docs/plans/05_desired_state_builders.md`, `docs/plans/INDEX.md`
* `docs/research/2026-12-09_sdk_spike.md` (superseded note)
* `skills/cleanroomsdk-builder/SKILL.md`, `README.md`
* this summary, `docs/sessions/INDEX.md`
