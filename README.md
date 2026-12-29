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
| `setup/` | `dev_setup.py`: one-time dev workspace setup (catalog, volumes, groups, grants, example data); `verify_second_metastore` |
| `skills/` | Genie Code skills: `cleanroom-operator` (creator; runs the CLI, never approves), `cleanroom-collaborator` (partner, draft) and the `cleanroomsdk-builder` build skill. Getting started: [`skills/README.md`](skills/README.md) |
| `docs/` | Design (L100, L200 A–F, L300), diagrams, Build Waves plans (`docs/plans/`), demo runbook and live script (`docs/demo/`), spike research (`docs/research/`), session logs (`docs/sessions/`) |

**Start here:** [`clean-rooms-overview.html`](clean-rooms-overview.html) is an interactive L100 overview of Databricks Clean Rooms and the Clean Rooms SDK (what clean rooms are, when to use them, rules of engagement, shared responsibility, requirements, how the SDK works, getting started). Download it and open it in any web browser; it needs no network access.

The customer-facing distribution repository is [github.com/matthew-gigl-db/cleanRoomsSDK](https://github.com/matthew-gigl-db/cleanRoomsSDK) (its `main` branch); clone or fork that one to use the SDK.

Project memory for people and agents working in this repo: [`PROJECT_MEMORY.md`](PROJECT_MEMORY.md). Keep the values for your own environment (workspace, metastore, job and warehouse ids) in a git-ignored `PROJECT_MEMORY.local.md` next to it.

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

For a real run you supply your own values: every bundle needs `--var catalog=<catalog>` (or `BUNDLE_VAR_catalog=<catalog>`; there is no default), and each example's variables are listed in [examples/README.md](examples/README.md). For example:

```bash
databricks bundle deploy -t dev --var catalog=<catalog> --var evidence_warehouse_id=<warehouse-id>   # bundles/room_infra
```

### Deploying the bundles

Each bundle has its own README with its targets, variables, a custom-target recipe and a **Quick start with Genie
Code** (the questions Genie Code asks before it writes your override file):

* [`bundles/room_infra`](bundles/room_infra/README.md): deploy first (creator side)
* [`bundles/room_ops`](bundles/room_ops/README.md): after `room_infra` and the room exist (creator side)
* [`bundles/collaborator_kit`](bundles/collaborator_kit/README.md): in the partner's workspace (also the `bundle/`
  folder of every generated kit)
* [`basic_clean_room`](basic_clean_room/README.md): the original demo bundle

### Variable override files (Deployments panel)

The workspace **Deployments** panel can't pass `--var`, so a bundle with a required variable fails there with
`no value assigned to required variable catalog`. Put your values in one file per bundle and target:

```
<bundle folder>/.databricks/bundle/<target>/variable-overrides.json
```

```json
{"catalog": "<catalog>", "run_as": "<service-principal-application-id>"}
```

| Bundle | `dev` needs | `tst` / `prd` need | Optional |
|---|---|---|---|
| `bundles/room_infra` | `catalog` | `catalog`, `run_as` | `evidence_warehouse_id` (empty = evidence step skipped) |
| `bundles/room_ops` | `catalog`, `room_name` (no default: dev rooms vary, always ask which room) | `catalog`, `room_name`, `run_as` | `room_manifest` |
| `bundles/collaborator_kit` (and a generated kit's `bundle/`) | `catalog`, `room_name`, `alias` (no defaults: from the creator and the kit README, always ask) | `catalog`, `room_name`, `alias`, `run_as` | `same_metastore` |
| `basic_clean_room` | `catalog` | `catalog`, `higher_level_service_principal` | see [its README](basic_clean_room/README.md#variable-override-files-deployments-panel) |

* `.databricks/` is git-ignored (root `.gitignore`, plus the kit bundle's own `.gitignore`), so the values stay out
  of Git. Don't commit them. `tests/contract/test_customer_neutral.py` fails if a bundle folder loses that rule.
* `--var` and `BUNDLE_VAR_<name>` take precedence over the file.
* The file lives in your copy of the repo; each person who deploys from their own Git folder needs their own.

To have Genie Code write them, open the repo in the workspace and ask, for example: "Create the variable override
files for `bundles/room_infra` for the `dev` target." Steps for Genie Code (and anyone doing it by hand):

1. Read the bundle's `databricks.yml` and list, for the target, the variables with no default or an empty value
   the target needs (table above).
2. Ask the user for each value. Don't guess, and don't reuse values from another workspace or customer. Only
   suggest candidates from the user's own workspace (catalogs they can create schemas in, service principals they
   can deploy as, warehouses they can use, clean rooms they own). `room_name` changes between dev runs, so ask for
   it every time, even if an earlier override file set one.
3. Write `<bundle folder>/.databricks/bundle/<target>/variable-overrides.json` with exactly those keys. Never put
   the values in `databricks.yml`, a README or any other tracked file.
4. Check the file is ignored (`git check-ignore <path>`), then run `databricks bundle validate --strict -t <target>`
   from the bundle folder; it should end with `Validation OK!`. Exception: `tst` / `prd` of `room_infra`,
   `room_ops` and `collaborator_kit` (and custom production targets) report warnings about root path permissions,
   so validate those without `--strict` and review the warnings (see each bundle's README).
5. Tell the user they can deploy from the **Deployments** panel. Don't deploy a `tst` or `prd` target unless the
   user asks.

## Layout
- `src/cleanroomsdk/` — wheel: `manifest/` (loader, model, rules, preflight, sharing-id parser, JSON Schemas), `approval/` (gate), `room/` (plan and apply), `kit/` (collaborator kit and notebook template), `evidence/`, `runs/` (run-notebook, copy-out), `verify/`, `util/` (retry, volumes), `cli.py`, `errors.py`
- `bundles/` — Declarative Automation Bundles that deploy the wheel and its jobs
- `examples/` — three reference manifests (approval-based two-party; packaged with a JAR provider; the OQ demonstration room)
- `tests/` — `unit/`, `contract/`, `golden/`, `integration/` (the dev cycle runs only through its job)
- `docs/` — L100, L200 A–F, L300, diagrams, plans, demo, research, sessions

Tests: `scripts/run_tests.sh`. In a Databricks Git folder pytest cannot write `__pycache__`; run from a local copy (or set `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`).

Exit codes: 0 ok · 10 validation · 20 fixed-setting drift · 30 approval · 40 retryable API · 50 partial apply.
