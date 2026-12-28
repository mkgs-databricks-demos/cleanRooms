# Session 37: `cleanroom-runner`, `cleanroom-auditor` and `cleanroom-collaborator` skills

**Build 3, wave 3-2 · mode: edit · depends on: 31, 32, 33; manual prerequisite P3 · owned paths: `skills/templates/cleanroom-runner/**`, `skills/templates/cleanroom-auditor/**`, `skills/templates/cleanroom-collaborator/**`, `tests/unit/test_skill_runner*.py`, `tests/unit/test_skill_auditor*.py`, `tests/unit/test_skill_collaborator*.py`**

## Work
1. `cleanroom-runner`: runs an approved room notebook (`run-notebook` through the channel; pinned etag), waits for the result, runs `copy-out` to the governed schema, and explains the output, including small-cell suppression and why a run failed. Never changes the room or approvals.
2. `cleanroom-auditor`: SQL only, over the session 32 tables and views. Questions it must answer: who approved which plan and when; which notebooks ran, by whom, with what result; which outputs were copied where; whether any run lacks a matching event record; the current status board; evidence for run X with its hashes. Drafts a validation summary that cites run ids and pack hashes. Never writes anything.
3. `cleanroom-collaborator`: for a partner. Walks through the example seed (`examples/demo_oq/seed/partner_a_seed.sql`), the collaborator kit (preflight, plan, apply, review), adding assets with the right names, and reading run errors in the partner's own workspace. Never approves analyses for them. Published to the creator's library and, if P3 step 9 passed, added to a Delta Share for partners on other metastores (`skills publish --share NAME`).
4. Tests per skill: allowed commands (the auditor has none, SQL only), forbidden APIs, and for the auditor, that every table and view it names exists in the session 32 schema definition.

## Done when
* Rendered skills pass `validate_skill` and their tests; `run_tests.sh` passes.
