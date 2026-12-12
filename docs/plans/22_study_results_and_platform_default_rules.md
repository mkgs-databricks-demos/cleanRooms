# Session 22: study_results provisioning and platform default auto-approval rules

**Build 2, wave 2-1 · mode: edit · depends on: —**

## Inputs
* Held-over P1-4 (`docs/sessions/2026-12-11_build1-premerge-fixes.md`): copy-out relies on a hand-made `<catalog>.study_results`.
* Wave 2-0 finding: every new room gets a platform default auto-approval rule about 100 ms after creation (one per side of a self-invite: the other collaborator is the author, the rule owner is the runner). This is documented: "Auto-approval is the default for notebooks uploaded by another collaborator when you are the designated runner." The SDK reports it as `unmanaged_auto_approval_rule` and leaves it (D8).

## Work
1. **P1-4:** Bundle 1 provisions `<catalog>.study_results` as a schema resource (default; the owner can switch it off with a variable). Copy-out targets use `${resources.schemas.*}`.
2. **Default rules:** classify a rule as `platform_default` when it is created within a short window of the room and matches the default shape. Plans and the evidence pack list it separately from undeclared rules. Nothing is ever deleted (D8). Removing a default rule stays a manual, approved action, and the runbook says how.
3. `integration_dev` job: expose the evidence warehouse id as a job parameter for session 21.

## Done when
* `bundle validate --strict -t dev` passes for `bundles/room_infra`; the schema resource exists after deploy.
* Unit tests: default-rule classification on recorded rule lists; plan output and evidence `summary.md` show it. `scripts/run_tests.sh` exits 0.
