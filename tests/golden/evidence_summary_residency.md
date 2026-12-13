# Evidence pack: example / 20261213T120000Z-res001

* Room: `example`
* Run id: `20261213T120000Z-res001`
* Target: `dev`
* Created: 2026-12-13T12:00:00Z
* Manifest sha256: `<sha256>`
* Live snapshot sha256: `<sha256>`

## Artifacts

| Artifact | Status | sha256 | Bytes |
| --- | --- | --- | --- |
| `manifest.resolved.yml` | present | `<sha256>` | <bytes> |
| `preflight_report.json` | present | `<sha256>` | <bytes> |
| `preflight_report.md` | skipped: preflight was not run for this run | - | - |
| `plan.json` | skipped: no plan for this run | - | - |
| `plan.md` | skipped: no plan for this run | - | - |
| `approval.json` | skipped: approval not required (dev policy) | - | - |
| `room_snapshot.json` | present | `<sha256>` | <bytes> |
| `assets.json` | present | `<sha256>` | <bytes> |
| `revisions.json` | present | `<sha256>` | <bytes> |
| `task_runs.json` | present | `<sha256>` | <bytes> |
| `jar_udfs.json` | skipped: no notebook in the manifest uses JAR UDFs | - | - |
| `grants.json` | present | `<sha256>` | <bytes> |
| `events.parquet` | skipped: no SQL executor (pass --warehouse-id or run on a cluster) | - | - |
| `audit.parquet` | skipped: no SQL executor (pass --warehouse-id or run on a cluster) | - | - |
| `verify_report.json` | skipped: verify not run for this run | - | - |
| `status_board.json` | present | `<sha256>` | <bytes> |
| `residency.json` | present | `<sha256>` | <bytes> |

`summary.md` (this file) is not hashed in itself.

## Run coverage: task_runs.json vs system tables

* Task run ids: none
* `events.parquet`: not checked (artifact skipped)
* `audit.parquet`: not checked (artifact skipped)

## Data residency

* Declared: zone `us`, regime `hipaa`, GPU cross-geo not allowed
* Region catalogue: `<catalogue>` (verified <date>)
* Room: `aws/us-east-1` (live), zone `us`, central yes, allowed by zone yes
* Collaborator `creator`: `aws/us-east-1` (live), zone `us`, declared `us`
* Collaborator `partner_a`: `aws/us-east-1` (live), zone `us`, declared `us`
* Residency preflight: P10 fail, P11 pass
* FLAG preflight P10 error: partner_a metastore region eu-west-2 is outside zone us

## Collaborator status

| Alias | Role | Invited | Joined | Assets contributed | CSP_MISMATCH | Pending reviews |
| --- | --- | --- | --- | --- | --- | --- |
| creator | creator | yes | yes | 2 (creator.study.members, overlap.ipynb) | no | - |
| partner_a | collaborator | yes | no | 0 | no | - |
