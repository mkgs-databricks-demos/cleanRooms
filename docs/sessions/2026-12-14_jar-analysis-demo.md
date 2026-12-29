# 2026-12-14: JAR analysis for the demo, and the jar_greet root cause

Interactive session (Genie Code), after the 9:00 ET demo call. Branch `mg-genie-jar-analysis-demo` from `main` at `8c9b381`.

## Context

The demo went well; the JAR part was skipped. The demo had only a JAR UDF (`jar_greet`, a notebook calling a function from a JAR). The goal: add a standard, standalone JAR analysis.

## Problems and root causes

* **`jar_greet` failed across metastores** (rehearsal runs ``<run-id>``, ``<run-id>``; earlier task run ``<run-id>``). Root cause, from the runner's own job run (the second-metastore tester, 08:20 ET): `UNBOUND_SQL_PARAMETER` for `min_cell_size`. The partner's Genie Code left out `--param`. The creator side showed only INTERNAL_ERROR ("Workload failed due to a user error") with no text. It was not the JAR, the volume or the metastores.
* **JAR UDF syntax in the docs:** the clean-room docs example (`DEPENDENCIES`, `ENVIRONMENT_VERSION = 4`) is rejected with `UNEXPECTED_ENVIRONMENT_SETTINGS`; only lowercase `java_dependencies` and `environment_version` work (tested on serverless with the real JAR). `jar_greet`'s syntax was already correct.
* **No API to run a JAR analysis:** databricks-sdk 0.176.0 has only `CleanRoomsNotebookTask`, and the REST API has no run endpoint for JAR analyses. They run from the room page only, and their runs are not in `system.access.clean_room_events` (documented).

## Changes

* `examples/demo_oq/jar_analysis/`: `CohortStats.java` (main class `com.databricks.crsdk.demo.CohortStats`, the `overlap` logic as Java; reads the in-room aliases, `min_cell_size` defaults to 11, writes `cohort_stats` to `cr_shared_output_schema` (falls back to `cr_output_schema`), validates every identifier from the arguments), `CohortStatsCheck.java` (17 offline checks, including SQL-injection and threshold rejections), `build.sh` (JDK 17, Databricks Connect 17.3.2 and Scala 2.13.16 compile-only from Maven Central with SHA-1 checks, reproducible JAR, refuses to overwrite a versioned JAR), `README.md`.
* `examples/demo_oq/seed/jars/crsdk-cohort-stats-1.0.0.jar` (4,797 bytes, sha256 `326e2e5edc5b285e8213143652d602171cefc0842c40d30a8d4bf26c6c6d8036`), pinned in `seed_files.json`; seed README updated.
* `examples/demo_oq/cleanroom.yml`: `jar_analysis` asset `cohort_stats` (`4-scala-preview`, runner `partner_a`); `jobs[]` default `min_cell_size: "11"` for `jar_greet`.
* `docs/demo/LIVE_SCRIPT.md`, `docs/demo/GENIE_LIVE_SCRIPT.md`: optional step 8b (partner clicks Run; both sides query the shared output), counts 9 to 10 actions and 7 to 8 assets, `jar_greet` always with `--param min_cell_size=11`, troubleshooting rows, rehearsal results under "Not verified yet".
* `skills/cleanroom-collaborator/SKILL.md`: pass every parameter a notebook reads; JAR analyses are started by the user from the room page; where to find the real error text of an INTERNAL_ERROR run.
* `PROJECT_MEMORY.md`: "Things that bite" entries (unbound parameters, JAR analyses, UDF syntax), open items after the demo, branches to merge.
* Tests: new `tests/unit/test_demo_oq_jar_analysis.py` (manifest, seed pin, Main-Class and Java 17 bytecode agree; no Spark classes packaged; version in source and build script; `min_cell_size` defaults); `tests/unit/test_deploy_task_exit.py` now expects 8 demo assets, including `cohort_stats`.

## Verification

* Two builds give the same sha256; class file major 61; `Main-Class` set; dependencies not packaged.
* The generated SQL, run on the seed data in a scratch schema ``<catalog>`.crsdk_probe_jar_analysis` (dropped afterwards), gave `overlap`'s result: 4 rows, `cohort_n` 250, `partner_feature_count` 20, `partner_weight_total` 10.5772. A direct query of the seed data agreed.
* The JAR was copied to `/Volumes/`<catalog>`/study/jars/` without overwriting anything; its sha256 there equals the pin. The volume now holds both versioned JARs (it is shared whole with every demo room).
* `cleanroomsdk validate` OK (A14, A15); a read-only plan of `crsdk_demo_<yyyymmdd>_live` gives 1 action, add `JAR_ANALYSIS cohort_stats`, 0 destructive (plan `2026-12-14T16-42-40Z_42d25b`, not applied).
* Test suite: 535 passed (530 before). Negative checks: a wrong pin, a wrong main class and a missing `jar_greet` default each fail the new test.

## Not verified

* `cohort_stats` has not run in a clean room. It needs a click on Run by `partner_a`; the room (a new same-metastore scratch room, or the rehearsal room with the second-metastore tester) is not chosen yet, so no room was created or changed. The room-page labels in step 8b, the run's shared output schema name and creator-side read access come from the documentation.
* `jar_greet` with `--param min_cell_size=11` across metastores has not been re-run.

## Decisions

* Write to the shared output schema so the creator can read the JAR analysis result (unlike `overlap`, which writes runner-only output).
* Do not change `jar_greet`'s notebook: any content change makes a new version in every room. Fix the parameter in `jobs[]`, the scripts and the skill instead.
* Keep the JAR's sha256 pin in `seed_files.json`; the manifest schema has no pin field for JAR analyses and P09 covers only `jar_udfs` (left as a follow-up, not widened here).
