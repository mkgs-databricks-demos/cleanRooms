# Evidence pack: example / 20261209T120000Z-abc123

* Room: `example`
* Run id: `20261209T120000Z-abc123`
* Target: `dev`
* Created: 2026-12-09T12:00:00Z
* Manifest sha256: `<sha256>`
* Live snapshot sha256: `<sha256>`

## Artifacts

| Artifact | Status | sha256 | Bytes |
| --- | --- | --- | --- |
| `manifest.resolved.yml` | present | `<sha256>` | <bytes> |
| `preflight_report.json` | skipped: preflight was not run for this run | - | - |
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
| `events.parquet` | present | `<sha256>` | <bytes> |
| `audit.parquet` | present | `<sha256>` | <bytes> |
| `verify_report.json` | skipped: verify not run for this run | - | - |
| `status_board.json` | present | `<sha256>` | <bytes> |

`summary.md` (this file) is not hashed in itself.

## Run coverage: task_runs.json vs system tables

* Task run ids: 111, 112
* FLAG in task_runs.json but not in `events.parquet`: 112
* FLAG in task_runs.json but not in `audit.parquet`: 111, 112
* FLAG in `audit.parquet` but not in task_runs.json: 999

## Data residency

* Not declared: the manifest has no `data_residency` block (schema 1.3).

## Collaborator status

| Alias | Role | Invited | Joined | Assets contributed | CSP_MISMATCH | Pending reviews |
| --- | --- | --- | --- | --- | --- | --- |
| creator | creator | yes | yes | 2 (creator.study.members, overlap.ipynb) | no | - |
| partner_a | collaborator | yes | yes | 1 (partner_a.study.cohort) | no | overlap.ipynb |
