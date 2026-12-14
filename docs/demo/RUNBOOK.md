# OQ demonstration runbook

Monday, Dec 14, 2026, 9:00–10:00 ET. 55 minutes of content plus 5 minutes of buffer. Segments 1, 3 and 4 are now built live with a collaborator on a second metastore: follow [LIVE_SCRIPT.md](LIVE_SCRIPT.md) (room `crsdk_demo_20261214_live`, rehearsal and fallback `crsdk_demo_20261213_live`). Everything else is pre-staged, with a hot spare. Each segment is tagged with the steps of the customer OQ protocol it covers. Expected results are paraphrased; [coverage_matrix.md](coverage_matrix.md) has every step.

**Rooms:** primary `crsdk_demo_20261213` (created with the CLI), hot spare `crsdk_demo_20261212_spare` (created by the `cleanroomsdk_deploy` job). Both are in AWS us-east-1; the customer's rooms will be in eu-west-1.

**Evidence root:** `/Volumes/hls_fde_dev/cleanrooms/`. Step logs: `runs/demo/20261211/crsdk_demo_20261213/` and `runs/demo/20261212/crsdk_demo_20261213/`. Evidence pack: `crsdk_demo_20261213/evidence/20261212T125714Z-c3a684/`.

## Before the call (Sunday, then 8:30 Monday)

* Data: all demo data comes from [examples/demo_oq/seed](../../examples/demo_oq/seed/README.md). The creator runs `creator_seed`; a partner on its own metastore runs `partner_a_seed.sql` in its workspace and adds `study.reference_features` to the room before running `overlap`.
* Sunday: capture the screenshots listed in [screens/README.md](screens/README.md).
* Sunday: re-run `cleanroomsdk status --room crsdk_demo_20261213 ...` and confirm both collaborators are joined with no pending reviews. Do the same for the spare.
* Sunday: start the evidence warehouse (Serverless Starter Warehouse) once so Monday's queries are warm.
* 8:30 Monday: open the room page, the evidence pack `summary.md`, the copied table `hls_fde_dev.study_results.overlap_counts`, and a SQL editor with the events query from segment 6.
* If the primary room page fails to load, switch to the spare. It has the same manifest and assets and was created by the deployment job.

## Segment 0: Context (3 min)

* The platform team asked for a standard, scripted way to create clean rooms. The SDK provides it: a manifest per room, `validate`, `preflight`, `plan`, an approval gate, `apply`, `verify`, `evidence`.
* Clean rooms are created through the SDK and API, run from jobs. Bundles deploy the surrounding infrastructure (schemas, volumes, jobs).
* The workspace compliance profile is inherited by every room created from it. Preflight check P07 asserts the expected profile; this demonstration workspace has none, and the customer's must.

## Segment 1: Creating the room (10 min) — OQ 1.1, 1.3, 1.4, 1.5, 1.6

* Show `examples/demo_oq/cleanroom.yml`: region, collaborator, `egress: restricted`, shared output, owner, no auto-approval rules, the per-target approval policy.
* OQ 1.1: preflight P01 checks CREATE CLEAN ROOM before anything is created. *Expected: a user without it cannot create.* Explained, or live if the second user is available.
* OQ 1.3, 1.4: open the primary room page and the API output; compare with `manifest.resolved.yml`. *Expected: Active for both sides, matching the specification.* Screenshot `01_room_overview.png`.
* OQ 1.5: show the two plans that stopped with exit 20 (add a collaborator, change the region). *Expected: neither is possible.* Logs `82_...` and `83_...`.
* OQ 1.6: assets tab, 7 assets ACTIVE. Screenshot `02_assets.png`.

## Segment 2: Approval and separation of duties (10 min) — OQ 2.1, 2.2, 2.3, 2.6, 2.7

