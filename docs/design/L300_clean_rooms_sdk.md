# Clean Rooms SDK — L300 Specs & Build 1 Session Plans
## Module-level contracts verified against databricks-sdk-py v0.172.0, plus the session plan for Build 1

**Matthew Giglia | Field Engineering** · Version 0.1-draft · December 7, 2026 · Parents: [L100 v0.2](L100_clean_rooms_sdk.md), [L200 A–F](L200_clean_rooms_sdk.md)

### 0. What was verified, and how

`databricks-sdk==0.172.0` (released Dec 3, 2026) was installed in a sandbox and its classes were inspected directly. Every field name, enum value and method signature below comes from that installed package.

**Findings that change or settle the L100/L200 open questions**

| # | Question | Finding (v0.172.0) | Design impact |
|---|---|---|---|
| Q1 | Can JAR analyses be run programmatically? | `jobs.Task` has only `clean_rooms_notebook_task`; no JAR equivalent. `CleanRoomTaskType` = `JAR`, `NOTEBOOK`, so run history covers JARs | **Partial gap, with a supported workaround.** Standalone JAR analyses (main class) can't be started programmatically and stay a manual UI step in v1. JAR code **can** run programmatically as a **JAR UDF** inside an approved notebook run by `clean_rooms_notebook_task` (§5.1) |
| Q2 | Is the compliance profile settable on create? | `CleanRoomRemoteDetail.compliance_security_profile` = `ComplianceSecurityProfile(is_enabled, compliance_standards[])`. Standards from `settings.ComplianceStandard` (`HIPAA`, `HITRUST`, `PCI_DSS`, `FEDRAMP_*`, `GERMANY_C5`, `CYBER_ESSENTIAL_PLUS`, `IRAP_PROTECTED`, `ISMAP`, `K_FSI`, `CANADA_PROTECTED_B`, `ITAR_EAR`, `KSA_ECC_CCC_DCC`, `GERMANY_TISAX`, `NONE`) | The field exists, but the docs say it's inherited from the creator workspace. v1 keeps the rule: **assert, never set.** S2 tests whether a create request that sets it is accepted or ignored |
| Q4 | Grants securable type | `catalog.SecurableType` includes `CLEAN_ROOM`; `catalog.Privilege` includes `CREATE_CLEAN_ROOM`, `MODIFY_CLEAN_ROOM`, `EXECUTE_CLEAN_ROOM_TASK` | **Resolved:** `w.grants.update(securable_type="CLEAN_ROOM", full_name=<room>, changes=[...])`, with SQL `GRANT` as a fallback |
| — | Packaged mode | Only `remote_detailed_info.package_provider_collaborator_alias`; no "type" enum. Docs: packaged rooms are **two-party** (provider + consumer); provider can't trigger runs | Packaged is implied by that field being set; manifest allows exactly one invited collaborator and the provider may be the creator alias (A06). Verify in S2 |
| — | Genie Clean Room | `CleanRoomAssetAssetType` = `FOREIGN_TABLE`, `JAR_ANALYSIS`, `NOTEBOOK_FILE`, `TABLE`, `VIEW`, `VOLUME` | Out of scope (Beta, not in the SDK) |
| — | Egress policy shape | `settings.EgressNetworkPolicy(internet_access=EgressNetworkPolicyInternetAccessPolicy(restriction_mode, allowed_internet_destinations[], allowed_storage_destinations[], log_only_mode))`; `restriction_mode` = `FULL_ACCESS`, `RESTRICTED_ACCESS`, `PRIVATE_ACCESS_ONLY` | Map manifest `egress` to `restriction_mode`, and `egress_allowlist` to FQDN destinations (`type=FQDN`, `protocol=TCP`) |
| — | Sharing identifier | Docs: "global metastore ID + workspace ID + username"; delimiter not documented | Tolerant parser; capture a real identifier in S1 as a fixture |

### 1. Package layout (`cleanRooms` repo)

