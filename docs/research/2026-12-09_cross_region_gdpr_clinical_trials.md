# Cross-region clean rooms and GDPR for global clinical trials

**Matthew Giglia | Field Engineering** · Research note · 2026-12-09 · Status: draft for review

> Architecture guidance, not legal advice. The sponsor's DPO and privacy counsel decide lawful basis, transfer mechanisms and anonymisation thresholds. Platform facts were checked against Databricks public documentation on 2026-12-09 and against the S2 SDK spike runs on the dev workspace (`docs/research/2026-12-09_sdk_spike_*.md`).

## 1. Question

Two (or more) organisations want to collaborate on clinical-trial data in a Databricks clean room, but sit in different regions, for example a US sponsor on AWS `us-east-1` and a data partner or site network in Austria (EU) or Israel. How do GDPR requirements apply, and how should the clean room be set up?

## 2. Short answer

The decision that matters most is **where the central clean room runs**. Each party keeps its data in its own Unity Catalog metastore, but data shared into a room is processed in the central clean room's region. So:

1. Put the **central clean room in an EU region** when any party contributes EU personal data.
2. Release **only agreed, aggregate outputs** to non-EU parties.
3. Treat any output that is still personal data as an international transfer, and cover it with an appropriate mechanism.

## 3. Platform facts that drive the design

| # | Fact | Source |
|---|---|---|
| F1 | Every clean room runs its compute in a **central clean room**, an isolated Databricks-managed serverless environment. The creator picks its cloud and region at create. The cloud must match the creator's workspace cloud; the region can differ. | Docs: Create clean rooms |
| F2 | Collaborators can be in **any cloud or region**. Only the central clean room region must be a supported region. | Docs: Create clean rooms |
| F3 | A central clean room can have **at most two regions other than its own** among its collaborators. | Docs: Create clean rooms |
| F4 | **Raw data leaves a collaborator's region to reach the central clean room region.** The docs advise choosing a central region that meets data residency requirements. | Docs: Create clean rooms |
| F5 | The central room's name, collaborators, region and egress settings are **fixed at create**. A wrong region means a new room. | L100 / L300; spike |
| F6 | Code approval: parties can only run notebooks approved by the other party; only the latest approved version runs. Restricted egress blocks unauthorised storage. | Docs: What is Clean Rooms? |
| F7 | **GPU (AI Runtime) compute can run in a different Geo** from the central room for some GPU types; cross-Geo processing is enabled for Geos outside the US and EU without a compliance security profile. It can affect data residency. | Docs: Run notebooks in clean rooms |
| F8 | The **compliance security profile is inherited from the workspace**; a value in the create request is ignored. | S2 spike probe b (runs 3–5) |
| F9 | The **author's own review does not approve** a notebook; the other collaborator must. | S2 spike probe f (run 5) |
| F10 | **Overwriting a JAR in place does not reset notebook approval**, and a re-run with the old approved etag executes the new bytes. | S2 spike probe f (run 5) |
| F11 | Egress defaults to `RESTRICTED_ACCESS`; FQDN allowlists round-trip. | S2 spike probe e |

