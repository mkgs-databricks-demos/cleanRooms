package com.databricks.crsdk.demo;

import java.util.Map;

/**
 * Offline checks for {@link CohortStats} (no Spark, no test framework): argument parsing, the default
 * threshold, identifier validation and the generated statement. build.sh runs it before packaging;
 * any failure exits non-zero.
 */
public final class CohortStatsCheck {
    private static int failures = 0;

    private CohortStatsCheck() {
    }

    public static void main(String[] args) {
        Map<String, String> p = CohortStats.parseArgs(new String[] {
            "--cr_output_catalog", "room_output", "--cr_output_schema", "cr_output_schema_1",
            "--cr_shared_output_schema=shared_output_schema_1", "stray", "--flag"});
        check("room_output".equals(p.get("cr_output_catalog")), "--key value");
        check("shared_output_schema_1".equals(p.get("cr_shared_output_schema")), "--key=value");
        check("".equals(p.get("flag")), "bare flag");
        check(!p.containsKey("stray"), "non-key tokens ignored");

        CohortStats.Plan shared = CohortStats.plan(p);
        check(shared.shared, "shared output preferred");
        check("`room_output`.`shared_output_schema_1`.`cohort_stats`".equals(shared.target), "shared target");
        check(shared.minCellSize == 11, "default min_cell_size is 11");
        check(shared.sql.contains("FROM `creator`.study.cohort_summary"), "creator alias default");
        check(shared.sql.contains("FROM `partner_a`.study.reference_features"), "partner alias default");
        check(shared.sql.endsWith("WHERE c.cohort_n >= 11"), "suppression threshold in SQL");

        Map<String, String> runnerOnly = CohortStats.parseArgs(new String[] {
            "--cr_output_catalog", "room_output", "--cr_output_schema", "cr_output_schema_2",
            "--min_cell_size", "20", "--cr_creator_input_catalog", "creator_in"});
        CohortStats.Plan ro = CohortStats.plan(runnerOnly);
        check(!ro.shared && ro.target.equals("`room_output`.`cr_output_schema_2`.`cohort_stats`"), "runner-only target");
        check(ro.minCellSize == 20 && ro.sql.endsWith(">= 20"), "min_cell_size override");
        check(ro.sql.contains("FROM `creator_in`.study.cohort_summary"), "input catalog parameter");

        rejects(new String[] {"--cr_output_catalog", "x`; DROP TABLE t; --", "--cr_output_schema", "s"},
                "identifier injection");
        rejects(new String[] {"--cr_output_catalog", "c", "--cr_output_schema", "s", "--min_cell_size", "0"},
                "min_cell_size below 1");
        rejects(new String[] {"--cr_output_catalog", "c", "--cr_output_schema", "s", "--min_cell_size", "11 OR 1=1"},
                "non-integer min_cell_size");
        rejects(new String[] {"--cr_output_schema", "s"}, "missing cr_output_catalog");

        if (failures > 0) {
            System.out.println(failures + " check(s) failed");
            System.exit(1);
        }
        System.out.println("CohortStatsCheck: all checks passed");
    }

    private static void rejects(String[] args, String what) {
        try {
            CohortStats.plan(CohortStats.parseArgs(args));
            check(false, what + " rejected");
        } catch (IllegalArgumentException expected) {
            check(true, what + " rejected");
        }
    }

    private static void check(boolean ok, String what) {
        System.out.println((ok ? "ok   " : "FAIL ") + what);
        if (!ok) {
            failures++;
        }
    }
}