```
cleanRooms/
├── pyproject.toml                  # name = "cleanroomsdk"; console_scripts: cleanroomsdk = cleanroomsdk.cli:main
├── src/cleanroomsdk/
│   ├── __init__.py                 # __version__
│   ├── cli.py                      # validate | plan | approve | apply | verify | evidence | copy-out | collaborator ...
│   ├── context.py                  # RunContext: WorkspaceClient, target, run_id, paths, logger
│   ├── errors.py                   # ExitCode enum + typed exceptions
│   ├── manifest/
│   │   ├── schema/cleanroom.schema.json
│   │   ├── loader.py               # YAML load + ${var.*} resolution
│   │   ├── model.py                # ResolvedManifest dataclasses
│   │   ├── sharing_id.py           # sharing identifier parser
│   │   ├── rules.py                # A01–A15 (A13–A15: JAR UDF rules)
│   │   └── preflight.py            # P01–P09 (P09: JAR UDF checksum + bytecode level)
│   ├── room/
│   │   ├── snapshot.py             # LiveSnapshot from SDK reads + sha256
│   │   ├── diff.py                 # fixed vs mutable diff -> Plan
│   │   ├── plan.py                 # Plan model, plan.json / plan.md render, plan_sha256
│   │   └── apply.py                # ordered executor, idempotency, staleness, resume
│   ├── assets.py                   # asset builders + ACTIVE / PERMISSION_DENIED polling
│   ├── governance.py               # grants, auto-approval rules, output catalog
│   ├── approval/
│   │   ├── provider.py             # ApprovalProvider protocol
│   │   └── file_provider.py        # approval.json on UC volume
│   ├── kit/                        # collaborator kit generator + collaborator commands
│   ├── verify/                     # V01–V09
│   ├── evidence/                   # exporters + summary.md
│   └── util/{hashing,volumes,retry,logging}.py
├── bundles/
│   ├── room_infra/databricks.yml   # Bundle 1
│   ├── room_ops/databricks.yml     # Bundle 2
│   └── collaborator_kit/           # kit template
├── skills/                         # cleanroom-author | operator | auditor | collaborator
├── examples/
│   ├── two_party_approval/cleanroom.yml
│   └── packaged_jar_provider/cleanroom.yml
├── tests/{unit,golden,contract,integration}/
└── docs/
```

The repo name is camelCase; the wheel/package name is lowercase.

### 2. L300-A — Manifest to SDK model mapping

#### 2.1 `create_room` request built from the manifest

```python
from databricks.sdk.service.cleanrooms import (
    CleanRoom, CleanRoomRemoteDetail, CleanRoomCollaborator)
from databricks.sdk.service.settings import (
    EgressNetworkPolicy, EgressNetworkPolicyInternetAccessPolicy as IAP,
    EgressNetworkPolicyInternetAccessPolicyRestrictionMode as Mode,
    EgressNetworkPolicyInternetAccessPolicyInternetDestination as Dest,
    EgressNetworkPolicyInternetAccessPolicyInternetDestinationInternetDestinationType as DestType,
    EgressNetworkPolicyInternetAccessPolicyInternetDestinationInternetDestinationFilteringProtocol as Proto)

def build_clean_room(m: ResolvedManifest) -> CleanRoom:
    egress = EgressNetworkPolicy(internet_access=IAP(
        restriction_mode=Mode.RESTRICTED_ACCESS if m.egress == "restricted" else Mode.FULL_ACCESS,
        allowed_internet_destinations=[
            Dest(destination=fqdn, type=DestType.FQDN, protocol=Proto.TCP)
            for fqdn in m.egress_allowlist] or None))
    collaborators = [
        CleanRoomCollaborator(collaborator_alias=m.creator_alias,   # creator: alias + OWN global metastore id,
                              global_metastore_id=m.creator_gmid)  # no invite fields (S2 a0, 2026-12-09)
    ] + [
        CleanRoomCollaborator(
            collaborator_alias=c.alias,
            global_metastore_id=c.global_metastore_id,          # cloud:region:uuid
            invite_recipient_email=c.email,
            invite_recipient_workspace_id=c.workspace_id)
        for c in m.collaborators]
    return CleanRoom(
        name=m.name,
        owner=m.owner_group,                                    # group-owned (L100 §8)
        comment=m.comment,
        enable_shared_output=m.shared_output,
        remote_detailed_info=CleanRoomRemoteDetail(
            cloud_vendor=m.cloud,
            region=m.region,
            collaborators=collaborators,
            egress_network_policy=egress,
            package_provider_collaborator_alias=m.package_provider))  # None => approval-based
```

