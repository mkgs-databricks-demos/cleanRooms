# Spikes

Throwaway notebooks that settle design unknowns. Not part of the wheel.

| Notebook | Session | Run on | Writes |
|---|---|---|---|
| `s2_sdk_spike.py` | Build 1 S2 | the dev workspace (single metastore), serverless notebook | `docs/research/<date>_sdk_spike.md` |
| `udf/` | Build 1 S2 (probes f/g) | Built locally from `udf/src/` | `crsdk-spike-udf-1.0.0.jar` (`com.databricks.crsdk.spike.HelloUdf.greet`). A copy is in `examples/demo_oq/seed/jars/`; its sha256 is pinned in `examples/demo_oq/cleanroom.yml` |

## How to run `s2_sdk_spike.py`
1. Open it in the workspace (it is a Databricks source-format notebook) and attach serverless compute.
2. Optional widgets:
   - `test_group`: an existing group, to test grants (probe d).
   - `jar_volume`, `jar_v1`, `jar_handler`: a Java 17+ UDF JAR already in a UC volume (probe f/g).
   - `pasted_sharing_identifier`: paste from Catalog → Clean Rooms → org name → Copy Clean Room sharing identifier (probe h).
3. Run all. Each probe records pass/fail/skipped and never stops the run.
4. Leave `cleanup=true` to delete the spike rooms (`crsdk_spike_<run>_*`) at the end.

Needs CREATE CLEAN ROOM on the metastore, serverless, and OpenSharing enabled. Room creation can take several minutes per probe (a, b, c, e create rooms).
