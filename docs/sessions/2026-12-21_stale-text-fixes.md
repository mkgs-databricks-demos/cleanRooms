# 2026-12-21: stale text fixes (interactive)

Branch `mg-genie-jar-analysis-demo` (no PR yet).

## Problems
* The kit README template (`kit/generator.py`) and the K01 preflight message (`kit/partner.py`) told the partner to "accept the invitation". There is no invitation step: an invited collaborator's room appears in its metastore once the creator creates it.
* `skills/cleanroom-operator/scripts/explain_exit.py` and the operator skill's exit-code table said "retry" for exit 40, but "Caller collaborator is not permitted to run this notebook" also exits 40 and is a room rule.
* `PROJECT_MEMORY.md` open items and "Branches to merge" were out of date after PR #7.

## Changes
* `src/cleanroomsdk/kit/generator.py`: README step 1 now says there is nothing to accept and how to check the room is visible.
* `src/cleanroomsdk/kit/partner.py`: the K01 detail points at the sharing identifier instead of an invitation.
* `skills/cleanroom-operator/scripts/explain_exit.py`, `skills/cleanroom-operator/SKILL.md`: exit 40 = retry once; do not retry "not permitted" errors.
* `docs/design/L100_clean_rooms_sdk.md`: §1 (kit purpose) and §6 (collaborator bundle "accepts the room") corrected; new §8a correction-log entry dated Dec 21, 2026.
* `tests/unit/test_kit.py`, `tests/unit/test_operator_skill.py`: assertions for both texts.
* `PROJECT_MEMORY.md`: PR #7 / `main` = `8c9b381`, fixed items marked fixed, branches to merge, Genie One sandbox question.

Already correct, unchanged: `skills/cleanroom-collaborator/SKILL.md` passes `--param min_cell_size=11` and treats "not permitted" as a room rule.

Not done: re-copying ``<catalog>`.study_results.overlap_counts` (a data step) and retargeting the build job and `waves.json` (Build 3 start).

## Later the same day: second metastore for tst
* New `docs/plans/P4_tst_second_metastore.md` (named P4: Build 3 already uses P3 for the Genie One skills spike) and read-only `setup/verify_second_metastore`: environments (creator `the dev workspace` values read live; us-west-2 values from the owner, to verify), verify-first list, proposed tst targets (D20 run-as user on the dev workspace, not applied) and a run order ending 2026-12-24 before the 2026-12-26 grant expiry.
* `docs/plans/INDEX.md` (wave 2-3), plan 26 (status note) and `PROJECT_MEMORY.md` point to it. No bundle YAML changed.

## Validation
`pytest -m "not integration" tests/unit tests/contract tests/integration` from a `/tmp` copy: 535 passed. `grep "accept the invitation"` outside `docs/` finds only the new negative assertions. A repo-wide grep for "invitation" / "accept(s) the room" (excluding `docs/sessions/`) finds only correct text: the two L100 corrections and the live scripts' "no invitation to click".