- `w.clean_rooms.create_and_wait(clean_room, timeout=timedelta(minutes=20))` returns once the room is `ACTIVE`. Status values: `PROVISIONING`, `ACTIVE`, `FAILED`, `DELETED`.
- **Post-create assertion:** re-read with `w.clean_rooms.get(name)`; compare `remote_detailed_info.{region, cloud_vendor, egress_network_policy, package_provider_collaborator_alias, collaborators[*].collaborator_alias}` with the manifest; assert `compliance_security_profile.compliance_standards` equals `expected_compliance_standards` and `access_restricted == NO_RESTRICTION`. Any mismatch exits 20.

#### 2.2 Asset builders

| Manifest `type` | `CleanRoomAsset.asset_type` | Local-details field | Shared fields |
|---|---|---|---|
| `table` | `TABLE` | `table_local_details=CleanRoomAssetTableLocalDetails(local_name, partitions=[...])` | — |
| `view`, `metric_view` | `VIEW` | `view_local_details=CleanRoomAssetViewLocalDetails(local_name)` | — |
| `foreign_table` | `FOREIGN_TABLE` | `foreign_table_local_details=...(local_name)` | — |
| `volume` | `VOLUME` | `volume_local_details=CleanRoomAssetVolumeLocalDetails(local_name)` | — |
| `notebook` | `NOTEBOOK_FILE` | — | `notebook=CleanRoomAssetNotebook(notebook_content=<base64 HTML export>, runner_collaborator_aliases, environment_version, description)` |
| `jar_analysis` | `JAR_ANALYSIS` | — | `jar_analysis=CleanRoomAssetJarAnalysis(main_class_name, central_jar_file_paths, runner_collaborator_aliases, environment_version, description)` |

- **Asset names (confirmed, S2 run 3):** a UC asset's in-room `name` must be `<adding-collaborator-alias>.<schema>.<object>` (e.g. `creator.study.jars`); `*_local_details.local_name` is the real `catalog.schema.object`. Any other catalog is rejected ("catalog name should match collaborator alias"). In-room volume paths are `/Volumes/<alias>/<schema>/<volume>/…`. Notebooks use the file name; JARs use the analysis name.
- **Notebook content:** `w.workspace.export(path, format=ExportFormat.HTML).content` (base64).
- **Health:** poll `w.clean_room_assets.get(room, type, name).status` until `ACTIVE` (30 s interval, 10-minute ceiling, since restricted-egress rooms can take up to 10 minutes). `PERMISSION_DENIED` fails with a fix hint; `PENDING` keeps polling.
- **Fixed per asset:** an existing asset's `local_name` can't change; the diff turns it into remove + add, marked destructive.

#### 2.3 Governance calls

| Concern | Call |
|---|---|
| Grants | `w.grants.update(securable_type="CLEAN_ROOM", full_name=room, changes=[catalog.PermissionsChange(principal=p, add=[...], remove=[...])])`; read with `w.grants.get(...)`. **No SQL fallback:** `SHOW GRANTS ON CLEAN ROOM` is not valid SQL (S2 d); grant + revoke via the API verified with `EXECUTE_CLEAN_ROOM_TASK` |
| Privileges in scope | `BROWSE`, `MODIFY_CLEAN_ROOM`, `EXECUTE_CLEAN_ROOM_TASK`, `MANAGE` |
| Output catalog | `w.clean_rooms.create_output_catalog(room, CleanRoomOutputCatalog(catalog_name=...))`; statuses `CREATED`, `NOT_CREATED`, `NOT_ELIGIBLE` (fail on `NOT_ELIGIBLE`) |
| Auto-approval rules | **Rejected in packaged rooms** (S2 c): validation error at plan time. Otherwise `w.clean_room_auto_approval_rules.create(room, CleanRoomAutoApprovalRule(author_scope=... or author_collaborator_alias=..., runner_collaborator_alias=...))`; `list` / `update(rule_id)` / `delete(rule_id)` |
| Reviews | **The author's own review does not approve** (accepted by the API, state stays `PENDING`); the *other* collaborator must approve. In same-metastore test rooms that is the partner securable `<room>_<alias>` (S2 f run 5). Re-read the etag after approval before submitting a run. Call: `w.clean_room_assets.create_clean_room_asset_review(room, asset_type, name, notebook_review=NotebookVersionReview(etag, review_state, comment))` or `jar_analysis_review=JarAnalysisVersionReview(...)`; states `APPROVED`, `PENDING`, `REJECTED` |