Supported central clean room regions (docs, 2026-12-09; the create UI's region picker is authoritative):
* **Azure:** eastus, westus, canadacentral, brazilsouth, northeurope, westeurope, germanywestcentral, australiaeast, centralindia, japaneast, southeastasia.
* **AWS:** confirm in the create UI. The GPU section of the docs lists ca-central-1, eu-west-1, sa-east-1, us-east-1, us-east-2 and us-west-2 for GPU-capable rooms; the planned customer rooms use `eu-west-1`.
* Neither list contains an Austria or Israel region. Austria → use an EU region such as Frankfurt/Ireland/West Europe; Israel → collaborator region only.

## 4. GDPR concepts applied to a clean room

| Topic | What it means here |
|---|---|
| **Personal data** | Pseudonymised trial data (subject IDs, key-coded records) is still personal data. Health data is a special category (Art. 9). Only properly anonymised aggregates fall outside GDPR. |
| **Processing location** | Sharing EU data into a central clean room in a non-EU region is processing outside the EU (F4) and therefore an international transfer for the contributing controller. |
| **Roles** | The sponsor is usually controller (sometimes joint with sites/CROs). Databricks acts as processor to each customer under that customer's agreement. The clean room does not create a data-sharing agreement between the parties; they need their own (joint-controller or controller-to-controller). |
| **Lawful basis** | Set by the protocol and consent: typically Art. 9(2)(j) scientific research or explicit consent, alongside the EU Clinical Trials Regulation (536/2014). New analyses must fit the consented purpose. |
| **EU → Israel** | Israel has an EU adequacy decision; no additional transfer tool is required. Israel's own privacy law applies to Israeli data. |
| **EU → US** | Requires the EU-US Data Privacy Framework (if the recipient is certified) or Standard Contractual Clauses plus a transfer impact assessment. |
| **US → EU** | No GDPR transfer issue. Check HIPAA, the BAA and the sponsor's own policy on PHI leaving the US. |
| **Outputs** | If output tables released to a US party are truly anonymous (aggregate, small-cell suppression), they are outside GDPR. If they are still personal data (row-level pseudonymised results), the release itself is an EU → US transfer. |
| **Accountability** | DPIA for the collaboration, records of processing (Art. 30) for each party, and evidence of who approved which code and which outputs. |

## 5. Reference patterns

### Pattern A (recommended): EU-hosted central room
* Creator: the EU party, or the US sponsor creating the room in an EU region (same cloud as its workspace, F1).
* Central room: EU region (e.g. AWS `eu-central-1`/`eu-west-1`, Azure `germanywestcentral`/`westeurope`).
* Collaborators: US East and Israel are the two "other" regions (fits F3).
* Data flow: EU data stays in the EU; US (and Israeli) data travels to the EU room.
* Outputs: aggregate tables only, k-anonymity threshold (commonly k ≥ 11), no row-level identifiers; the US party receives aggregates.
* Controls: restricted egress with minimal allowlist, notebook approval by the other party (F9), versioned JARs + per-run checksum (F10), no GPU AI Runtime unless the GPU Geo is confirmed in the EU (F7), compliance security profile on every party's workspace (F8).

### Pattern B: US-hosted central room (avoid for EU personal data)
Only acceptable if the EU contribution is already anonymised before it is shared, or if the contributing controller accepts the transfer under DPF/SCCs with a TIA. Harder to defend in a DPIA.

### Pattern C: three or more regions
If collaborators span more than two regions besides the central one (F3), split into multiple rooms (e.g. one EU room per study region) or route a party's contribution through a workspace in an allowed region, subject to that party's own residency rules.

## 6. Example: US East sponsor + Austrian sites + Israeli data partner

| Party | Workspace region | Data contributed | Region constraint |
|---|---|---|---|
| Sponsor (creator) | AWS us-east-1 | protocol, randomisation, CRF data (US sites) | HIPAA/BAA |
| Austrian site network | AWS eu-central-1 | EU subject data (pseudonymised) | GDPR: process in EU |
| Israeli data partner | AWS il-central-1 | real-world data | Israeli law; EU adequacy |

Design: central room in an **EU region**; collaborators' other regions = us-east-1 and il-central-1 (two, F3 OK). Sponsor creates the room on AWS in the EU region. Outputs: aggregate efficacy/safety tables with small-cell suppression; any row-level output stays in the EU party's output catalog.

## 7. Implications for the Clean Rooms SDK (proposal for Build 2)

| ID | Proposal | Where |
|---|---|---|
| R1 | `data_residency` block in the manifest: `zone` (`eu`, `us`, `any`, or a list of allowed central regions), `contributors` per collaborator, `allow_gpu_cross_geo` (default false). | schema 1.3 |
| R2 | Validation rule: central room region must be in the allowed set for the declared zone; fail closed. | manifest rules (A-series) |
| R3 | Validation rule: at most two collaborator regions other than the central region (F3). | manifest rules |
| R4 | Preflight: every party's workspace has the compliance security profile required by the policy (F8). | preflight P07 |
| R5 | Output policy: `outputs.min_cell_size` and `outputs.allow_row_level` (default false in regulated profiles); verify suite checks released outputs. | schema + verify |
| R6 | Evidence pack records central region, collaborator regions, residency zone, egress policy, GPU setting and released outputs per run. | evidence |
| R7 | Region catalogue: a maintained mapping of region → zone (EU/US/other) with a "verified on" date, since supported regions change. | SDK data file |

## 8. Open questions

1. Which zones does the first customer need (EU only, or EU + UK + Switzerland)?
2. Should output anonymisation be enforced by the SDK (verify) or only declared (evidence)?
3. Does the sponsor want the US party to create rooms in EU regions, or the EU party to be creator?
4. AWS supported central-room regions: confirm the current list from the create UI on the dev workspace and the customer account.
5. Cross-account test needs a second metastore (spike probe g), now also needed to test a real cross-region room.

## Sources
* Databricks docs: Create clean rooms — https://learn.microsoft.com/en-us/azure/databricks/clean-rooms/create-clean-room/
* Databricks docs: What is Databricks Clean Rooms? — https://learn.microsoft.com/en-us/azure/databricks/clean-rooms/index/
* Databricks docs: Run notebooks in clean rooms — https://learn.microsoft.com/en-us/azure/databricks/clean-rooms/clean-room-notebook/
* S2 SDK spike findings: `docs/research/2026-12-09_sdk_spike_1209072811af.md`, `2026-12-09_sdk_spike_1209080189a3.md`
