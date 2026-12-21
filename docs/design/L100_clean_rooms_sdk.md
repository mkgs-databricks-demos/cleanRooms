# Clean Rooms SDK — L100 Design
## Declarative deployment of Databricks Clean Rooms with any number of collaborators: a deterministic core with Genie at the edges

**Matthew Giglia | Field Engineering** · Version 0.2-draft · December 7, 2026 · Working name: **Clean Rooms SDK** (repo `mkgs-databricks-demos/cleanRooms`; mbp section `clean-rooms-sdk`)

> Diagrams: [01 Component view](../diagrams/mermaid/01_component_view.md) · [02 Plan / apply sequence](../diagrams/mermaid/02_plan_apply_sequence.md) · [03 Approval gate](../diagrams/mermaid/03_approval_gate.md) · [04 Two-party topology](../diagrams/mermaid/04_two_party_topology.md)

### 1. Purpose

Standing up a production clean room takes the same steps every time, and the steps are easy to get wrong. Someone has to check the compliance profile, pick the egress mode, and set the room type, region, collaborators, assets, grants, output catalogs, auto-approval rules and the run jobs. Several of these are **fixed once the room is created**: the name, collaborator list, egress policy, room type and region. A mistake usually means deleting the room and starting again.

The Clean Rooms SDK turns that work into **one declarative manifest** and a **deterministic plan/apply job**. Anyone can drive it from Genie Code or Genie One in their workspace, without learning the Clean Rooms API.

It follows the manifest-first approach of the Genie Ontology Modeled Knowledge SDK, with one deliberate difference:
- **Python makes every change.** Every action that changes state runs as plain Python on Lakeflow Jobs.
- **Genie works at the edges:** writing the manifest, explaining settings, supporting the approval decision, and reading the evidence.

**What it covers in v1**
- Create an approval-based clean room with **an array of up to nine invited collaborators**, or a packaged clean room (always two-party: one package provider and one consumer).
- Share tables, views, volumes, notebooks and JAR analyses, with the right grants.
- Set auto-approval rules, output catalogs and the jobs that run analyses.
- Produce an **evidence pack** for regulated customers that holds the config snapshot, the event log and a validation report.
- Give each collaborator a **collaborator kit** to contribute their own assets. There is no invitation to accept: the room appears in the collaborator's metastore once the creator creates it.

**Out of scope for v1:** Genie Clean Rooms (Beta), changes to an existing room's fixed settings, and Terraform.

### 2. Why an SDK and not a bundle

| Option | Status (Dec 2026) | Implication |
|---|---|---|
| Declarative Automation Bundles | No clean room resource type | Bundles deploy everything *around* the room, but not the room itself |
| Terraform | Clean room resources were removed from the provider; no ETA | Not a viable path |
| REST API / Python SDK / CLI | Recommended by the Clean Rooms team; Python SDK v0.172.0 (Dec 3, 2026) | **The SDK wraps this** |

How the pieces fit (see diagram 01):
- **The bundle deploys:** the wheel, jobs, notebooks, schemas, volumes and input grants.
- **The SDK job creates and configures the clean room itself**, through Python SDK calls inside ordinary wheel tasks.
- **Genie Code or Genie One** helps people write the manifest, read the plan, approve it, and understand the results. Genie never makes changes itself.

### 3. Python SDK coverage (databricks-sdk-py v0.172.0)

