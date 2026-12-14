# cohort_stats: the demo_oq JAR analysis

A standalone clean room JAR analysis for [`examples/demo_oq`](../cleanroom.yml): the same released-cell logic as the `overlap` notebook, as compiled Java code. The creator ships it, the partner (`partner_a`) runs it, and the result lands in the room's shared output schema, so both sides can read it.

| | |
|---|---|
| JAR | `crsdk-cohort-stats-1.0.0.jar` (built here, copied to `../seed/jars/`, seeded into `<catalog>.study.jars`) |
| Main class | `com.databricks.crsdk.demo.CohortStats` |
| Reads | `creator.study.cohort_summary`, `partner_a.study.reference_features` (in-room aliases) |
| Writes | `cohort_stats` in `cr_output_catalog`.`cr_shared_output_schema` (falls back to the runner-only `cr_output_schema` when the room has no shared output) |
| Parameter | `min_cell_size`, default 11 (cells below it are not released) |
| Environment | `4-scala-preview` (serverless; the JAR analysis environment) |

Expected result on the demo seed data: 4 rows (region by sex), every `cohort_n` 250 (at least 11), `partner_feature_count` 20, `partner_weight_total` 10.5772, `min_cell_size` 11, `produced_by` `crsdk-cohort-stats 1.0.0`.

## JAR analysis or JAR UDF

The demo has both ways of bringing a JAR into a clean room ([Run JAR workloads in Databricks clean rooms](https://docs.databricks.com/aws/en/clean-rooms/clean-room-jar-task)):

| | `cohort_stats` (this folder) | `jar_greet` notebook |
|---|---|---|
| Kind | JAR analysis: the JAR is the analysis | JAR UDF: a notebook calls a function from the JAR |
| Entry point | `main` of `CohortStats` | `HelloUdf.greet`, registered with `CREATE TEMPORARY FUNCTION` |
| Environment | `4-scala-preview` | serverless environment `4` |
| Run from | the room page only (no Jobs task type; the SDK reports it as UI-run) | `cleanroomsdk run-notebook` or the room page |
| Audit events | none in `system.access.clean_room_events` (documented); the run shows in the room's run history | `RUN_NOTEBOOK_STARTED` / `RUN_NOTEBOOK_COMPLETED` |

## Build

From the repository root, on any machine or serverless terminal with JDK 17+ and access to Maven Central:

```bash
bash examples/demo_oq/jar_analysis/build.sh
```

The script downloads the two compile-only dependencies (Databricks Connect 17.3.2 for Scala 2.13 and the Scala 2.13.16 library) and checks them against Maven Central's `.sha1` files; neither is packaged. It compiles for Java 17, runs the offline checks in `src/test/java` (argument parsing, the default threshold, rejection of unsafe identifiers and thresholds, the generated SQL), and writes a reproducible JAR to `../seed/jars/`. It prints the sha256, which must equal the pin in [`../seed/seed_files.json`](../seed/seed_files.json). It refuses to overwrite a versioned JAR with different content: change the code, bump `VERSION` (and the file names in the manifest and seed list).

Serverless JAR rules followed ([Create and run JARs on serverless compute](https://docs.databricks.com/aws/en/jobs/how-to/use-jars-in-workflows/)): JDK 17 bytecode (class file 61), Databricks Connect 17.3 as a provided dependency, public Spark APIs only (`SparkSession.builder().getOrCreate()`, `spark.sql`, `spark.table`), no RDDs or Spark internals, no native libraries.

## Run it in a room

1. Seed: `../seed/creator_seed` copies the JAR into `<catalog>.study.jars`. The whole volume is shared with the room, so it holds only the versioned JARs.
2. Apply the manifest: the plan adds the `cohort_stats` JAR analysis after the `jars` volume.
3. The runner (`partner_a`) opens Catalog > Clean Rooms > the room, selects `cohort_stats` and clicks **Run**. To change the threshold, add the parameter `--min_cell_size 20`; otherwise 11 is used.
4. Read the result: from either side, `SELECT * FROM <output_catalog>.<shared_output_schema>.cohort_stats ORDER BY region, sex`, where the shared output schema is named on the run in the room's run history (`shared_output_schema_<run id>`).

Clean Rooms passes its context parameters as `--<key> <value>` arguments (`cr_output_catalog`, `cr_output_schema`, `cr_shared_output_schema`, `cr_<alias>_input_catalog`, ...). `CohortStats` reads them by name and validates every catalog and schema name against `[A-Za-z0-9_]+` before it builds SQL.
