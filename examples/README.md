# Example manifests

Matthew Giglia | Field Engineering · schema 1.2 · 2026-12-09

| Example | Room type | Parties | Shows |
|---|---|---|---|
| `two_party_approval/` | approval | creator + partner_a | Runnable on FEVM dev as a same-metastore self-invite; HIPAA room on prd. Restricted egress, partner-run notebook `analyses/overlap.ipynb`, principal grants, no auto-approval, etag-pinned job with copy-out, per-target `policies` (dev skips the gate, prd needs approval with separation of duties), partner kit manifest `partner_a.collaborator.yml` |
| `packaged_jar_provider/` | packaged (creator is the provider) | creator + 1 consumer | Packaged rooms are two-party. Hidden provider logic: JAR UDF in an approved notebook (schedulable) **and** a standalone JAR analysis (UI-run); consumer is the only runner; egress allowlist. Principals, metastore and workspace IDs are fictitious |
| `demo_oq/` | approval | creator + partner_a | The OQ demonstration room: `two_party_approval` plus a volume of reference files (`read_files`) and a sha256-pinned JAR UDF (`jar_greet`). `seed/` creates every asset for both sides; `live/` holds the creator notebook `creator_live` and literal partner manifests for the live two-party script ([`docs/demo/LIVE_SCRIPT.md`](../docs/demo/LIVE_SCRIPT.md)) |

Validate against `src/cleanroomsdk/manifest/schema/cleanroom.schema.json` (collaborator manifests: `cleanroom.collaborator.schema.json`). Cross-field rules (A03, A04, A05, A08, A14, A16–A18) are enforced by `cleanroomsdk.manifest.rules`, not the JSON Schema.

The examples use schema 1.2. Schema 1.3 (also accepted) adds `data_residency`, checked by preflight P10–P11.

## Schema 1.2 in brief
- `clean_room.owners`: users or service principal application IDs (D3, no groups). The first is the room owner; the rest get `MANAGE`. A 1.0/1.1 `owner_group` still loads, with an A01 deprecation warning.
- `approval.approvers`: who may approve a plan. A16: required when the target's policy requires approval; with separation of duties, an approver list that is only the sole owner is a warning (a self-approval will be rejected).
- `policies.<target>`: overrides the `approval` block per target (`dev`, `tst`, `uat`, `prd`). Resolution: built-in target defaults, then `approval`, then `policies.<target>`.
- `output_catalog`: optional, default `<room name>_output` (A17: no dots). `jobs[].copy_outputs_to`: exactly `catalog.schema` (A18).
- A whole-string `${var.x}` keeps the variable's type. Text values that are JSON literals (`true`, `false`, `null`, `[...]`, `{...}`) are decoded, so `--var regulated=false` and `--var expected_compliance_standards=[]` work from the CLI.

## Dev variables (FEVM, catalog `hls_fde_dev`)

`two_party_approval` on dev is a same-metastore self-invite: the partner is the creator's own metastore, workspace and user. Use the same values for `-t dev` and `-t prd` (on prd the dev values give an A16 self-approval warning, which does not block validation).

| Variable | Dev value | Notes |
|---|---|---|
| `room_name` | `crsdk_build_<run>` (e.g. `crsdk_build_example`) | D6 naming; the integration cycle deletes it in `finally` |
| `regulated` | `false` | prd: `true` |
| `expected_compliance_standards` | `[]` | FEVM's compliance profile is disabled (spike probe b); prd: `["HIPAA"]` |
| `owner_principal` | `matthew.giglia@databricks.com` | the deploying user (D7 `run_as` on dev) |
| `approver_principal` | `matthew.giglia@databricks.com` | not used on dev (`required: false`) |
| `runner_principal` | `matthew.giglia@databricks.com` | EXECUTE CLEAN ROOM TASK |
| `reviewer_principal` | `matthew.giglia@databricks.com` | MODIFY CLEAN ROOM |
| `browser_principal` | `matthew.giglia@databricks.com` | BROWSE |
| `partner_a_global_metastore_id` | `aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d` | the FEVM metastore (spike run 5) |
| `partner_a_workspace_id` | `7474657291520070` | the FEVM workspace |
| `partner_a_email` | `matthew.giglia@databricks.com` | self-invite |
| `partner_a_principal` | `matthew.giglia@databricks.com` | `partner_a.collaborator.yml` only |

`packaged_jar_provider` needs `room_name`, `partner_b_workspace_id` (any positive integer, e.g. `3456789012345678`) and `score_jar_sha256` (64 hex characters).

```bash
V="--var room_name=crsdk_build_example --var regulated=false --var expected_compliance_standards=[] \
   --var owner_principal=matthew.giglia@databricks.com --var approver_principal=matthew.giglia@databricks.com \
   --var runner_principal=matthew.giglia@databricks.com --var reviewer_principal=matthew.giglia@databricks.com \
   --var browser_principal=matthew.giglia@databricks.com \
   --var partner_a_global_metastore_id=aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d \
   --var partner_a_workspace_id=7474657291520070 --var partner_a_email=matthew.giglia@databricks.com"
for t in dev prd; do
  cleanroomsdk validate -m examples/two_party_approval/cleanroom.yml -t $t --catalog hls_fde_dev $V
  cleanroomsdk validate -m examples/packaged_jar_provider/cleanroom.yml -t $t --catalog hls_fde_dev \
    --var room_name=crsdk_build_example --var partner_b_workspace_id=3456789012345678 \
    --var score_jar_sha256=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
done
```

The collaborator manifest loads through the Python API: `load_collaborator_manifest("examples/two_party_approval/partner_a.collaborator.yml", {"room_name": ..., "partner_a_principal": ...}, catalog="hls_fde_dev")`.