| Need | SDK surface | Coverage |
|---|---|---|
| Create room, wait for ACTIVE | `w.clean_rooms.create_and_wait(CleanRoom)` | ✅ |
| Region / cloud / collaborators | `CleanRoom.remote_detailed_info` → `region`, `collaborators[]` (alias, `global_metastore_id`, `invite_recipient_email`, `invite_recipient_workspace_id`) | ✅ |
| Compliance security profile | `remote_detailed_info.compliance_security_profile.compliance_standards[]` | ✅ (validate, don't assume it's settable) |
| Egress policy | `remote_detailed_info.egress_network_policy` (`settings.EgressNetworkPolicy`) | ✅ |
| Packaged mode | `remote_detailed_info.package_provider_collaborator_alias` | ✅ (verify in FEVM) |
| Shared output | `enable_shared_output` (also updatable later) | ✅ |
| CSP mismatch detection | `CleanRoom.access_restricted` = `CSP_MISMATCH` | ✅ ideal preflight signal |
| Assets | `w.clean_room_assets` create/update/delete/list; types TABLE, VIEW (incl. metric views), VOLUME, NOTEBOOK_FILE, JAR_ANALYSIS, FOREIGN_TABLE; table partition filters | ✅ |
| Asset health | `CleanRoomAsset.status` = `PERMISSION_DENIED` | ✅ |
| Approvals / rejections | `create_clean_room_asset_review` (notebook + JAR) | ✅ scripts negative tests |
| Version history | `w.clean_room_asset_revisions` (notebook only) | ⚠️ no JAR revisions |
| Auto-approval rules | `w.clean_room_auto_approval_rules` CRUD | ✅ |
| Output catalog | `w.clean_rooms.create_output_catalog` | ✅ |
| Run notebooks | Jobs `CleanRoomsNotebookTask` | ✅ via Jobs |
| Run JAR analyses programmatically | No Jobs task type found | ❌ gap: UI-run, or confirm with product |
| Run history | `w.clean_room_task_runs` (notebook and JAR filter; output-schema expiry) | ✅ |
| Grants on the room | UC grants (`MODIFY CLEAN ROOM`, `EXECUTE CLEAN ROOM TASK`, `BROWSE`, `MANAGE`) via SQL / grants API | ⚠️ verify securable type in SDK |
| Delete | `w.clean_rooms.delete` | ✅ |
| Genie Clean Room | Not in the asset type enum | ❌ out of v1 scope |

These rows come from the SDK's generated reference docs and model classes. Before Build 1, confirm every ⚠️ and ❌ row with a live FEVM test.

### 4. The manifest (`cleanroom.yml`)

One file per clean room is the single source of truth. Zero hardcoding: the catalog name tells you the environment.

```yaml
clean_room:
  name: ${var.room_name}            # immutable
  type: approval                    # approval | packaged
  package_provider: null            # creator alias or the one invited collaborator, when packaged
  cloud: aws
  region: eu-west-1                 # immutable
  egress: restricted                # restricted | full — immutable
  egress_allowlist: []              # FQDNs when restricted
  shared_output: true
  owner_group: cr_owners_${var.env}
  expected_compliance_standards: [HIPAA]   # preflight assertion

collaborators:                      # creator + up to 9
  - alias: partner_a
    sharing_identifier: "aws:eu-west-1:<metastore-uuid>:<workspace-id>:steward@partner-a.com"
  - alias: partner_b
    sharing_identifier: "aws:us-east-1:<metastore-uuid>:<workspace-id>:steward@partner-b.com"

assets:
  - type: table
    local_name: ${var.catalog}.study.cohort
    partitions: []                  # optional row filter
  - type: volume
    local_name: ${var.catalog}.study.files
  - type: notebook
    path: ./analyses/overlap.ipynb
    runners: [creator]
    environment_version: "4"
  - type: jar_analysis
    volume_path: /Volumes/${var.catalog}/study/jars/score.jar
    main_class: com.example.Score
    runners: [partner_a]

grants:
  - principal: cr_runners_${var.env}
    privileges: [EXECUTE CLEAN ROOM TASK]
  - principal: cr_reviewers_${var.env}
    privileges: [MODIFY CLEAN ROOM]

auto_approval_rules: []             # default none for regulated rooms
output_catalog: ${var.catalog}_cr_output
jobs:
  - notebook: overlap.ipynb
    schedule: null
    copy_outputs_to: ${var.catalog}.study_results   # before 30-day expiry
```

**Validation rules enforced by `validate` / `preflight`:**
- At most 10 parties.
- At most two collaborator regions other than the central room's region.
- Unique aliases.
- Tables are Delta or managed Iceberg.
- A packaged room is two-party (one provider, one consumer), must name the provider, can't have auto-approval rules, and only the consumer can run analyses.
- Egress, region, type and collaborators are flagged **immutable**, and the operator must confirm them.

### 5. Execution model: plan / apply on one deterministic job

**Design decision (Dec 7, 2026): deterministic core, Genie at the edges. No Genie Build Waves (`genie_task`) on the critical path.** See diagrams 02 and 03.

#### 5.1 Commands (the wheel's public interface)

| Command | What it does | Changes state? |
|---|---|---|
| `validate` | Checks the manifest's schema and rules (§4) | No |
| `plan` | Compares the manifest with the live room and sorts each difference into **mutable** (assets, grants, auto-approval rules, shared output: can be applied) or **fixed** (name, collaborators, region, egress, room type: blocked with a clear message). Writes `plan.json` plus a readable `plan.md` to a governed volume | No |
| `apply` | Carries out an approved plan in a fixed order. Idempotent and never destructive | Yes |
| `verify` | Optional negative-test suite | Only creates test runs and reviews |
| `evidence` | Exports the evidence pack | No (writes only to the evidence volume) |

