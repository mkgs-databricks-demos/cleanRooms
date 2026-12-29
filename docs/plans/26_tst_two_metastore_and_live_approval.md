# Session 26: tst on two metastores, live approval and compliance checks

**Build 2, wave 2-3 · mode: converge · depends on: 21, 22, 24, 25 · gated**

## Manual prerequisites (owner only)
* A second metastore and workspace for the collaborator, reachable for Delta Sharing.
* The tst run-as service principal with CREATE CLEAN ROOM (D7), and a separate approver principal.
If these are not ready when wave 2-2 ends, this wave moves to Build 3.

**Status 2026-12-21 (dev workspace):** the second metastore is ready, see [P4](P4_tst_second_metastore.md) (a test workspace in us-west-2; CREATE CLEAN ROOM on the user until 2026-12-26). The SP prerequisite cannot be met on the dev workspace: tst runs as the user (proposed D20). No separate approver principal yet, so the "planner self-approval is rejected" part of P2-8 needs a second principal or the `prd` policy.

## Work
1. **P2-8:** live D1 two-run approval on tst: run 1 stops at the gate with exit 30, a planner self-approval is rejected, and run 2 triggered by the approver writes `approval.json` and creates the room.
2. **P2-9:** real two-party verify V03 and V07, plus the OQ steps that need a second metastore: packaged room (OQ 4), invited collaborator (OQ 6), data boundary A.1–A.4, and volume metadata-only C.2.
3. **R4:** preflight compares the workspace compliance profile on both sides (research note R4). **R5:** output policy for copy-out targets (research note R5).

## Done when
* tst deployment run IDs recorded; `verify --target tst` passes including V03 and V07; the OQ coverage matrix rows above move from "Needs second metastore" to a result.
