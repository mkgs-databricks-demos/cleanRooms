# Screenshot checklist (capture Sunday, Dec 13)

Save each file in this folder with the exact name. Crop out browser tabs, bookmarks and anything else that isn't part of the room.

| File | What to capture | OQ steps |
| --- | --- | --- |
| `01_room_overview.png` | `crsdk_demo_20261213` room page: region, collaborators, owner, status | 1.3, 1.4 |
| `02_assets.png` | Assets tab with the 7 assets ACTIVE | 1.6, C.1 |
| `03_deploy_run1_gate.png` | Deployment job run 489106002657463: approval gate stopped (exit 30) | 2.2 |
| `04_deploy_self_approval_rejected.png` | Deployment job run 125873826867253: gate output rejecting the planner's approval | 2.3 (separation of duties) |
| `05_plan_unmanaged_rule_warning.png` | Plan output warning about the undeclared auto-approval rule | 2.7 |
| `06_runs_tab.png` | Runs tab: `overlap`, `read_files`, `jar_greet` SUCCESS | 2.5, 5.5 |
| `07_volume_and_read_files.png` | Volume `creator.study.files` and the `file_inventory` output | C.1, C.3 |
| `08_copy_out_lineage.png` | `hls_fde_dev.study_results.overlap_counts` details with the `cleanroomsdk.*` properties. Check `cleanroomsdk.room` first: integration runs overwrite this table (on 2026-12-13 it pointed at `crsdk_build_239140979092710`), so re-copy from `crsdk_demo_20261213` before capturing | 3.7 |
| `09_security_tab.png` | Security tab: restricted network policy | B.1 |
| `10_clean_room_events.png` | `system.access.clean_room_events` query result for the room | 5.6 |
| `11_evidence_summary.png` | Evidence pack `summary.md` artifact table | 5.6 |