Each command works the same from the CLI, a notebook or a job task.

#### 5.2 Runtime: one Lakeflow job, plain Python wheel tasks

| # | Task | What it does | Type |
|---|---|---|---|
| 1 | `preflight` | Validate the manifest. Check `CREATE CLEAN ROOM`, serverless terms accepted, OpenSharing on, supported region, table formats, and the owner group's SELECT / READ VOLUME. **Stop if the creator workspace's compliance profile doesn't match the manifest.** | Wheel task |
| 2 | `plan` | Write `plan.json` and `plan.md`, with a separate "settings you can't change later" section | Wheel task |
| 3 | `approval_gate` | Fail closed unless a named approver has signed the plan's hash (an approval file in the volume or a job parameter). The approver and timestamp go into the evidence record | Wheel task (human gate) |
| 4 | `create_room` | `create_and_wait`, get-or-create by name. If the room exists with different fixed settings, **stop**; never recreate quietly. Then poll each collaborator's status, flag `CSP_MISMATCH`, and generate each collaborator's kit | Wheel task |
| 5 | `share_assets` | `for_each` over manifest assets, in dependency order (tables/views → volumes → notebooks → JARs). Check that each reaches `ACTIVE`, not `PERMISSION_DENIED` | `for_each` + wheel task |
| 6 | `governance` | UC grants, auto-approval rules (none by default for regulated rooms), output catalog | Wheel task |
| 7 | `verify` *(optional)* | Scripted negative tests: no run before approval, a code change resets approval, a non-runner is blocked, outputs are read-only, a new schema per run, egress blocked | Wheel task |
| 8 | `evidence` | Room config snapshot, asset list, review history, task runs, `clean_room_events` (Preview) and account audit-log extracts, written as JSON + Markdown to a governed volume | Wheel task |

**Operational properties**
- **No setup job.** There's no `genie_task` swap and no re-run needed after a bundle deploy. The bundle deploys the job exactly as it runs.
- **Re-running converges.** Running the job again applies only mutable differences. Fixed-setting differences always stop at `plan`.
- **The same input gives the same room.** That's what lets regulated customers qualify the creation procedure.

#### 5.3 Why not Genie Build Waves here

The Genie Ontology SDK uses Build Waves because its waves need judgment: domain research, EDA, metric view synthesis, agent curation. Setting up a clean room is fixed API orchestration. Putting an agent on that path would add:
- **Variability, cost and latency** with nothing gained in return.
- **Auto-approved changes** to settings that can't be undone.
- **A dependency on Genie Code job tasks,** which may not be available on compliance-profile workspaces.
- **Operational overhead:** the setup job, skill publishing and re-running after every deploy.

The Build Waves pattern stays available for an optional, **non-blocking** narrative-report task later.

### 6. Packaging and deployment

The layout follows the two-bundle pattern. See diagram 04 for the multi-party topology.

- **`cleanroomsdk` Python wheel**, installed to a UC Volume as an artifact. It contains:
  - `manifest` (schema + validation)
  - `room` (create/get/diff)
  - `assets`, `governance`, `runs`
  - `evidence`
  - `kit` (collaborator kit generator)
  - CLI entry point exposing `validate`, `plan`, `apply`, `verify`, `evidence`
- **Bundle 1 — Room infrastructure:** schemas, volumes, grants on input data, the wheel artifact, and the single deployment job from §5.2. **No setup job.**
- **Bundle 2 — Room operations:** Clean Room notebook-task jobs, copy-out jobs, scheduled evidence refresh.
- **Collaborator bundle:** a slim template that each partner runs in their own workspace. It checks that the room is visible (nothing to accept), creates their output catalog, shares their assets and grants their teams.
- **Targets:** `dev` (a same-metastore test room, which the docs explicitly support), `tst` (a separate-metastore test collaborator), `prd`.

### 7. Genie Code and Genie One experience (interactive only)

Genie is how people **use** the SDK, never how it **makes changes**. Every change happens in the deterministic job (§5).

