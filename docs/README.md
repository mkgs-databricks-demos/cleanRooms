# Clean Rooms SDK — docs

Matthew Giglia | Field Engineering · 2026-12-07, updated 2026-12-13

| Folder | Contents |
|---|---|
| `plans/` | Genie Build Waves plan (framework format): `INDEX.md`, `waves.json`, Build 1 session plans 01–16, Build 2 plans 21–27, Build 3 plans 31–38, prerequisites P1–P4 (P4: tst on a second metastore), `build-waves.vars.json` |
| `design/` | L100 (v0.2-draft), L200 index and L200-A…F (v0.1-draft), L300. L200-G (Unity Catalog skills library, Build 3; v0.2-draft; decisions D13–D19 confirmed 2026-12-28) |
| `demo/` | OQ demonstration: `RUNBOOK.md`, live two-party script as terminal commands (`LIVE_SCRIPT.md`) or as Genie Code requests (`GENIE_LIVE_SCRIPT.md`), `coverage_matrix.md`, screenshot checklist `screens/` |
| `research/` | Spike results and research notes |
| `sessions/` | Session logs (`YYYY-MM-DD_short-description.md`) |
| `diagrams/mermaid/` | Mermaid sources (authoritative): 01–04 |
| `diagrams/svg/` | Rendered SVG (same numbering) |
| `diagrams/html/` | Standalone HTML views (same numbering) |
| `diagrams/render_diagrams.py` | Playwright + mermaid.min.js renderer |

## Diagrams
| # | Diagram | Source | SVG | HTML |
|---|---|---|---|---|
| 01 | Component view | `diagrams/mermaid/01_component_view.md` | `diagrams/svg/01_component_view.svg` | `diagrams/html/01_component_view.html` |
| 02 | Plan / apply sequence | `diagrams/mermaid/02_plan_apply_sequence.md` | `diagrams/svg/02_plan_apply_sequence.svg` | `diagrams/html/02_plan_apply_sequence.html` |
| 03 | Approval gate | `diagrams/mermaid/03_approval_gate.md` | `diagrams/svg/03_approval_gate.svg` | `diagrams/html/03_approval_gate.html` |
| 04 | Two-party topology | `diagrams/mermaid/04_two_party_topology.md` | `diagrams/svg/04_two_party_topology.svg` | `diagrams/html/04_two_party_topology.html` |

## Re-rendering
```
MERMAID_JS=/path/to/mermaid.min.js LD_LIBRARY_PATH=<extracted libatk/libatspi/libxdamage> \
  python docs/diagrams/render_diagrams.py docs/diagrams
```
