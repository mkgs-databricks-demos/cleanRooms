# OQ coverage matrix

How each step of the customer OQ protocol (rows 1–6, plus the reviewer's proposed rows A–C) is covered in the demonstration on Monday, Dec 14, 2026. Expected results are paraphrased.

**Demonstration environment:** one Databricks workspace and metastore in AWS us-east-1. The partner is a same-metastore collaborator, and the customer's production rooms will be in eu-west-1. Rooms: `crsdk_demo_20261213` (primary, pre-staged with the CLI) and `crsdk_demo_20261212_spare` (hot spare, created by the `cleanroomsdk_deploy` job).

**Coverage values:**

* **Live:** shown during the call.
* **Pre-staged:** executed before the call; the result and its evidence are shown.
* **Explained:** described, with the control that enforces it; not executed here.
* **Needs second metastore:** needs a collaborator on a separate metastore (the planned test environment).
* **Out of scope:** belongs to another qualification activity.

Evidence paths are under `/Volumes/hls_fde_dev/cleanrooms/`. `runs/demo/<date>/crsdk_demo_20261213/` holds the step logs, and `crsdk_demo_20261213/evidence/<run>/` holds the evidence packs.

| OQ step | Expected result (paraphrased) | Coverage | How it is shown / evidence |
| --- | --- | --- | --- |
| OQ 1.1 | A user without CREATE CLEAN ROOM cannot create a room | Explained | Preflight check P01 verifies the privilege before any create. Becomes Live if a second user without the privilege is available. |
| OQ 1.2 | Collaborator's sharing identifier is recorded | Needs second metastore | The manifest records each collaborator's global metastore id; the demonstration uses the creator's own identifier (same-metastore test mode). |
| OQ 1.3 | Room created in an approved region, with the specified collaborator, egress and shared output, Active for both sides | Pre-staged | Both rooms and the partner side are ACTIVE; restricted egress and shared output are on. `01_create.log`, `room_snapshot.json`. |
| OQ 1.4 | Room details match the specification | Live | Room page and API output against `manifest.resolved.yml`; status board. |
| OQ 1.5 | Collaborators can't be added and the room can't be renamed after creation | Pre-staged | Adding a collaborator and changing the region both stop the plan with exit 20 (fixed-setting drift, never changed). A new name is a new room. `82_oq_1_5_add_collaborator_exit20.log`, `83_oq_1_5_region_change_exit20.log`. |
| OQ 1.6 | A user with MODIFY CLEAN ROOM adds data assets and notebooks | Pre-staged | 7 assets ACTIVE (2 tables/views, 2 volumes, 3 notebooks). Status board. |
| OQ 2.1 | The uploader designates one runner | Pre-staged | `runners: [partner_a]` on every notebook; shown on the room page. |
| OQ 2.2 | A notebook cannot run before the other collaborator approves | Pre-staged | Verify test V01: a run of an unapproved notebook was blocked. |
| OQ 2.3 | A user without MODIFY CLEAN ROOM cannot approve | Explained | Becomes Live with a second user who lacks MODIFY CLEAN ROOM. |
| OQ 2.4 | A non-runner cannot run an approved notebook | Pre-staged | A creator-side run of the partner-run notebook was refused: "Caller collaborator is not permitted to run this notebook". `81_oq_2_4_creator_run_rejected.stderr`. |
| OQ 2.5 | The designated runner runs it; the run record shows runner, version, time, status | Pre-staged | `overlap` run with the pinned approved etag ended SUCCESS; `task_runs.json` and the run events. In test and production environments the runner is a service principal via a job; here it is the demonstrating user. |
| OQ 2.6 | Changing the notebook creates a new version and resets approval | Pre-staged | Verify V02 (edit gives a new etag and PENDING review) and V09 (new JAR version gives a new etag and PENDING review). An in-place JAR overwrite does not reset approval (seen in a live test on 2026-12-09), so the SDK uses versioned JAR names and re-checks each JAR's sha256 before every run. |
| OQ 2.7 | Auto-approval behaviour recorded; rules match the specification | Explained | The platform adds a documented default rule at creation (notebooks from the other collaborator are approved when you are the runner). The manifest declares none; every plan reports the undeclared rule and the SDK never deletes it. |
| OQ 3.1 | Output table written via the output catalog and schema parameters | Pre-staged | `overlap_counts`, `file_inventory`, `udf_check` in run output schemas. |
| OQ 3.2 | The runner's output catalog is created | Pre-staged | Output catalog status `created` at apply. `01_create.log`. |
| OQ 3.3 | Only the runner reads output by default; others after grants | Explained | One identity here; the grant flow is described. |
| OQ 3.4 | Output tables cannot be modified | Pre-staged | Verify V04: a write into the output schema was rejected. |
| OQ 3.5 | Each run creates a new output schema | Pre-staged | Verify V05: two runs wrote distinct output schemas. |
| OQ 3.6 | With shared output on, both collaborators read the shared output schema | Pre-staged | Shared output enabled on the room; cross-party reading needs a second metastore. |
| OQ 3.7 | Outputs copied to governed storage before expiry, with lineage | Pre-staged | Copy-out to `hls_fde_dev.study_results.overlap_counts`: 4 rows source = 4 rows target; table properties `cleanroomsdk.room`, `.etag`, `.run_id`, `.source`. |
| OQ 4.1 | Packaged room created with a provider; mode cannot change | Needs second metastore | `examples/packaged_jar_provider` manifest validates on all targets. |
| OQ 4.2 | Provider adds notebooks, JARs and data | Needs second metastore | Same example. |
| OQ 4.3 | Consumer sees names only | Needs second metastore | |
| OQ 4.4 | Consumer can't add notebooks or JARs | Needs second metastore | |
| OQ 4.5 | Consumer adds data, runs provider code, reads output | Needs second metastore | |
| OQ 4.6 | Provider sees history, not output, and can't run | Needs second metastore | |
| OQ 4.7 | Consumer can identify which code version ran | Needs second metastore | Etag and JAR sha256 are recorded per run in the evidence pack (`jar_udfs.json`). |
| OQ 5.1 | Owner updates comment and assets; rename impossible | Pre-staged | Updatable settings plan as an update; fixed settings stop with exit 20 (see OQ 1.5). |
| OQ 5.2 | Each privilege allows only its actions | Explained | Grants are declared per principal in the manifest and applied by the SDK; a live grant-and-revoke needs a second principal. |
| OQ 5.3 | Revoke takes effect immediately | Explained | As OQ 5.2. |
| OQ 5.4 | Network connectivity matches the approved configuration | Out of scope | Infrastructure qualification. |
| OQ 5.5 | Runs tab filters by status and collaborator | Live | Room page, Runs tab. |
| OQ 5.6 | The events table records each action with actor, action and time | Pre-staged | `system.access.clean_room_events` (Public Preview) shows CLEAN_ROOM_CREATED, CLEAN_ROOM_ASSETS_UPDATED, ASSET_REVIEW_CREATED, RUN_NOTEBOOK_STARTED/COMPLETED with the initiating collaborator; exported to `events.parquet` in the evidence pack. Both-collaborator coverage needs a second metastore. |
| OQ 5.7 | Only the owner can delete; delete ends access | Explained | Room deletion is run after the demonstration with explicit approval. |
| OQ 6.1 | Invited collaborator shares its identifier | Needs second metastore | |
| OQ 6.2 | Invited collaborator adds assets and notebooks | Needs second metastore | Collaborator kit (`kits/partner_a`) is generated for this. |
| OQ 6.3 | Invited collaborator runs and reads its own output | Needs second metastore | |
| OQ A.1 | Other side sees metadata only, no preview | Needs second metastore | The partner-side asset list shows name, type, owner alias and status only. |
| OQ A.2 | A collaborator's table can't be queried outside the room | Needs second metastore | |
| OQ A.3 | A notebook can't read tables that weren't added | Needs second metastore | |
| OQ A.4 | Collaborators' inputs can't be written | Needs second metastore | |
| OQ A.5 | Removing an asset ends access | Pre-staged | Verify V08: removing the asset ended the notebook's access. |
| OQ B.1 | Egress policy is restricted | Pre-staged | `egress: restricted` with no allowlist; fixed after creation. |
| OQ B.2 | A notebook can't call a public endpoint | Pre-staged | Verify V06: the outbound call failed and the run shows the failure. |
| OQ B.3 | A notebook can't write external storage | Explained | Covered by restricted egress; not executed separately. |
| OQ C.1 | A volume of generic files is added | Pre-staged | `creator.study.files` (2 CSV reference files) ACTIVE. |
| OQ C.2 | Other side sees volume metadata only | Needs second metastore | As OQ A.1. |
| OQ C.3 | An approved notebook reads the files in the approved region | Pre-staged | `read_files` run SUCCESS, writes `file_inventory` (file name, row count). |