**UC Skills.** The SDK ships four skills, published to the UC Skills catalog with a workspace copy for Genie Code:
- `cleanroom-author`: interviews the user, writes and validates `cleanroom.yml`, and explains every fixed setting before anyone commits.
- `cleanroom-operator`: runs `plan`, explains the diff in plain language, triggers the job once a named approver signs off, and translates failures.
- `cleanroom-auditor`: reads the evidence pack and answers questions like "who approved notebook version X, which runs used it, and where did the output go?"
- `cleanroom-collaborator`: walks a partner through their kit.

**Optional later:** one non-blocking Genie Code task that writes a narrative validation report from the evidence pack. Nothing depends on it.

**Example prompts**
- *Genie Code:* "Create a packaged clean room in eu-west-1 with restricted egress, invite our data partner as the consumer, and share the scoring notebook and JAR."
- *Genie One:* "Which collaborators haven't joined yet, and are any blocked by a compliance profile mismatch?"

### 8. Design principles

- **Deterministic core, Genie at the edges.** Python on Lakeflow Jobs makes every change; Genie authors, explains, supports approval and audits.
- **Plan before apply, with a human gate.** Nothing changes until a named approver signs the plan hash.
- **Fixed settings are a first-class idea.** The SDK never changes them after creation; it reports the difference and requires an explicit delete-and-recreate decision.
- **Idempotent, never destructive.** Re-running converges mutable state (assets, grants, rules, shared output) and never deletes a room unless the operator asks.
- **A group owns the room**, so access to assets survives people changing roles.
- **Evidence by default.** Every run writes a timestamped evidence record, which turns the SDK into a repeatable, scripted creation procedure regulated customers can qualify.
- **Customer-neutral and reusable.** The same SDK serves pharma/SaMD partners, payer–provider collaborations, ad-tech identity resolution and retail media.

### 8a. Correction log

- **Dec 7, 2026:** packaged clean rooms are two-party (one provider, one consumer). The provider authors hidden notebooks/JARs and can't trigger runs; the consumer is the runner; either party can create the room and designate the provider. Schema, rule A06, the packaged example and tests were updated to match.
- **Dec 21, 2026:** collaborators have no invitation to accept. An invited collaborator's room appears in its metastore once the creator creates it with that collaborator's sharing identifier (observed on the two-metastore demo rooms, Dec 13-14). §1 and §6 were corrected; the kit README and preflight check K01 say the same.

### 9. Open questions

| # | Question | Proposed default |
|---|---|---|
| 1 | Can a JAR analysis be run without the UI (Jobs task or API)? | Confirm with the Clean Rooms team; until then, the UI runs JARs and the SDK records the run afterwards |
| 2 | Can the compliance profile be set in the create request, or only inherited from the creator workspace? | Treat it as inherited and assert it in `preflight` |
| 3 | Does `clean_room_events` record JAR runs? Docs conflict | Evidence pack pulls both the events table and account audit logs |
| 4 | UC grants API securable type for clean rooms | SQL `GRANT` fallback |
| 5 | Should the collaborator kit be a bundle or a notebook? | Bundle for engineering partners, notebook for light-touch partners |
| 6 | Multi-room portfolios (one room per study/trial) | v2: a list of manifests with shared defaults |
| 7 | Genie Clean Room support once it leaves Beta | v2 |

### 10. Build plan

| Build | Scope | Exit criteria |
|---|---|---|
| 0 | L100, L200s (manifest + validation, plan/apply engine, approval gate, collaborator kit, evidence pack, skills), diagrams, example manifest | Design review passed |
| 1 | Wheel (`validate`, `plan`, `apply`) + Bundle 1 + job tasks 1–6 on FEVM (same-metastore dev room) | Room created from the manifest end to end with no manual steps; re-run is a no-op |
| 2 | Separate-metastore collaborator, Bundle 2, `verify` + `evidence`, the four skills | Two-party room with an evidence pack, driven from Genie Code / Genie One |
| 3 | Packaged mode, JAR analyses, validation suite, pilot with a customer team | Customer runs it without help |

### 11. Related

- Genie Ontology Modeled Knowledge SDK: the same manifest-first approach and bundle layout. It uses Genie Build Waves because its steps need judgment; this SDK deliberately doesn't (§5.3).
- mbp repo: genie-build-waves section (kept available for an optional, non-blocking report task).
- `mkgs-databricks-demos/cleanRooms`: the existing VUMC/MUSC demo notebooks, to reuse as the example analyses.
- L200 component designs: [L200-A…F](L200_clean_rooms_sdk.md).
