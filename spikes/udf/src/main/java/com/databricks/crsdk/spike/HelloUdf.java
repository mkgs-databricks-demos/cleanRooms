package com.databricks.crsdk.spike;

/**
 * Minimal Java UDF for the Clean Rooms SDK S2 spike (probes f/g).
 * Self-contained: no Spark or third-party dependencies, as Unity Catalog Java UDFs require.
 *
 * SQL:
 *   CREATE OR REPLACE FUNCTION <catalog>.<schema>.spike_greet(x STRING) RETURNS STRING
 *   LANGUAGE JAVA DETERMINISTIC
 *   ENVIRONMENT (java_dependencies = '["/Volumes/<catalog>/<schema>/<volume>/crsdk-spike-udf-1.0.0.jar"]',
 *                environment_version = '4')
 *   HANDLER 'com.databricks.crsdk.spike.HelloUdf.greet';
 */
public class HelloUdf {
    public static final String VERSION = "1.0.0";

    /** Returns "hello, <x> (crsdk-spike-udf 1.0.0)"; null in, null out. */
    public static String greet(String x) {
        if (x == null) {
            return null;
        }
        return "hello, " + x + " (crsdk-spike-udf " + VERSION + ")";
    }

    /** Second scalar handler so the spike can test an INT signature too. */
    public static int addOne(int x) {
        return x + 1;
    }
}
