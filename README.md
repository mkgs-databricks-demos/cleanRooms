# cleanRooms

Databricks Clean Rooms demos and the **Clean Rooms SDK** (`cleanroomsdk`).

| Folder | What it is |
|---|---|
| `basic_clean_room/` | Original demo bundle: sample healthcare data, example clean room notebooks, metric views and an AI/BI dashboard. Reused as example analyses for the SDK. |
| `src/cleanroomsdk/` | The Clean Rooms SDK wheel |
| `bundles/` | `room_infra` (Bundle 1: schema, volumes, wheel, deployment and dev integration jobs), `room_ops` (Bundle 2), `collaborator_kit` (partner-side bundle) |
| `examples/` | Reference manifests: `two_party_approval`, `packaged_jar_provider`, `demo_oq` (OQ demonstration room, seed data, live two-party script files) |
| `tests/` | Unit, contract, golden and integration tests |
| `scripts/` | `run_tests.sh`, `example_vars.py` (one source of example variables for CI and the quick start) |
| `spikes/` | Throwaway notebooks that settle design unknowns (S2 spike) and the UDF JAR spike (`spikes/udf`) |
| `setup/` | `fevm_dev_setup.py`: one-time FEVM dev setup (catalog, volumes, groups, grants, example data) |
| `skills/` | Genie Code skills: `cleanroom-operator` (creator; runs the CLI, never approves), `cleanroom-collaborator` (partner, draft) and the `cleanroomsdk-builder` build skill. Getting started: [`skills/README.md`](skills/README.md) |
| `docs/` | Design (L100, L200 A–F, L300), diagrams, Build Waves plans (`docs/plans/`), demo runbook and live script (`docs/demo/`), spike research (`docs/research/`), session logs (`docs/sessions/`) |

**Start here:** [`clean-rooms-overview.html`](clean-rooms-overview.html) is an interactive L100 overview of Databricks Clean Rooms and the Clean Rooms SDK (what clean rooms are, when to use them, rules of engagement, shared responsibility, requirements, how the SDK works, getting started). Download it and open it in any web browser; it needs no network access.

Project memory for people and agents working in this repo: [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md).

## Clean Rooms SDK

Declarative, deterministic deployment of Databricks Clean Rooms: one `cleanroom.yml` manifest, a
`plan / approve / apply / verify / evidence` workflow on Lakeflow Jobs, and Genie at the edges.

Matthew Giglia | Field Engineering · v0.1.0.dev0 · Builds 1 and 2 merged to `main` (PR #6, 2026-12-13)

## Status
All commands are implemented. Manifest schema versions 1.0–1.3 load (1.3 adds `data_residency`).

| Command | Does |
|---|---|
| `validate` | JSON Schema (A01) + rules A02–A15, offline |
| `preflight` | Live checks A05, P01–P09, plus residency checks P10–P11 for schema 1.3 manifests; writes `preflight_report.json/.md` |
| `plan` | Diff manifest vs live room; writes `plan.json/plan.md` with a `plan_sha256` (exit 20 on fixed drift) |
| `approve`, `apply` | Offline approval; approval gate (D1 two-run job approval), then ordered idempotent apply |
| `verify` | Negative tests V01–V09 (dev subset on one metastore) |
| `evidence`, `status` | Hashed evidence pack (incl. `events.parquet`, `audit.parquet`); collaborator status board |
| `copy-out`, `run-notebook` | Copy room outputs to a governed schema with lineage properties; run a room notebook with a pinned etag and JAR re-check |
| `collaborator` | Partner kit: `generate`, `preflight`, `plan`, `apply`, `review` (notebook and bundle mode) |

Plans: [`docs/plans/INDEX.md`](docs/plans/INDEX.md) (Build 1: 16 sessions; Build 2: sessions 21–27). Build 3 (Unity Catalog skills library, tst on two metastores) is planned as sessions 31–38 with prerequisites P3 and P4; its decisions D13–D19 were confirmed on 2026-12-28 ([L200-G](docs/design/L200-G_uc_skills_library.md)).

Demo: [`docs/demo/RUNBOOK.md`](docs/demo/RUNBOOK.md) and the live two-party script, as terminal commands ([`docs/demo/LIVE_SCRIPT.md`](docs/demo/LIVE_SCRIPT.md)) or as Genie Code requests ([`docs/demo/GENIE_LIVE_SCRIPT.md`](docs/demo/GENIE_LIVE_SCRIPT.md)).

## Use it from Genie Code

Register this repository's `skills/` folder in Genie Code (Customizations > Skills > New > Add from workspace folder), keep only your side's skill on, and ask in plain language: the **creator** uses `cleanroom-operator` to validate, plan, apply and check a room; a **collaborator** uses `cleanroom-collaborator` to seed, join, run the analysis and read the result. Neither skill approves anything on anyone's behalf. Step by step: [`skills/README.md`](skills/README.md).

## Quick start
```bash
pip install -e ".[dev]"
# offline check with the fictitious values in tests/fixtures/example_vars.json (same as CI)
mapfile -t VARS < <(python scripts/example_vars.py two_party_approval)
cleanroomsdk validate -m examples/two_party_approval/cleanroom.yml -t prd --catalog main_cr "${VARS[@]}"
pytest
```

For the real dev values of each variable, see [examples/README.md](examples/README.md).

## Layout
- `src/cleanroomsdk/` — wheel: `manifest/` (loader, model, rules, preflight, sharing-id parser, JSON Schemas), `approval/` (gate), `room/` (plan and apply), `kit/` (collaborator kit and notebook template), `evidence/`, `runs/` (run-notebook, copy-out), `verify/`, `util/` (retry, volumes), `cli.py`, `errors.py`
- `bundles/` — Declarative Automation Bundles that deploy the wheel and its jobs
- `examples/` — three reference manifests (approval-based two-party; packaged with a JAR provider; the OQ demonstration room)
- `tests/` — `unit/`, `contract/`, `golden/`, `integration/` (the dev cycle runs only through its job)
- `docs/` — L100, L200 A–F, L300, diagrams, plans, demo, research, sessions

Tests: `scripts/run_tests.sh`. In a Databricks Git folder pytest cannot write `__pycache__`; run from a local copy (or set `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`).

Exit codes: 0 ok · 10 validation · 20 fixed-setting drift · 30 approval · 40 retryable API · 50 partial apply.
