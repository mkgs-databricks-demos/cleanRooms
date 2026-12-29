# Clean Rooms SDK — L200-D: Collaborator kit

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md) · Index: [L200 index](L200_clean_rooms_sdk.md)

## Purpose
Inviting collaborators is only half the job. Each partner then has to see the room, grant their own users, create an output catalog, add their assets and approve analyses. The kit makes their side as repeatable as the creator's. See [diagram 04](../diagrams/mermaid/04_two_party_topology.md).

## What `create_room` generates (one kit per collaborator alias)
- `kit/<alias>/README.md`: room name, central region, egress mode, the partner's catalog alias, what they're expected to contribute, how to approve.
- `kit/<alias>/cleanroom.collaborator.yml`: manifest subset with `room_name`, `alias`, their `assets[]` and `grants[]` (pre-filled where known), and `output_catalog`.
- `kit/<alias>/bundle/`: slim bundle template whose job runs `cleanroomsdk collaborator apply`.
- Preflight expectations: compliance profile equal to the room's standards; serverless, OpenSharing and Delta/Iceberg requirements.

Kits are written to the evidence volume and handed over out of band (email or secure share). The SDK never pushes anything into a partner's workspace.

## Collaborator commands (same wheel, `collaborator` subcommand)
| Command | Does |
|---|---|
| `collaborator preflight` | Room visible in their metastore and not `CSP_MISMATCH`; required privileges held; their assets valid |
| `collaborator plan` / `apply` | Grant their teams (BROWSE, MODIFY CLEAN ROOM, EXECUTE CLEAN ROOM TASK), create their output catalog, add their assets |
| `collaborator review` | List pending notebook/JAR versions and record approve or reject via `create_clean_room_asset_review` with a comment. A person still triggers each review |

## Delivery modes
- **Bundle mode** for partners with engineering teams: a full plan/apply job.
- **Notebook mode** for light-touch partners: a single widget notebook that runs the same commands step by step.

## Status loop back to the creator
The creator's `evidence` task calls `w.clean_rooms.get` and lists assets to report each collaborator's state (invited, joined, assets contributed, `CSP_MISMATCH`). The `cleanroom-operator` skill shows this as a status board.

## Dependencies
L200-A (manifest subset), L200-B (apply engine reused on the partner side).

## Testing
Dev workspace `tst` target with a second metastore as the partner: run the kit in both modes and confirm the creator's status board reflects it.

## Open questions
- Whether partners will accept running a Databricks-authored wheel in their workspace, or need a source-only kit.
