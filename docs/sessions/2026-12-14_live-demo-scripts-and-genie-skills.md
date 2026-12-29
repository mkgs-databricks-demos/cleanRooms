# Live demo scripts and Genie Code skills

* Date: 2026-12-13 (ET) / 2026-12-14 (UTC) · interactive Genie Code session (not a build wave) · branch `mg-genie-live-demo` · result: pass, with the partner side not yet verified
* Goal: prepare the live two-party demonstration for 2026-12-14 9:00 ET (creator in this workspace, a collaborator on a second metastore), so a presenter with no clean room or SDK experience can run it, either from terminal copy blocks or by asking Genie Code.

## Problems and root causes

| Problem | Root cause | Resolution |
|---|---|---|
| The first live script assumed knowledge of clean rooms and of the notebook widgets | Written as notes for the author | Rewritten with a glossary and Who / Where / Run / Expect / Say per step, all SDK steps as terminal copy blocks |
| A partner's commands would fail writing run records | Every command writes under `/Volumes/<catalog>/cleanrooms/<room>/`; `_ensure_volume` creates the volume but not the `cleanrooms` schema | Partner setup SQL now creates `<catalog>.cleanrooms`; recorded in PROJECT_MEMORY |
| `python -m venv` failed on serverless | No ensurepip in the image | Plain `pip install <Git folder>`; `cleanroomsdk` lands on the PATH and auth comes from the environment |
| The operator skill cannot drive the partner side | Its command table limits `cleanroomsdk collaborator` to "explain only; the partner runs it" | Draft `cleanroom-collaborator` skill; each side keeps only its own skill on |
| Genie Code would offer to retry the creator's refused run | `explain_exit.py` maps exit 40 to "retry"; the runner refusal also exits 40 | Script and skills README say the refusal is a room rule, not transient |
| `databricks current-user me` fails in a shell | The CLI refuses non-interactive use outside the web terminal | Use the SDK or Genie Code's CLI tool; documented |
| Partner preflight K01 tells the partner to "accept the invitation" | Message text predates the finding that there is no invitation step | Open item (not changed here) |

## Changes

| Commit | What |
|---|---|
| `05654a9` | `docs/demo/LIVE_SCRIPT.md` (first version), `examples/demo_oq/live/creator_live` notebook, literal partner manifests `partner_a.{rehearsal,live}.collaborator.yml`, `tests/unit/test_demo_oq_live.py`, RUNBOOK pointer |
| `77eb193` | README refresh (root, docs, examples, tests/integration, spikes, screens, seed) and new `PROJECT_MEMORY.md` |
| `211fe7e` | LIVE_SCRIPT rewritten for first-time presenters: serverless web terminal, setup blocks C-3 / P-4 (install, variables, sharing-identifier split), CLI copy blocks for every step, SQL editor queries, fallbacks |
| `d67a8b7` | PROJECT_MEMORY: `cleanrooms` schema requirement, terminal install notes |
| `9a2ec1f` | `docs/demo/GENIE_LIVE_SCRIPT.md`: the same demonstration as Genie Code requests, each step with a fallback to the LIVE_SCRIPT block |
| this commit | `skills/cleanroom-collaborator/SKILL.md` and `tests/unit/test_collaborator_skill.py` (drafted in a parallel Genie Code session, reviewed here), GENIE_LIVE_SCRIPT partner and creator skill setup, new `skills/README.md` (getting started as creator or collaborator), root and docs README pointers, LIVE_SCRIPT skill pointer, PROJECT_MEMORY, this summary |

## Verification

* Creator copy blocks ran as written, as bash on serverless in the creator workspace, against `crsdk_demo_<yyyymmdd>_live`: install, `--version`, validate OK, preflight PASS, plan-id capture, apply on the no-op plan (`counts={}`), re-plan 0 actions, kit, status board, refused creator run (exit 40, "Caller collaborator is not permitted to run this notebook"), evidence (12 present, 4 skipped, about 7 minutes), the events SQL on warehouse ``<warehouse-id>``, the evidence summary `cat`.
* The sharing-identifier split gives metastore `<sharing-identifier>`, the workspace id and the email; `--catalog` fills `${catalog}` in the collaborator manifest (`load_collaborator_manifest`, offline).
* The collaborator skill's K01-K06 explanations match `collaborator_preflight` in `kit/partner.py`; its command flags match `cleanroomsdk collaborator ... --help` and `copy-out --help`.
* Tests: 523 passed before the collaborator skill; the operator and collaborator skill tests pass together (18). Before this commit: 530 passed (unit, contract and offline integration), and every relative link in the 9 changed Markdown files resolves.

## Decisions

* The terminal script stays the primary fallback; GENIE_LIVE_SCRIPT is the preferred live version only after a rehearsal with the skills registered.
* The creator uses `cleanroom-operator`; the collaborator uses `cleanroom-collaborator`; `cleanroomsdk-builder` is off for both. Skills are registered from the Git folder, not copied to `.assistant/skills`.
* The collaborator skill lives at `skills/cleanroom-collaborator/` for now; Build 3 plan 37 moves it under `skills/templates/`.
* The audit-events query stays in the SQL editor in the Genie version: the operator skill only runs `cleanroomsdk`.

## Not verified

* Partner commands on the second metastore (LIVE_SCRIPT steps 6 and 8, GENIE_LIVE_SCRIPT steps 6 and 8).
* GENIE_LIVE_SCRIPT end to end with the skills registered; the notebook web terminal itself (verified on the same serverless compute type, not in the terminal pane).

## Files modified

`docs/demo/LIVE_SCRIPT.md`, `docs/demo/GENIE_LIVE_SCRIPT.md`, `docs/demo/RUNBOOK.md`, `examples/demo_oq/live/*`, `tests/unit/test_demo_oq_live.py`, `skills/README.md`, `skills/cleanroom-collaborator/SKILL.md`, `tests/unit/test_collaborator_skill.py`, `README.md`, `docs/README.md`, `examples/README.md`, `tests/integration/README.md`, `spikes/README.md`, `docs/demo/screens/README.md`, `examples/demo_oq/seed/README.md`, `PROJECT_MEMORY.md`, `docs/sessions/INDEX.md`, this file.
