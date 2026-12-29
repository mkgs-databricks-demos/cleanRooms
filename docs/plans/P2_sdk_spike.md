# Manual prerequisite P2: S2 SDK spike (W00)

Owner: the project owner.

## Steps
1. Open `spikes/s2_sdk_spike.py` on the dev workspace (serverless). Fill optional widgets: `test_group` (e.g. `cr_runners_dev`), `jar_volume` / `jar_v1` / `jar_handler` for a Java 17+ UDF JAR, `pasted_sharing_identifier` from Catalog → Clean Rooms → org name → Copy Clean Room sharing identifier.
2. Run all; leave `cleanup=true`.
3. Commit the generated `docs/research/<date>_sdk_spike.md` to the build branch.

## Done when
A file matching `docs/research/*_sdk_spike.md` exists on the branch. Sessions 06+ treat it as authoritative over the L300 where they disagree.