### 3. L300-B — Diff and plan engine

#### 3.1 LiveSnapshot (what gets hashed)

```python
@dataclass(frozen=True)
class LiveSnapshot:
    room: dict | None                 # CleanRoom.as_dict() minus volatile fields (created_at, updated_at, status)
    assets: list[dict]                # sorted by (asset_type, name); keep etag, status, runner aliases, local_name
    rules: list[dict]                 # sorted by rule_id; drop created_at
    grants: list[dict]                # sorted by principal; privileges sorted
    output_catalog: dict | None
    def sha256(self) -> str: ...      # canonical JSON (sort_keys, separators=(",", ":"))
```

Volatile fields are excluded, so an unchanged re-read always gives the same hash. The staleness check depends on this.

#### 3.2 Field classification (single source of truth: `diff.FIELD_CLASS`)

| Path | Class |
|---|---|
| `name`, `remote_detailed_info.cloud_vendor`, `.region`, `.egress_network_policy`, `.package_provider_collaborator_alias`, `.collaborators[*]` | FIXED |
| `enable_shared_output`, `owner`, `comment` | MUTABLE_ROOM |
| assets add / update | MUTABLE_ASSET |
| asset remove; asset `local_name` change | MUTABLE_ASSET + DESTRUCTIVE |
| grants add | MUTABLE_GOV |
| grants remove | MUTABLE_GOV + DESTRUCTIVE |
| rules add / update / delete | MUTABLE_GOV (delete = DESTRUCTIVE) |
| output catalog create | MUTABLE_GOV (create-once; never deleted) |

#### 3.3 Action ordering (deterministic)

Sort key `(phase, asset_rank, type, name)`:
- Phases: `0 create_room`, `1 room_update`, `2 assets`, `3 output_catalog`, `4 rules`, `5 grants`.
- Asset rank: TABLE/VIEW/FOREIGN_TABLE = 0, VOLUME = 1, NOTEBOOK_FILE = 2, JAR_ANALYSIS = 3.

`plan_sha256 = sha256(manifest_sha256 + live_snapshot_sha256 + canonical(actions) + allow_destructive)`.

#### 3.4 Apply executor
- Pre-check: recompute the live snapshot; a hash mismatch exits 30 (stale).
- Each action re-reads its target: converged means `skipped_converged`; otherwise execute.
- Retry 40-class errors (HTTP 429/5xx, `TEMPORARILY_UNAVAILABLE`) with exponential backoff: 5 attempts, 2 to 32 s, ±20% jitter.
- Append each action to `run_record.json` (`seq, op, status, started_at, ended_at, sdk_request_id`).
- A failure after at least one success exits 50; a re-run resumes because every action is idempotent.

### 4. L300-C — Approval file contract

```json
{
  "approval_version": 1,
  "plan_id": "2026-12-07T15-02-11Z_ab12cd",
  "plan_sha256": "...",
  "room": "study_xyz",
  "target": "prd",
  "approver": "jane.doe@example.com",
  "approvers_list_sha256": "sha256(casefolded sorted approval.approvers)",
  "approved_at": "2026-12-07T15:20:44Z",
  "allow_destructive": false,
  "comment": "Reviewed fixed settings and 6 asset actions"
}
```

- **Location:** `/Volumes/<catalog>/cleanrooms/approvals/<room>/<plan_id>/approval.json`, in the shared `approvals` volume (owner decision 2026-12-10: grants are per volume, so a dedicated volume keeps approvers' WRITE off the room's plans and evidence).
- **Write protection:** only the user or service-principal identities listed in `approval.approvers` get WRITE VOLUME on the shared `approvals` volume. The job's run-as identity gets READ only, so the job can't approve its own plan, and approvers get no write access to the room's plans or evidence.
- **Verification:** the approver identity is the principal that wrote the file (or, for the CI path, the principal that triggered the approving job run). The record stores `approvers_list_sha256`, a hash of the case-folded sorted `approval.approvers` list, so the gate can prove the reviewed policy matched the manifest without relying on groups.
- **Separation of duties:** `approver != plan.author`; for the job path, the planner is the triggering principal of the first run that produced the plan hash, not the job's run-as identity.
- **Time-to-live:** `approved_at` compared with the gate's UTC clock.

