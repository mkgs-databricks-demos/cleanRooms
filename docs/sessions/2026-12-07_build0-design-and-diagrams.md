# 2026-12-07 — Build 0: design + diagrams

## Goal
Design a reusable Clean Rooms SDK and produce Build 0 design artifacts.

## Changes
- L100 v0.1 → v0.2 (deterministic core, Genie at edges; plan/apply job replaces Build Waves).
- L200-A…F v0.1-draft.
- Mermaid diagrams 01–04 written; rendered to SVG + HTML (the project owner approved 2026-12-07).

## Decisions
- No Genie Build Waves / genie_task on the critical path; all state changes are deterministic Python wheel tasks on one Lakeflow job.
- Fail-closed approval gate signed against plan_sha256; separation of duties in prd.
- Rooms created via Python SDK (no bundle resource; Terraform resources removed upstream).

## Verification
- All four diagrams rendered without Mermaid parse errors (Playwright Chromium + mermaid@11).

## Observations
- Sandbox needed libatk/libatk-bridge/libatspi/libxdamage from an Ubuntu mirror (archive.ubuntu.com blocked; mirrors.edge.kernel.org worked).

## Follow-ups
- cleanroom.schema.json; two example manifests; L300 session plans for Build 1.
- Databricks-themed HTML of the L100.
