package com.databricks.crsdk.demo;

import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;

import org.apache.spark.sql.Row;
import org.apache.spark.sql.SparkSession;

/**
 * cohort_stats: the JAR analysis of the examples/demo_oq clean room (Clean Rooms SDK demo).
 *
 * <p>The same released-cell logic as the {@code overlap} notebook, as compiled code: the creator's
 * cohort cells ({@code creator.study.cohort_summary}) joined with the partner's reference table
 * ({@code partner_a.study.reference_features}), with small-cell suppression. Writes one table,
 * {@code cohort_stats}, to the room's shared output schema when the room has one (every collaborator
 * can read it), otherwise to the runner-only output schema.
 *
 * <p>Arguments arrive as {@code --key value} (or {@code --key=value}). Clean Rooms injects the context
 * parameters ({@code cr_output_catalog}, {@code cr_output_schema}, {@code cr_shared_output_schema},
 * {@code cr_<alias>_input_catalog}, ...). The run may add {@code min_cell_size} (default 11).
 *
 * <p>Serverless JAR rules: JDK 17 bytecode, Databricks Connect 17.3 (provided), public Spark APIs only.
 * Every identifier taken from the arguments is checked against {@code [A-Za-z0-9_]+} before it is used
 * in SQL, and {@code min_cell_size} must be an integer of at least 1.
 */
public final class CohortStats {
    public static final String VERSION = "1.0.0";
    public static final String TABLE = "cohort_stats";
    static final int DEFAULT_MIN_CELL_SIZE = 11;
    private static final Pattern IDENT = Pattern.compile("[A-Za-z0-9_]+");

    private CohortStats() {
    }

    public static void main(String[] args) {
        Map<String, String> p = parseArgs(args);
        Plan plan = plan(p);
        System.out.println("crsdk-cohort-stats " + VERSION + ": writing " + plan.target
                + " (min_cell_size=" + plan.minCellSize + ", shared output=" + plan.shared + ")");

        SparkSession spark = SparkSession.builder().getOrCreate();
        spark.sql(plan.sql);
        List<Row> rows = spark.table(plan.target).orderBy("region", "sex").collectAsList();
        System.out.println("released cells: " + rows.size());
        for (Row r : rows) {
            System.out.println("  " + r.mkString(" | "));
        }
    }

    /** What a run will do, computed from the arguments alone (no Spark), so it can be tested offline. */
    static Plan plan(Map<String, String> p) {
        int minCellSize = minCellSize(p.get("min_cell_size"));
        String catalog = ident(required(p, "cr_output_catalog"), "cr_output_catalog");
        String sharedSchema = p.get("cr_shared_output_schema");
        boolean shared = sharedSchema != null && !sharedSchema.isEmpty();
        String schema = shared ? ident(sharedSchema, "cr_shared_output_schema")
                : ident(required(p, "cr_output_schema"), "cr_output_schema");
        String creator = ident(p.getOrDefault("cr_creator_input_catalog", "creator"), "cr_creator_input_catalog");
        String partner = ident(p.getOrDefault("cr_partner_a_input_catalog", "partner_a"),
                "cr_partner_a_input_catalog");
        String target = q(catalog) + "." + q(schema) + "." + q(TABLE);
        return new Plan(target, minCellSize, shared, sql(target, creator, partner, minCellSize));
    }

    static String sql(String target, String creatorCatalog, String partnerCatalog, int minCellSize) {
        return "CREATE OR REPLACE TABLE " + target + " AS\n"
                + "WITH cohort AS (\n"
                + "  SELECT region, sex, n AS cohort_n FROM " + q(creatorCatalog) + ".study.cohort_summary\n"
                + "),\n"
                + "partner AS (\n"
                + "  SELECT count(*) AS partner_feature_count, round(sum(weight), 4) AS partner_weight_total\n"
                + "  FROM " + q(partnerCatalog) + ".study.reference_features\n"
                + ")\n"
                + "SELECT c.region, c.sex, c.cohort_n, p.partner_feature_count, p.partner_weight_total,\n"
                + "       " + minCellSize + " AS min_cell_size, 'crsdk-cohort-stats " + VERSION + "' AS produced_by\n"
                + "FROM cohort c CROSS JOIN partner p\n"
                + "WHERE c.cohort_n >= " + minCellSize;
    }

    /** {@code --key value} and {@code --key=value}; later keys win; tokens that are not keys are ignored. */
    static Map<String, String> parseArgs(String[] args) {
        Map<String, String> out = new LinkedHashMap<>();
        for (int i = 0; args != null && i < args.length; i++) {
            String a = args[i];
            if (a == null || !a.startsWith("--") || a.length() == 2) {
                continue;
            }
            String body = a.substring(2);
            int eq = body.indexOf('=');
            if (eq >= 0) {
                out.put(body.substring(0, eq), body.substring(eq + 1));
            } else if (i + 1 < args.length && args[i + 1] != null && !args[i + 1].startsWith("--")) {
                out.put(body, args[++i]);
            } else {
                out.put(body, "");
            }
        }
        return out;
    }

    static int minCellSize(String raw) {
        if (raw == null || raw.isBlank()) {
            return DEFAULT_MIN_CELL_SIZE;
        }
        int v;
        try {
            v = Integer.parseInt(raw.trim());
        } catch (NumberFormatException e) {
            throw new IllegalArgumentException("min_cell_size must be an integer, got '" + raw + "'");
        }
        if (v < 1) {
            throw new IllegalArgumentException("min_cell_size must be at least 1, got " + v);
        }
        return v;
    }

    static String ident(String value, String what) {
        if (value == null || !IDENT.matcher(value).matches()) {
            throw new IllegalArgumentException(what + " must match [A-Za-z0-9_]+, got '" + value + "'");
        }
        return value;
    }

    private static String required(Map<String, String> p, String key) {
        String v = p.get(key);
        if (v == null || v.isEmpty()) {
            throw new IllegalArgumentException("missing --" + key + " (injected by Clean Rooms at run time)");
        }
        return v;
    }

    private static String q(String ident) {
        return "`" + ident + "`";
    }

    /** The resolved target table, threshold and statement of one run. */
    static final class Plan {
        final String target;
        final int minCellSize;
        final boolean shared;
        final String sql;

        Plan(String target, int minCellSize, boolean shared, String sql) {
            this.target = target;
            this.minCellSize = minCellSize;
            this.shared = shared;
            this.sql = sql;
        }
    }
}
