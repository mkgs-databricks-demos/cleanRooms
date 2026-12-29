# 2026-12-07 — Build 1 S1: scaffold & manifest

## Goal
Repo scaffold, packaging, manifest schema/loader/model/rules, examples, unit tests.

## Changes
- `pyproject.toml` (hatchling; console script `cleanroomsdk`; schema packaged as wheel data), `README.md`.
- `src/cleanroomsdk/`: `errors.py` (ExitCode 0/10/20/30/40/50), `cli.py` (`validate` implemented; other commands stubbed with planned session), `manifest/loader.py` (YAML, `${var.*}`/`${env}`/`${catalog}`/`${room_name}` resolution with type preservation, schema check before and after resolution), `manifest/model.py` (ResolvedManifest + env approval-policy defaults), `manifest/rules.py` (A02–A15), `manifest/sharing_id.py` (tolerant parser), `manifest/schema/cleanroom.schema.json` (v1.1).
- `examples/` two manifests; `tests/` conftest + 4 test modules.

## Verification
- `pytest`: 37 passed (local mirror; running pytest directly on /Workspace hangs on bytecode cache writes).
- `cleanroomsdk validate` on both examples: exit 0.

## Decisions
- Schema enforces single-field rules; cross-field rules live in `rules.py` (A03, A04, A05-partial, A08, A14).
- A05 creator-workspace cloud match deferred to live preflight (S5).
- A12 blocks unless acknowledged via `acknowledgements: [A12_auto_approval_on_regulated_room]`.

## Follow-ups
- Capture a real sharing identifier from the dev workspace and replace the tolerant parser heuristics.
- Run tests in CI from a git checkout.
- S2 SDK spike; S3 snapshot/diff/plan.
