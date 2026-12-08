# Example manifests

Matthew Giglia | Field Engineering · schema 1.1 · 2026-12-07

| Example | Room type | Parties | Shows |
|---|---|---|---|
| `two_party_approval/` | approval | creator + partner_a | Regulated (HIPAA) room, restricted egress, partner-run notebook, grants, no auto-approval, etag-pinned job with copy-out, prd approval policy |
| `packaged_jar_provider/` | packaged (creator is the provider) | creator + 1 consumer | Packaged rooms are two-party. Hidden provider logic: JAR UDF in an approved notebook (schedulable) **and** a standalone JAR analysis (UI-run); consumer is the only runner; egress allowlist |

Validate against `src/cleanroomsdk/manifest/schema/cleanroom.schema.json`. Placeholder metastore IDs, workspace IDs and emails are fictitious. Cross-field rules (A03, A04, A05, A08, A14) are enforced by `cleanroomsdk.manifest.rules`, not the JSON Schema.
