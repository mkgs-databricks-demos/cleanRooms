# Session 11: Manifest schema 1.2: principals, approvers and outputs

Wave 1-0 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-09

## Scope
Bump the manifest to schema 1.2 for decisions D3 and D4: principal lists instead of groups, an `approval.approvers` list, an owners list replacing `owner_group`, `output_catalog` defaulting to `<room>_output`, and `copy_outputs_to` as `catalog.schema`. Make `examples/two_party_approval` runnable on the dev workspace (self-invited partner, real example notebook, partner kit manifest). Keep every existing rule A01–A15 passing.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, L200-A, L300 §2, `docs/plans/INDEX.md` decisions D3, D4, D5.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`; do not edit).
- Unit tests never touch the network. Session 01 writes `scripts/run_tests.sh` in this same wave, so copy the repo to /tmp and run `python -B -m pytest -q -p no:cacheprovider tests/unit` there (pytest on /Workspace hangs).
- This session owns the manifest package. Other sessions import `Finding`, `Severity` and `ResolvedManifest`; keep those names and existing fields stable (add, don't rename), except `owner_group` which is replaced.
- Authoritative spike results: `docs/research/2026-12-09_sdk_spike_1209080189a3.md` (run 5).

## Known issues
- D3 (owner, 2026-12-09): no groups in Build 1. UC cannot grant to workspace-local groups, and the dev workspace has no account groups. Principals are user emails or service principal application IDs.
- D4 (owner, 2026-12-09): `create_output_catalog` on the dev workspace fails with "estimated count: 5000, limit: 5000" (probe room `crsdk_probe_120909046e49_oc`). The manifest still declares the output catalog; the integration cycle treats that error as `skipped (catalog quota)`.
- `examples/two_party_approval/cleanroom.yml` references `./analyses/overlap.ipynb`, which does not exist. Its partner GMID is a placeholder, and it asserts HIPAA (`expected_compliance_standards`) while the dev workspace's compliance profile is disabled (spike probe b).
- Rule A06 already rejects auto-approval rules in packaged rooms (spike probe c); keep it.

## Tasks
1. `schema/cleanroom.schema.json` → `schema_version` enum adds `"1.2"` (1.1 still loads):
   - `clean_room.owners`: non-empty array of principal strings; the first is the room `owner`, the rest get `MANAGE` through grants. `owner_group` is accepted only for `schema_version: "1.1"` and maps to `owners: [owner_group]` with a deprecation warning finding.
   - `approval.approvers`: array of principals. New rule **A16**: when the resolved policy has `approval.required: true`, `approvers` must be non-empty; with `separation_of_duties: true` it needs at least one approver who is not the only owner (warning) .
   - `output_catalog`: optional string, default `<clean_room.name>_output` (resolved in the loader); rule **A17**: a plain UC identifier (no dots).
   - `jobs[].copy_outputs_to`: rule **A18**: exactly `catalog.schema`.
2. `model.py` / `loader.py`: `ResolvedManifest` gains `owners: list[str]`, `owner: str` (= owners[0]), `approvers: list[str]`, `output_catalog: str`; resolution of the new defaults; a `principals_by_role()` helper returning owners, approvers, runners, reviewers, browsers (from grants privileges: EXECUTE CLEAN ROOM TASK = runners, MODIFY CLEAN ROOM = reviewers, BROWSE = browsers).
3. `rules.py`: add A16–A18; keep A01–A15 behavior and messages.
4. Collaborator manifest subset (L200-D): `schema/cleanroom.collaborator.schema.json` and `load_collaborator_manifest(path, vars)` for `room_name`, `alias`, `assets[]`, `grants[]`, `output_catalog`. Session 12 consumes it.
5. Examples (schema 1.2):
   - `examples/two_party_approval/cleanroom.yml`: owners/approvers/grant principals via `${var.*}`; partner GMID, email and workspace id via `${var.partner_a_*}` so dev can self-invite (same metastore); `expected_compliance_standards` via `${var.expected_compliance_standards}` (dev passes `[]`); `output_catalog` omitted (default); `jobs[0].copy_outputs_to: ${catalog}.study_results`. Add a `policies` block or per-target vars so `dev` has `approval.required: false` and `prd` has `required: true`, `separation_of_duties: true`.
   - `examples/two_party_approval/analyses/overlap.ipynb`: a clean room notebook (environment 4) that reads `creator.study.cohort_summary` (the in-room name uses the creator alias as catalog, spike run 3/5) and the partner's `partner_a.study.reference_features`, applies small-cell suppression (`min_cell_size` widget, default 11), and writes one output table with `identifier(:cr_output_catalog || '.' || :cr_output_schema || '.overlap_counts')`. No external calls.
   - `examples/two_party_approval/partner_a.collaborator.yml`: the partner's kit manifest (contributes `${catalog}.study.reference_features`, grants the partner principal EXECUTE CLEAN ROOM TASK).
   - `examples/packaged_jar_provider/cleanroom.yml`: migrate to 1.2; still two-party, no auto-approval rules.
   - `examples/README.md`: a dev-variables table (what dev passes for each `${var.*}`).
6. Tests: extend `tests/unit/test_schema.py` and `tests/unit/test_loader_rules.py` (1.1 back-compat, A16–A18 pass/fail, defaults, collaborator subset).

## Acceptance Criteria
- [ ] `cleanroomsdk validate` passes for both examples on targets `dev` and `prd` with the documented dev variables.
- [ ] A 1.1 manifest with `owner_group` still validates, with a deprecation warning.
- [ ] A16, A17, A18 each have a passing and failing test; all earlier unit tests still pass.
- [ ] `overlap.ipynb` is valid nbformat and uses only in-room names `creator.*` / `partner_a.*` plus the `cr_output_*` parameters.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/manifest/schema/**`
- `src/cleanroomsdk/manifest/model.py`
- `src/cleanroomsdk/manifest/loader.py`
- `src/cleanroomsdk/manifest/rules.py`
- `src/cleanroomsdk/manifest/__init__.py`
- `examples/**`
- `tests/unit/test_schema.py`
- `tests/unit/test_loader_rules.py`

## Dependencies
- None (S1 scaffold already committed). Consumed by 03, 04, 05, 12, 14.