### 5. L300-D — Runs, jobs and bundle wiring

**Bundle 2 notebook-run task** (Jobs API `clean_rooms_notebook_task`, SDK `jobs.CleanRoomsNotebookTask(clean_room_name, notebook_name, etag, notebook_base_parameters)`):

```yaml
resources:
  jobs:
    cr_run_overlap:
      name: cr-${var.room_name}-overlap
      tasks:
        - task_key: run_overlap
          clean_rooms_notebook_task:
            clean_room_name: ${var.room_name}
            notebook_name: overlap
            # etag: pin a specific approved version (recommended for regulated rooms)
            notebook_base_parameters:
              study_id: ${var.study_id}
        - task_key: copy_out
          depends_on: [{task_key: run_overlap}]
          python_wheel_task:
            package_name: cleanroomsdk
            entry_point: cleanroomsdk
            parameters: ["copy-out", "--from-catalog", "{{tasks.run_overlap.output.catalog_name}}",
                         "--from-schema", "{{tasks.run_overlap.output.schema_name}}",
                         "--to", "${var.catalog}.study_results"]
```

- **Pin `etag` in regulated rooms** so a job runs only the exact approved notebook version. A changed notebook gets a new etag and its approvals reset, so the pinned job fails until re-pointed.
- `copy-out` deep-clones / CTAS into governed storage and records lineage. It must run before `output_schema_expiration_time` (30 days).
- **JAR analyses:** no Jobs task type in v0.172.0, so Bundle 2 doesn't generate run jobs for standalone JAR analyses. `evidence` still collects their runs via `w.clean_room_task_runs.list_clean_room_task_runs_handler(room, task_type=CleanRoomTaskType.JAR)`.

**Task-run evidence fields** (`CleanRoomTaskRun`): `name`, `task_type`, `task_run_state.{life_cycle_state, result_state}`, `analysis_details.{etag, updated_at}` (ties a run to an exact code version), `output_info.{output_schema_name, output_schema_expiration_time}`, `shared_output_info`, `collaborator_job_run_info`, `start_time`, `run_duration`.

#### 5.1 JAR code in scheduled runs: the JAR UDF pattern

| | JAR UDF | JAR analysis |
|---|---|---|
| What runs | A Java/Scala function (handler method) called from a clean room notebook | A standalone workload with a `main` class |
| How it runs | Inside the notebook that calls it, so `clean_rooms_notebook_task` works | Approved and run on its own |
| Serverless environment | Version 4 | `4-scala-preview` |
| Programmatic run in v1 | Yes | No (UI only) |
| Manifest `type` | `volume` (the JAR) + `notebook` with `jar_udfs[]` | `jar_analysis` |

**Notebook pattern** (SQL cell in the approved clean room notebook):

```sql
-- verified end to end in a clean room, S2 run 5 (2026-12-09)
CREATE OR REPLACE TEMPORARY FUNCTION score(x STRING) RETURNS DOUBLE
LANGUAGE JAVA DETERMINISTIC
ENVIRONMENT (
  java_dependencies = '["/Volumes/<collaborator-alias>/<schema>/<volume>/score-1.4.2.jar"]',
  environment_version = '4')
HANDLER 'com.example.Scorer.score';

SELECT patient_key, score(features) AS risk FROM <catalog-alias>.study.cohort;
```

**Manifest extension** (schema v1.1):

```yaml
assets:
  - type: volume
    local_name: ${var.catalog}.study.jars          # volume holding only versioned JARs
  - type: notebook
    path: ./analyses/score_cohort.ipynb
    runners: [creator]
    environment_version: "4"                       # required for JAR UDFs
    jar_udfs:
      - jar: score-1.4.2.jar                       # immutable, versioned file name
        handler: com.example.Scorer.score
        sha256: "<checksum>"                       # recorded and verified
```

