# Session 12: Collaborator kit (bundle mode and notebook mode)

Wave 1-4 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-09

## Scope
Implement the collaborator kit (L200-D) in Build 1 (decision D2): the per-alias kit generator, the `collaborator preflight / plan / apply / review` commands that reuse the creator-side plan and apply engine, the bundle-mode template and the notebook-mode notebook, plus unit tests. Expose CLI registration through the shared contract; session 08 wires it.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md`, `docs/design/L200-D_collaborator_kit.md`, L300 §2.2–§2.3 (asset builders, governance, **Reviews** row), `docs/diagrams/mermaid/04_two_party_topology.md`, `docs/plans/INDEX.md` D2, D3, D5.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Unit tests never touch the network: fake `WorkspaceClient`. Run tests with `scripts/run_tests.sh`.
- This edit session must not create clean rooms or call live APIs. Wave 1-5 runs notebook mode for real.
- **CLI contract (shared with 08, 13, 14, 15):** `src/cleanroomsdk/kit/cli.py` defines `register(subparsers: argparse._SubParsersAction) -> None`, adding the `collaborator` command with sub-commands `generate`, `preflight`, `plan`, `apply`, `review`. Each handler returns an `int` exit code and raises only `cleanroomsdk.errors` types. Session 08 calls `kit.cli.register` and does not re-implement it.

## Known issues
- Same-metastore self-invite (spike runs 3–5): the partner side of room `<room>` appears in the same metastore as securable `<room>_<alias>` (e.g. `crsdk_spike_1209080189a3_a_partner_self`). Partner commands must take the partner-side room name (`--room` resolves `<room>_<alias>` when `--same-metastore` is set).
- Reviews (spike f, L300 §2.3): the author's own review does not approve; the other collaborator must approve via `create_clean_room_asset_review(..., notebook_review=NotebookVersionReview(etag, review_state, comment))`. Re-read the etag after approval.
- Partner in-room asset names use the partner's alias as catalog (`partner_self.study.reference_features`), `local_name` = real `catalog.schema.object` (spike run 3).
- D3: grants go to principals (users/SPs), not groups.

## Tasks
1. `kit/generator.py`: `generate_kits(ctx, manifest) -> list[Path]` writes, per invited alias, to `/Volumes/<catalog>/cleanrooms/<room>/kits/<alias>/` (via an injected `FileStore`): `README.md` (room name, central region, egress mode, alias, what to contribute, how to approve), `cleanroom.collaborator.yml` (session 11 subset, pre-filled), `bundle/` (copied from `bundles/collaborator_kit/`), `notebook/collaborator_setup.ipynb`.
2. `kit/partner.py`: `collaborator_preflight` (room visible, not `CSP_MISMATCH`, required privileges, assets valid), `collaborator_plan` / `collaborator_apply` (grants BROWSE / MODIFY CLEAN ROOM / EXECUTE CLEAN ROOM TASK to the partner's principals, output catalog create (quota error → `skipped_quota`), add their assets) reusing `builders`, `room.diff`/`room.plan` and `room.apply` on the partner-side room; `collaborator_review(room, asset, decision, comment)` lists pending notebook/JAR versions and records approve or reject.
3. `kit/cli.py`: the `register` contract above.
4. `bundles/collaborator_kit/`: slim bundle (`databricks.yml` with variables `room_name`, `alias`, `catalog`, `collaborator_manifest`; a `dev` target with defaults so it validates standalone) whose job runs `cleanroomsdk collaborator apply` from the wheel.
5. `src/cleanroomsdk/kit/templates/collaborator_setup.ipynb`: notebook mode — widgets for room, alias, manifest path; cells that run preflight, plan, apply and list pending reviews step by step through the Python API (not shell).
6. Package data: session 01 makes every `*.ipynb`/`*.json`/`*.yml` under `src/cleanroomsdk/` ship in the wheel; check the template loads via `importlib.resources` (do not edit `pyproject.toml`).
7. `tests/unit/test_kit.py`: generator output, partner plan/apply with a fake client (create, re-run converged, quota skip), review approve/reject, `register` adds the five sub-commands.

## Acceptance Criteria
- [ ] Unit tests pass with no network.
- [ ] `databricks bundle validate --strict -t dev` passes in `bundles/collaborator_kit`.
- [ ] `collaborator_setup.ipynb` is valid nbformat and contains no hard-coded catalog, room or principal.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/kit/**`
- `bundles/collaborator_kit/**`
- `tests/unit/test_kit.py`

## Dependencies
- Session 05: builders.
- Session 07: apply executor, assets, governance.
- Session 11: collaborator manifest subset.
