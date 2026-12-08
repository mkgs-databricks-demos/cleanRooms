# Clean Rooms SDK — L200 Index

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md)

| ID | Component | Wheel module | Job task(s) | Doc |
|---|---|---|---|---|
| L200-A | Manifest & validation | `cleanroomsdk.manifest` | `preflight` | [L200-A](L200-A_manifest_validation.md) |
| L200-B | Plan / apply engine | `cleanroomsdk.room`, `assets`, `governance` | `plan`, `create_room`, `share_assets`, `governance` | [L200-B](L200-B_plan_apply_engine.md) |
| L200-C | Approval gate | `cleanroomsdk.approval` | `approval_gate` | [L200-C](L200-C_approval_gate.md) |
| L200-D | Collaborator kit | `cleanroomsdk.kit` | `create_room` (generate), collaborator bundle (consume) | [L200-D](L200-D_collaborator_kit.md) |
| L200-E | Verify & evidence pack | `cleanroomsdk.verify`, `evidence` | `verify`, `evidence` | [L200-E](L200-E_verify_evidence.md) |
| L200-F | Genie skills | `skills/` | none (interactive) | [L200-F](L200-F_genie_skills.md) |

## Shared conventions
- Python 3.11+, `databricks-sdk` >= 0.172.0.
- Runs as the job's run-as service principal, or as a user from the CLI or a notebook.
- Every command takes `--manifest <path>` and `--target <dev|tst|prd>` and writes `run_record.json` to `/Volumes/<catalog>/cleanrooms/<room>/runs/<run_id>/`.
- Exit codes: 0 ok, 10 validation, 20 fixed-setting drift, 30 approval missing or stale, 40 retryable API error, 50 partial apply.
- The catalog name sets the environment; schema names match across tst/uat/prd.

## Traceability to the L100
| L100 requirement | Covered by |
|---|---|
| Room + up to 9 collaborators from one manifest | A, B |
| Fixed settings protected | A, B |
| Human approval before change | C |
| Partner onboarding | D |
| Negative tests and qualification evidence | E |
| Genie experience without Genie making changes | F |

## Next level
- [L300 specs & Build 1 session plans](L300_clean_rooms_sdk.md)
