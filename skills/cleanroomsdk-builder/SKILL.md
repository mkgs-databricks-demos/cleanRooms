---
name: cleanroomsdk-builder
description: Build-time skill for Genie Build Waves that author the Clean Rooms SDK (repo mkgs-databricks-demos/cleanRooms). Load at the start of every build wave, then execute exactly one session plan from docs/plans/. Not for operating clean rooms.
---

# cleanroomsdk-builder

You are implementing one wave of the Clean Rooms SDK. The design is fixed; your job is to implement it faithfully, test it and report.

## Before you write code
1. Read `docs/plans/INDEX.md`, then your session plan `docs/plans/<session>_*.md` (the genie-build-waves session-runner skill drives the run).
2. Read every document under "Read first". For S2 spike results, the authoritative report is `docs/research/2026-12-09_sdk_spike_1209080189a3.md` (final run 5). The design docs win over your assumptions; if they conflict with each other, stop and report.
3. Never commit: the wave integrator is the only committer. Never touch `main`.

## Non-negotiable design rules
- **Deterministic core.** No LLM, Genie or agent calls inside `src/cleanroomsdk/`. Every state change is plain Python using `databricks-sdk` (>= 0.172.0).
- **Fixed settings are never changed.** Name, collaborators, cloud, region, egress, room type and package provider: report drift (exit 20), never apply it.
- **Approval is never bypassed.** No code path may create or modify a room without passing the approval gate, except the `dev` policy where `approval.required` is false.
- **Packaged rooms are two-party.** One invited collaborator; the provider (creator alias or that collaborator) is never a runner; no auto-approval rules.
- **Exit codes:** 0 ok, 10 validation, 20 fixed drift, 30 approval, 40 retryable remote, 50 partial apply.
- **Zero hardcoding.** Catalog sets the environment; everything else comes from the manifest or bundle variables.

## Conventions
- Python 3.11+, type hints, dataclasses; `from __future__ import annotations`.
- One module per responsibility as in L300 §1; keep functions pure where the L300 says so (builders, diff, plan rendering).
- Tests: unit tests never touch the network (use recorded `.as_dict()` fixtures); integration tests are marked `@pytest.mark.integration` and clean up after themselves.
- Run tests with `scripts/run_tests.sh` (copies the repo to /tmp; pytest on /Workspace hangs).
- Session summaries follow the session-runner skill; keep `docs/sessions/INDEX.md` reverse-chronological.

## Live-workspace safety
- Edit sessions never call live clean room APIs. Only the converge session (wave 1-5) touches the workspace, and only through its runtime target job on `dev`. Never touch prd.
- Name every room `crsdk_build_<wave>_<run>`; delete it in a `finally` block.
- Never grant to anyone the manifest does not list. Grants go only to the principals named per role (D3: users or service principals in `clean_room.owners`, `approval.approvers` and `grants[].principal`; no groups in Build 1). On dev the example variables set every role to the deploying user.

## When you're stuck
End with status `blocked` per the session-runner skill, stating what you tried, the exact error, and the smallest decision a human needs to make. Record cross-session changes as `requests`. Do not widen your owned paths to get unstuck.
