# Clean Rooms SDK — L200-A: Manifest & validation

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parent: [L100 v0.2](L100_clean_rooms_sdk.md) · Index: [L200 index](L200_clean_rooms_sdk.md)

## Purpose
`cleanroom.yml` is the single source of truth for one clean room. This component parses it, resolves variables, validates it, and produces a normalized ResolvedManifest that every other component uses.

## Schema (v1)
| Section | Key fields | Fixed after create? |
|---|---|---|
| `clean_room` | `name`, `type` (approval or packaged), `package_provider`, `cloud`, `region`, `egress` (restricted or full), `egress_allowlist[]`, `shared_output`, `owner_group`, `comment`, `expected_compliance_standards[]` | name, type, package_provider, cloud, region, egress: yes. shared_output, owner_group, comment: no |
| `collaborators[]` | `alias`, `sharing_identifier` or (`global_metastore_id`, `workspace_id`, `email`), `role` | yes (the whole list) |
| `assets[]` | `type` (table, view, metric_view, volume, foreign_table, notebook, jar_analysis), `local_name` or `path`, `partitions[]`, `runners[]`, `environment_version`, `main_class`, `description`, `jar_udfs[]` (v1.1) | no |
| `grants[]` | `principal`, `privileges[]` (BROWSE, MODIFY CLEAN ROOM, EXECUTE CLEAN ROOM TASK, MANAGE) | no |
| `auto_approval_rules[]` | `author_scope` or `author_collaborator_alias`, `runner_collaborator_alias` | no |
| `output_catalog` | name | no (create-once) |
| `jobs[]` | `notebook`, `parameters{}`, `schedule`, `copy_outputs_to` | no (Bundle 2) |
| `evidence` | `volume`, `include_audit_logs`, `retention_days` | no |
| `approval` | `required`, `separation_of_duties`, `ttl_hours`, `allow_destructive` | no |

The schema ships as `cleanroom.schema.json`, so IDEs, Genie Code and CI all validate against the same contract.

## Variable resolution
- `${var.*}` values come from the bundle target or from CLI `--var key=value`.
- `${env}`, `${catalog}` and `${room_name}` are reserved.
- Anything left unresolved is a validation error; nothing is defaulted silently.

## Sharing-identifier parsing
- Accepts the identifier copied from the UI (global metastore ID + workspace ID + email) and splits it into `global_metastore_id` (`cloud:region:uuid`), `invite_recipient_workspace_id` and `invite_recipient_email`.
- The exact delimiter isn't documented, so the parser is tolerant and a real identifier is captured as a test fixture in Build 1 S1.
- Region and cloud come from the metastore ID and feed the cross-region rule.

## Validation rules
| Code | Rule | Severity |
|---|---|---|
| A01 | Schema valid; all variables resolved | error |
| A02 | 1 creator + 1–9 collaborators (10 parties max); packaged rooms see A06 | error |
| A03 | Aliases unique and UC-name-safe | error |
| A04 | At most 2 collaborator regions other than the central room region | error |
| A05 | `cloud` matches the creator workspace's cloud | error |
| A06 | Packaged room: exactly one invited collaborator (two-party), `package_provider` is the creator alias or that collaborator, the provider is never a runner, and no auto-approval rules | error |
| A07 | Restricted egress: each allowlist entry is a valid FQDN | error |
| A08 | Every `runners[]` alias exists | error |
| A09 | Notebook `environment_version` >= 4 when using JAR UDFs (superseded by A13) | warning |
| A10 | Room name has no spaces, periods or `/` | error |
| A11 | `expected_compliance_standards` non-empty when `regulated: true` | error |
| A12 | Auto-approval rules on a regulated room | warning (needs acknowledgement) |
| A13 | Notebook with `jar_udfs` uses `environment_version` >= 4 | error |
| A14 | Each UDF JAR sits in a volume listed as an asset | error |
| A15 | JAR file names carry a version (`-X.Y.Z.jar`) | error |

## Live preflight checks (read-only)
| Code | Check | How |
|---|---|---|
| P01 | Caller or SP has CREATE CLEAN ROOM on the metastore, or is a metastore admin | UC effective privileges |
| P02 | OpenSharing enabled on the metastore | metastore settings |
| P03 | Serverless terms accepted / serverless available | light API probe; failure names the account-admin action needed |
| P04 | Central room region is supported | static list in the wheel, overridable |
| P05 | Each table/view asset exists and is Delta or managed Iceberg | `w.tables.get` |
| P06 | Owner group has SELECT / READ VOLUME / USE CATALOG / USE SCHEMA on every asset | effective grants |
| P07 | Creator workspace compliance profile matches `expected_compliance_standards` | workspace security settings. The most important check for regulated rooms |
| P08 | Notebook paths exist; JAR-analysis paths exist in a shared volume | workspace + files API |
| P09 | Each UDF JAR exists, its sha256 matches, and it targets Java 17+ / Scala 2.13+ | files API + class-file major version |

Output: `preflight_report.json` and `preflight_report.md`. Any error stops the run.

## Dependencies
Databricks Python SDK (`w.tables`, `w.grants`, `w.metastores`, `w.workspace`, `w.files`), PyYAML, jsonschema.

## Testing
- Unit tests for the parser, resolver and every rule code (good and bad fixtures).
- Contract test: the `examples/` manifests validate.
- Integration: preflight against the dev workspace.

## Open questions
- Sharing-identifier delimiter (Build 1 S1).
