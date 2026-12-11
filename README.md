# cleanRooms

Databricks Clean Rooms demos and the **Clean Rooms SDK** (`cleanroomsdk`).

| Folder | What it is |
|---|---|
| `basic_clean_room/` | Original demo bundle: sample healthcare data, example clean room notebooks, metric views and an AI/BI dashboard. Reused as example analyses for the SDK. |
| `src/cleanroomsdk/` | The Clean Rooms SDK wheel |
| `examples/` | Reference `cleanroom.yml` manifests |
| `tests/` | Unit, contract and integration tests |
| `spikes/` | Throwaway notebooks that settle design unknowns (S2 spike) |
| `setup/` | `fevm_dev_setup.py`: one-time FEVM dev setup (catalog, volumes, groups, grants, example data) |
| `skills/` | Genie skills, including the `cleanroomsdk-builder` build skill |
| `docs/` | Design (L100, L200 A–F, L300), diagrams, Build Waves plan (`docs/plans/`, framework format), spike research (`docs/research/`), session logs |

## Clean Rooms SDK

Declarative, deterministic deployment of Databricks Clean Rooms: one `cleanroom.yml` manifest, a
`plan / approve / apply / verify / evidence` workflow on Lakeflow Jobs, and Genie at the edges.

Matthew Giglia | Field Engineering · v0.1.0.dev0 (Build 1, session S1)

## Status
| Command | State |
|---|---|
| `cleanroomsdk validate` | Implemented: JSON Schema (A01) + rules A02–A15, offline |
| `preflight` | Build 1, session 03 |
| `plan` | Build 1, session 06 |
| `approve`, `apply` | Build 1, sessions 04 and 07 |
| `evidence`, `status` | Build 1, session 13 |
| `copy-out`, `run-notebook` | Build 1, session 14 |
| `collaborator` (kit) | Build 1, session 12 |
| `verify` | Build 1, session 15 |

Build 1 plan: [`docs/plans/INDEX.md`](docs/plans/INDEX.md) (16 sessions, 6 waves).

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
- `src/cleanroomsdk/` — wheel (`manifest/` loader, model, rules, sharing-id parser, JSON Schema; `cli.py`; `errors.py`)
- `examples/` — two reference manifests (approval-based two-party; packaged with a JAR provider)
- `tests/unit/` — schema, loader/rules, sharing-id and CLI tests
- `docs/` — L100, L200 A–F, L300, diagrams

Exit codes: 0 ok · 10 validation · 20 fixed-setting drift · 30 approval · 40 retryable API · 50 partial apply.