**SDK rules for `jar_udfs`**
- **A13:** a notebook with `jar_udfs` must use `environment_version` >= 4 (promotes the A09 warning to an error).
- **A14:** each JAR file sits in a volume listed as an asset.
- **A15:** JAR file names carry a version (`-\d+\.\d+\.\d+\.jar$`).
- **P09:** the JAR exists, its sha256 matches, and it targets Java 17+ / Scala 2.13+ (class-file major version).
- **Paths:** `DEPENDENCIES` uses the clean room catalog alias, not the local catalog. `plan.md` shows the local-to-alias mapping.
- **Immutability (confirmed security gap, S2 run 5):** overwriting a JAR in place does **not** change the notebook's etag or review state, and a re-run with the *same approved etag* succeeds with the new bytes. Approval covers the notebook, not its dependencies. So the SDK must: (1) never overwrite a JAR (A14/A15: versioned names; a new version means editing `java_dependencies`, which creates a new etag and forces re-approval); (2) **re-verify each JAR's sha256 before every run** (P09 runs in the run job, not only at plan time) and fail the run on mismatch; (3) recommend volume grants that make the JAR volume read-only to everyone except the provider's release identity; (4) record notebook etag + JAR name + sha256 in the evidence pack for every run.
- **Evidence:** each run's notebook etag is recorded with the JAR file name and sha256 (`jar_udfs.json`).
- **Job wiring:** unchanged; `clean_rooms_notebook_task` (etag pinned in regulated rooms) runs the notebook, which calls the UDF.

**When to use which**
- **JAR UDF** when the logic can be exposed as a function and the run must be scheduled. Covers most scoring, matching and transformation logic.
- **JAR analysis** when a partner's code is a full `main()` program they won't wrap. Treat runs as manual, record them in evidence, plan to move to UDFs.
- **Packaged rooms (two-party):** the provider's notebook and JAR stay hidden either way; the provider can't run them. The UDF pattern lets the consumer (the only runner) schedule the provider's code through a notebook task.

### 6. Build 1 session plans

Build 1 exit criteria (L100 §10): a room created end to end from the manifest on the dev target (same metastore), with no manual steps; a re-run does nothing.

| Session | Goal | Deliverables | Done when |
|---|---|---|---|
| **S1 — Scaffold & manifest** | Repo, packaging, manifest loader | `pyproject.toml`, `cli.py` skeleton, `manifest/` (loader, model, rules A01–A15), `cleanroom.schema.json` (v1.1 incl. `jar_udfs`), both `examples/`, unit tests | `cleanroomsdk validate examples/*/cleanroom.yml` passes; every rule code has a failing fixture; a real sharing identifier captured as a fixture |
| **S2 — SDK spike (throwaway)** | Settle remaining unknowns before the engine | Notebook with seven probes: (a) same-metastore test room; (b) `compliance_security_profile` on create, accepted or ignored; (c) packaged room via `package_provider_collaborator_alias`; (d) `w.grants.update` on `CLEAN_ROOM`; (e) restricted egress with allowlist; (f) JAR UDF in a notebook run through `clean_rooms_notebook_task`, then replace the JAR and check whether approval resets; (g) JAR UDF in a packaged room run by the consumer | Findings in `docs/research/`; L300 tables updated; Q2 and Q4 closed |
| **S3 — Snapshot, diff, plan** | Deterministic plan | `room/snapshot.py`, `diff.py`, `plan.py`; golden `plan.json` / `plan.md` tests | Same input gives byte-identical plans; a fixed-field change exits 20 |
| **S4 — Apply + approval gate** | Change state safely | `apply.py`, `assets.py`, `governance.py`, `approval/file_provider.py`, `approve` command | dev room created; re-run reports every action `skipped_converged`; a tampered plan or expired approval exits 30 |
| **S5 — Preflight P01–P09** | Workspace-aware checks | `manifest/preflight.py`, `preflight_report.md` | Each check gives a clear pass/fail with a fix hint on the dev workspace |
| **S6 — Bundle 1 + job** | Package and deploy | `bundles/room_infra/databricks.yml` (schemas, volumes, wheel artifact, job with tasks 1–6), targets dev/tst/prd | `databricks bundle deploy -t dev` then `bundle run` creates the room with no manual steps |

**Parallelism:** S1 and S2 can run at the same time. S3 depends on S2's findings. S5 can run alongside S4.

### 7. Test matrix (Build 1)

