# FEVM dev setup report — 2026-12-08

Run by matthew.giglia@databricks.com · catalog `hls_fde_dev` · run-as SP `47c0365e-b1af-429c-b56d-07cfb18b5dc7` · dry run: False

**Result:** PASS (0 failures)

| Step | Status | Detail |
|---|---|---|
| catalog | PASS | exists; owner=aec5be3d-de3c-404c-8e60-feed0f265fd3 |
| schema cleanrooms | PASS | CREATE SCHEMA IF NOT EXISTS `hls_fde_dev`.cleanrooms |
| volume cleanrooms.runs | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.runs |
| volume cleanrooms.plans | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.plans |
| volume cleanrooms.approvals | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.approvals |
| volume cleanrooms.evidence | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.evidence |
| volume cleanrooms.kits | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.kits |
| volume cleanrooms.artifacts | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.artifacts |
| principal check owners: matthew.giglia@databricks.com | PASS | resolves in Unity Catalog |
| principal check approvers: matthew.giglia@databricks.com | PASS | resolves in Unity Catalog |
| principal check runners: matthew.giglia@databricks.com | PASS | resolves in Unity Catalog |
| principal check reviewers: matthew.giglia@databricks.com | PASS | resolves in Unity Catalog |
| remove v1 workspace-local groups | PASS | deleted cr_owners_dev (2126521839581281); deleted cr_approvers_dev (2120325574848631); deleted cr_runners_dev (2123495602823576); deleted cr_reviewers_dev (2120072934663609) |
| USE CATALOG → matthew.giglia@databricks.com | PASS | GRANT USE CATALOG ON CATALOG `hls_fde_dev` TO `matthew.giglia@databricks.com` |
| USE SCHEMA cleanrooms → matthew.giglia@databricks.com | PASS | GRANT USE SCHEMA ON SCHEMA `hls_fde_dev`.cleanrooms TO `matthew.giglia@databricks.com` |
| USE CATALOG → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT USE CATALOG ON CATALOG `hls_fde_dev` TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| USE SCHEMA cleanrooms → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT USE SCHEMA ON SCHEMA `hls_fde_dev`.cleanrooms TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| READ+WRITE runs → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.runs TO `matthew.giglia@databricks.com` |
| READ+WRITE runs → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.runs TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| READ runs → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.runs TO `matthew.giglia@databricks.com` |
| READ+WRITE plans → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.plans TO `matthew.giglia@databricks.com` |
| READ+WRITE plans → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.plans TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| READ plans → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.plans TO `matthew.giglia@databricks.com` |
| READ+WRITE evidence → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.evidence TO `matthew.giglia@databricks.com` |
| READ+WRITE evidence → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.evidence TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| READ evidence → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.evidence TO `matthew.giglia@databricks.com` |
| READ+WRITE kits → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.kits TO `matthew.giglia@databricks.com` |
| READ+WRITE kits → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.kits TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| READ kits → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.kits TO `matthew.giglia@databricks.com` |
| READ+WRITE artifacts → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.artifacts TO `matthew.giglia@databricks.com` |
| READ+WRITE artifacts → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.artifacts TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| READ artifacts → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.artifacts TO `matthew.giglia@databricks.com` |
| WRITE approvals → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.approvals TO `matthew.giglia@databricks.com` |
| READ approvals → matthew.giglia@databricks.com | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.approvals TO `matthew.giglia@databricks.com` |
| READ approvals → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT READ VOLUME ON VOLUME `hls_fde_dev`.cleanrooms.approvals TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| CREATE CLEAN ROOM → matthew.giglia@databricks.com | WARN | UnknownException: (com.databricks.sql.managedcatalog.acl.UnauthorizedAccessException) PERMISSION_DENIED: User is not a metastore admin for Metastore 'metastore_aws_us_east_1'.  JVM stacktrace: com.databricks.sql.managedcatalog.acl.Unauthori |
| CREATE CLEAN ROOM → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | WARN | UnknownException: (com.databricks.sql.managedcatalog.acl.UnauthorizedAccessException) PERMISSION_DENIED: User is not a metastore admin for Metastore 'metastore_aws_us_east_1'.  JVM stacktrace: com.databricks.sql.managedcatalog.acl.Unauthori |
| schema study | PASS | CREATE SCHEMA IF NOT EXISTS `hls_fde_dev`.study |
| table study.cohort | PASS | CREATE TABLE IF NOT EXISTS `hls_fde_dev`.study.cohort AS SELECT concat('pk_', lpad(cast(id AS STRING), 6, '0')) AS patient_key,        element_at(array('F','M'), cast(id % 2 AS INT) + 1) AS sex,        cast(18 + id % 70 AS INT) AS age,      |
| view study.cohort_summary | PASS | CREATE VIEW IF NOT EXISTS `hls_fde_dev`.study.cohort_summary AS SELECT region, sex, count(*) AS n FROM `hls_fde_dev`.study.cohort GROUP BY region, sex HAVING count(*) >= 11 |
| table study.reference_features | PASS | CREATE TABLE IF NOT EXISTS `hls_fde_dev`.study.reference_features AS SELECT cast(id AS INT) AS feature_id, concat('f_', id) AS feature_name, rand(42) AS weight FROM range(20) |
| volume study.files | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.study.files |
| volume study.jars | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.study.jars |
| USE+SELECT study → matthew.giglia@databricks.com | PASS | GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA `hls_fde_dev`.study TO `matthew.giglia@databricks.com` |
| USE+SELECT study → 47c0365e-b1af-429c-b56d-07cfb18b5dc7 | PASS | GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA `hls_fde_dev`.study TO `47c0365e-b1af-429c-b56d-07cfb18b5dc7` |
| OpenSharing / Delta Sharing | PASS | metastore aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d; delta_sharing_scope=DeltaSharingScopeEnum.INTERNAL_AND_EXTERNAL |
| serverless SQL available | PASS | Row(dbr_version='19.16.x-aarch64-photon-scala2.13', dbsql_version=None, u_build_hash='6e752a5d41f14b762b6ed0416a3e401bfcf51860-dirty', r_build_hash='85d455432034a2c9b88fdc13857cc4619fa5d0d8') |
| Clean Rooms API reachable | PASS | 73 rooms visible |