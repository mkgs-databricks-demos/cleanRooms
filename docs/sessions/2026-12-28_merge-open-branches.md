# 2026-12-28: merge the open branches (interactive)

## Problem
Three pushed branches had no PR: `mg-genie-plan-summary-cli-json`, `mg-genie-jar-analysis-demo` (plus uncommitted stale-text fixes) and `mg-genie-build-3-plans`. `mg-genie-build-3-plans` already used P3 for the Genie One skills spike, so the new second-metastore prerequisite could not also be P3.

## Changes
* Second-metastore prerequisite renamed P3 -> **P4** (`docs/plans/P4_tst_second_metastore.md`) with its references; `docs/README.md` lists Build 3 plans and P1-P4.
* Stale-text fixes of 2026-12-21 committed (`25afe04`).
* Merged as three PRs, in order: #8 plan_summary fix (`09a0c37`), #9 JAR analysis + stale-text fixes + P4 (`209b204`), #10 Build 3 plans (`3d2e0f1`). Each was trial-merged onto `main` in a scratch copy first; 536 tests passed each time.
* PR #9's GitHub conflict resolution dropped the 2026-12-14 `plan_summary` line from `docs/sessions/INDEX.md`; restored in `a1035f5` before merge.
* All feature branches deleted on GitHub, including the already-merged `mg-genie-demo-oq-creator-runner`.
* `PROJECT_MEMORY.md` refreshed (this branch, `mg-genie-project-memory-refresh`).
* Build 3 decisions D13-D19 confirmed later the same day: see [2026-12-28_build-3-decisions.md](2026-12-28_build-3-decisions.md).

## Decisions and notes
* Separate PRs instead of one consolidated branch (owner choice): a `git merge` in the Workspace Git folder is blocked by Genie Code's safety check, as is `git branch -d`.
* Four merged local branches remain in the Git folder; delete them by hand with `git branch -d`.
* Still open: P3 must confirm D14 (Genie One can start a job) and D17 (a second user can switch on a UC skill); re-requesting CREATE CLEAN ROOM (expired 2026-12-26) before P4, running `setup/verify_second_metastore` in us-west-2.

## Files modified
`PROJECT_MEMORY.md`, `docs/sessions/INDEX.md`, this log.