| Layer | What | Tooling |
|---|---|---|
| Unit | rules, parser, resolver, diff classification, ordering, hashing | pytest + recorded SDK fixtures (`.as_dict()` JSON) |
| Golden | `plan.json`, `plan.md`, `preflight_report.md` | snapshot files under `tests/golden/` |
| Contract | SDK model shapes still match assumptions | introspects `dataclasses.fields()` on every SDK class used; fails if a field is renamed or removed after a `databricks-sdk` upgrade |
| Integration | Dev workspace: create, re-run, mutate, fixed-change | pytest marked `integration`, run from a Lakeflow job |

The contract test is how this L300 was verified; running it in CI means future SDK upgrades can't silently break the field mapping.

### 8. Remaining unknowns (updated after S2 spike runs 1–5, 2026-12-09, `docs/research/`)

| Item | Status | Evidence / closed in |
|---|---|---|
| Create-request collaborator shape | **Settled.** Creator entry = `collaborator_alias` + own `global_metastore_id`; each invitee = `global_metastore_id` + `invite_recipient_email` + `invite_recipient_workspace_id`. `remote_detailed_info.creator` is **output-only** (sending it → "Request must leave creator field empty"; omitting the creator GMID → "Missing required field ... creator.collaborator_alias") | S2 a0 run 3 |
| Same-metastore self-collaboration test room | **Settled: works.** ACTIVE in ~60–130 s. The invitee side is its own securable named `<room>_<alias>` (`display_name`) | S2 a, run 3 |
| Sharing-identifier delimiter | **Settled.** `<cloud>:<region>:<metastore-uuid>:<workspace-id>:<email>` (colon-delimited); parser `_EXACT` + tests | S2 h, runs 1–3 |
| Compliance profile on create | **Settled: request value ignored**, room reports the workspace's CSP (the dev workspace: disabled). Treat CSP as workspace-derived, read-only; preflight compares, never "applies". Cannot yet distinguish ignored vs inherited on a CSP-enabled workspace (re-test on a CSP workspace) | S2 b |
| Packaged room via provider alias only | **Settled: works.** **Auto-approval rules are rejected in packaged mode** → plan-time validation error | S2 c |
| `w.grants.update` on `CLEAN_ROOM` | **Settled: works** (grant + revoke `EXECUTE_CLEAN_ROOM_TASK`). `SHOW GRANTS ON CLEAN ROOM` is not valid SQL → Grants API only, no SQL fallback | S2 d |
| Restricted egress + FQDN allowlist | **Settled: round-trips.** Default when no policy is sent is also `RESTRICTED_ACCESS` | S2 e |
| Asset in-room naming | **Settled.** In-room `name` must be `<adding-collaborator-alias>.<schema>.<object>`; `local_name` = real `catalog.schema.object`; in-room volume path = `/Volumes/<alias>/<schema>/<volume>/…` | S2 f, run 3 |
| Notebook approval in a two-party room | **Settled.** Author's own review is accepted but does not approve; approval by the other collaborator (same-metastore: from `<room>_partner_self`) moves it to `APPROVED` with the etag unchanged | S2 f run 5 |
| JAR UDF through `clean_rooms_notebook_task` end to end | **Settled: works.** Temporary Java UDF from an in-room volume, serverless env 4, run `SUCCESS` | S2 f run 5 |
| Does replacing a JAR in the volume reset notebook approval? | **Settled: NO** (etag and APPROVED unchanged; re-run with old etag succeeds). Governance gap → never-overwrite + per-run sha256 verification (§5.1) | S2 f run 5 |
| Programmatic JAR analysis runs | **Confirmed not supported** (no clean-rooms JAR task in `jobs.Task`, SDK 0.173.0) → JAR UDF in a notebook | contract check |
| JAR UDF in a packaged room, consumer-triggered | Packaged room accepts the JAR volume; true consumer run needs a **second metastore** (the account has other workspaces, e.g. on a second metastore) | S2 g → Build 2 tst |
| `clean_room_events` coverage of JAR runs | Docs conflict | Build 2 evidence cross-check |
| Bundle schema accepts `clean_rooms_notebook_task` | Expected; unverified | S6 (`bundle validate`) |

SDK baseline moves to **databricks-sdk 0.173.0** (adds `creator`, `enable_shared_output`, `central_clean_room_id` on `CleanRoomRemoteDetail`; `display_name`, `organization_name` on `CleanRoomCollaborator`).