* Deployment job, run 1 (prd policy): preflight and plan succeed, then the approval gate stops with exit 30. Screenshot `03_deploy_run1_gate.png`.
* Run 2 triggered by the planner: the gate rejects it because the planner cannot approve their own plan. Screenshot `04_deploy_self_approval_rejected.png`.
* OQ 2.1: each notebook has one designated runner (`partner_a`).
* OQ 2.2: verify V01, a run of an unapproved notebook is blocked.
* OQ 2.3: explained (live with the second user): approval needs MODIFY CLEAN ROOM.
* OQ 2.6: verify V02 and V09, an edit or a new JAR version gives a new etag and resets the review to pending. The SDK never overwrites a JAR in place and checks each JAR's sha256 before every run, because an in-place overwrite does not reset approval.
* OQ 2.7: the platform adds a default auto-approval rule when a room is created (documented behaviour). The manifest declares none, and every plan reports the undeclared rule; the SDK reports it and never deletes it. Screenshot `05_plan_unmanaged_rule_warning.png`.

## Segment 3: Running notebooks (8 min) — OQ 2.4, 2.5, C.1, C.3

* OQ 2.4: the creator-side run of the partner-run notebook was refused ("Caller collaborator is not permitted to run this notebook").
* OQ 2.5: Runs tab, `overlap` run with the pinned approved etag, SUCCESS. Screenshot `06_runs_tab.png`.
* OQ C.1, C.3: the volume of generic reference files, and the `read_files` run that inventories them. Screenshot `07_volume_and_read_files.png`.
* JAR UDF: the `jar_greet` run uses the versioned, sha256-pinned JAR.

## Segment 4: Outputs (8 min) — OQ 3.1, 3.2, 3.4, 3.5, 3.6, 3.7

* OQ 3.1, 3.2: output catalog and the run's output schema with `overlap_counts`.
* OQ 3.4: verify V04, a write into the output schema is rejected.
* OQ 3.5: verify V05, two runs wrote distinct output schemas.
* OQ 3.6: shared output is enabled on the room.
* OQ 3.7: `hls_fde_dev.study_results.overlap_counts`, the same 4 rows as the source, with lineage properties `cleanroomsdk.room`, `cleanroomsdk.etag`, `cleanroomsdk.run_id`, `cleanroomsdk.source`. Output schemas expire after 30 days, so copy-out runs right after each run. Screenshot `08_copy_out_lineage.png`.

## Segment 5: Boundaries and egress (6 min) — OQ A.5, B.1, B.2, B.3

* OQ B.1: restricted egress, fixed after creation (Security tab). Screenshot `09_security_tab.png`.
* OQ B.2: verify V06, an outbound call fails and the run shows the failure.
* OQ A.5: verify V08, removing an asset ends the notebook's access.
* OQ B.3: explained, covered by restricted egress.

## Segment 6: Audit trail and evidence (7 min) — OQ 5.1, 5.5, 5.6

* OQ 5.6: query `system.access.clean_room_events` (Public Preview) for the room: event type, initiating collaborator, time. Screenshot `10_clean_room_events.png`.
* Evidence pack `summary.md`: hashed artifacts (manifest, room snapshot, assets, revisions, task runs, JAR hashes, grants, events, audit, status board). Screenshot `11_evidence_summary.png`.
* OQ 5.5: Runs tab filters.
* OQ 5.1: updatable settings plan as updates; fixed settings stop the plan.

## Segment 7: What needs the second metastore, and next steps (3 min)

* OQ 1.2, all of OQ 4 and OQ 6, A.1–A.4, C.2, cross-party reading for 3.3/3.6, and real two-party versions of the verify tests V03/V07 run in the planned test environment, with a collaborator on a separate metastore.
* OQ 5.4 is out of scope (infrastructure qualification).
* After the call, delete `crsdk_demo_20261213` and `crsdk_demo_20261212_spare` only with explicit approval (OQ 5.7 is then shown from the delete).

## Fallbacks

* Room page slow: use the API output and the evidence pack instead.
* Primary room unavailable: use the spare.
* Warehouse cold: show `events.parquet` from the evidence pack.
