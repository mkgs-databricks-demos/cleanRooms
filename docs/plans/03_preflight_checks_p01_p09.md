# Session 03: Preflight checks P01–P09

Wave 1-1 · Clean Rooms SDK Build 1 · Matthew Giglia | Field Engineering · 2026-12-07

## Scope
Implement live preflight checks P01–P09 as pure functions over an injected WorkspaceClient, with unit tests using fakes.

## Context
- Read first: `skills/cleanroomsdk-builder/SKILL.md` (non-negotiable design rules), `docs/design/L100_clean_rooms_sdk.md` §5, the L200 and L300 sections named below.
- Deterministic core: no LLM/Genie/agent calls in `src/cleanroomsdk/`. Python 3.11+, `databricks-sdk>=0.172.0`.
- Exit codes: 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply (`src/cleanroomsdk/errors.py`).
- Packaged rooms are two-party; provider never a runner; no auto-approval rules.
- Unit tests never touch the network: use recorded `.as_dict()` fixtures or a fake `WorkspaceClient`.
- Run tests with `scripts/run_tests.sh` (pytest on /Workspace hangs on bytecode writes). Until S01 lands, copy the repo to /tmp and run `pytest -q` there.
- This edit session must not create clean rooms or call live APIs. Live behavior is proven in wave 1-5 (converge).

Design references for this session: L200-A (Live preflight checks); L300 §5.1 (P09).

## Known issues
- **S2 run 5 (2026-12-09):** overwriting a JAR in place does not reset notebook approval, and a re-run with the old approved etag succeeds. P09 (JAR exists + sha256 + class-file major >= 61) must therefore be callable on its own so the run job can re-verify every JAR's sha256 immediately before each run and fail on mismatch, not just at plan time.
- P07: the compliance profile is workspace-derived (the create request value is ignored), so P07 compares the workspace CSP with `expected_compliance_standards`. The dev workspace's CSP is disabled (spike b); the dev example passes `expected_compliance_standards: []` (session 11), so P07 passes there. Do not special-case targets in code.
- **D3 (2026-12-09):** no groups. P06 checks the privileges of the manifest's principals (`owners`, from session 11's `ResolvedManifest`) instead of an owner group; principals are user emails or service principal application IDs.
- P09 must stay importable as a standalone function: session 14 (`run-notebook`) calls it right before each run.
- Spike (W00) findings may change field names or behavior; if `docs/research/*_sdk_spike.md` exists, it overrides the L300 where they disagree. Not yet re-verified.

## Tasks
1. One function per check returning `Finding`s (reuse `manifest/rules.py` Finding/Severity) with a fix hint.
2. P01 CREATE CLEAN ROOM (or metastore admin) via effective permissions; P02 OpenSharing; P03 serverless probe; P04 supported region list (static, overridable); P05 Delta/managed Iceberg via tables.get; P06 owner principals' privileges (D3); P07 compliance profile match vs expected_compliance_standards; P08 notebook/JAR paths; P09 JAR exists + sha256 + class-file major ≥ 61.
3. Also complete A05 (manifest cloud == creator workspace cloud) as a preflight finding.
4. `run_preflight(ctx, manifest) -> list[Finding]` and `render_report(findings) -> (dict, markdown)`.
5. Do not wire the CLI (session 08 does).

## Acceptance Criteria
- [ ] Each check has a passing and a failing unit test.
- [ ] Report markdown lists failures first with fix hints.
- [ ] Session summary written to `docs/sessions/` per the session-runner skill.

## Owned Paths / Assets
- `src/cleanroomsdk/manifest/preflight.py`
- `tests/unit/test_preflight.py`

## Dependencies
- Session 01
- Session 11: `ResolvedManifest.owners`, schema 1.2.
