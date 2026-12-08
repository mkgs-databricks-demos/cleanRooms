# FEVM dev setup report — 2026-12-08

Run by matthew.giglia@databricks.com · catalog `hls_fde_dev` · run-as SP `not set` · dry run: False

**Result:** FAIL (27 failures)

| Step | Status | Detail |
|---|---|---|
| catalog | FAIL | AnalysisException: [RequestId=1b9c10b5-3b69-476f-a472-5fced502af2f ErrorClass=QUOTA_EXCEEDED.UC_RESOURCE_QUOTA_EXCEEDED] Cannot create 1 Catalog(s) in Metastore c0da88f1-c020-4992-b8c9-c828e556889d (estimated count: 5000, limit: 5000).  JVM |
| schema cleanrooms | PASS | CREATE SCHEMA IF NOT EXISTS `hls_fde_dev`.cleanrooms |
| volume cleanrooms.runs | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.runs |
| volume cleanrooms.plans | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.plans |
| volume cleanrooms.approvals | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.approvals |
| volume cleanrooms.evidence | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.evidence |
| volume cleanrooms.kits | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.kits |
| volume cleanrooms.artifacts | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.cleanrooms.artifacts |
| group cr_owners_dev | PASS | created workspace-local group 2126521839581281 |
| group cr_approvers_dev | PASS | created workspace-local group 2120325574848631 |
| group cr_runners_dev | PASS | created workspace-local group 2123495602823576 |
| group cr_reviewers_dev | PASS | created workspace-local group 2120072934663609 |
| approver membership | PASS | no members requested |
| runner membership | PASS | no members requested |
| USE CATALOG → cr_owners_dev | FAIL | AnalysisException: [RequestId=2a4ddcae-3c87-4c16-9ea8-ba5b7e64787f ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| USE SCHEMA cleanrooms → cr_owners_dev | FAIL | AnalysisException: [RequestId=3601bd24-12e1-43a4-85fc-e7a92536ff10 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| USE CATALOG → cr_approvers_dev | FAIL | AnalysisException: [RequestId=82277a44-6037-449f-b8a0-076f68194895 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| USE SCHEMA cleanrooms → cr_approvers_dev | FAIL | AnalysisException: [RequestId=356169c3-ec7a-4cf9-a0e0-91a20ebefbd9 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| USE CATALOG → cr_runners_dev | FAIL | AnalysisException: [RequestId=effd02d1-b761-4a72-b754-789ce067338b ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_runners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCata |
| USE SCHEMA cleanrooms → cr_runners_dev | FAIL | AnalysisException: [RequestId=1e0ac68c-146b-4139-b0c0-f1972348734b ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_runners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCata |
| USE CATALOG → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=34c0c925-710c-45f7-8cc2-597cfe965312 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| USE SCHEMA cleanrooms → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=7e90048b-bc4f-4dec-90d7-5b35ea64048c ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ+WRITE runs → cr_owners_dev | FAIL | AnalysisException: [RequestId=c5937703-9177-4aa0-a8e9-20a4357eafbb ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| READ runs → cr_approvers_dev | FAIL | AnalysisException: [RequestId=3b3b5815-2da7-4cce-928d-96e51676b074 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ runs → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=170a713d-e569-4023-a075-1f716548ca01 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ+WRITE plans → cr_owners_dev | FAIL | AnalysisException: [RequestId=3f89c471-0afd-4ca1-af6d-3e57597bc951 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| READ plans → cr_approvers_dev | FAIL | AnalysisException: [RequestId=a8bb442d-72bb-4daf-a129-fcaee9cb4424 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ plans → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=cda48eb5-c0c6-43b2-91be-fe19b44622c1 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ+WRITE evidence → cr_owners_dev | FAIL | AnalysisException: [RequestId=c92fe2cf-30b5-4318-ba70-ff60a6169b0b ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| READ evidence → cr_approvers_dev | FAIL | AnalysisException: [RequestId=19223027-de25-407f-8af7-556d5e437c3c ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ evidence → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=2382b3c5-b17a-47f5-9feb-80e42277038b ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ+WRITE kits → cr_owners_dev | FAIL | AnalysisException: [RequestId=6a7e02c9-7477-405a-b66b-d2a868fee8ca ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| READ kits → cr_approvers_dev | FAIL | AnalysisException: [RequestId=f2d7be4a-3850-4bea-9aa2-633d639935d6 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ kits → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=e2474d45-968e-4fe7-a347-bbe0dde862c5 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ+WRITE artifacts → cr_owners_dev | FAIL | AnalysisException: [RequestId=3f41206f-a21f-4408-aca9-06799abed05f ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| READ artifacts → cr_approvers_dev | FAIL | AnalysisException: [RequestId=e65165ac-3eb5-4129-b709-0147b7c4c3ee ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ artifacts → cr_reviewers_dev | FAIL | AnalysisException: [RequestId=c6ff5f45-b02e-41be-9e6c-35a434860646 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_reviewers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| WRITE approvals → cr_approvers_dev | FAIL | AnalysisException: [RequestId=8ea8c7ac-ec23-41f3-9205-02cbaa8e4330 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_approvers_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCa |
| READ approvals → cr_owners_dev | FAIL | AnalysisException: [RequestId=cccd2db2-188d-4046-bda6-4d5778bc4c9c ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| CREATE CLEAN ROOM → cr_owners_dev | WARN | AnalysisException: [RequestId=58209067-18cb-4546-a056-a211dcabb973 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| schema study | PASS | CREATE SCHEMA IF NOT EXISTS `hls_fde_dev`.study |
| table study.cohort | PASS | CREATE TABLE IF NOT EXISTS `hls_fde_dev`.study.cohort AS SELECT concat('pk_', lpad(cast(id AS STRING), 6, '0')) AS patient_key,        element_at(array('F','M'), cast(id % 2 AS INT) + 1) AS sex,        cast(18 + id % 70 AS INT) AS age,      |
| view study.cohort_summary | PASS | CREATE VIEW IF NOT EXISTS `hls_fde_dev`.study.cohort_summary AS SELECT region, sex, count(*) AS n FROM `hls_fde_dev`.study.cohort GROUP BY region, sex HAVING count(*) >= 11 |
| table study.reference_features | PASS | CREATE TABLE IF NOT EXISTS `hls_fde_dev`.study.reference_features AS SELECT cast(id AS INT) AS feature_id, concat('f_', id) AS feature_name, rand(42) AS weight FROM range(20) |
| volume study.files | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.study.files |
| volume study.jars | PASS | CREATE VOLUME IF NOT EXISTS `hls_fde_dev`.study.jars |
| USE+SELECT study → cr_owners_dev | FAIL | AnalysisException: [RequestId=4afde508-539e-4eb4-90f8-0a4424bb2966 ErrorClass=PRINCIPAL_DOES_NOT_EXIST.PRINCIPAL_DOES_NOT_EXIST] Could not find principal with name cr_owners_dev.  JVM stacktrace: com.databricks.sql.managedcatalog.UnityCatal |
| OpenSharing / Delta Sharing | PASS | metastore aws:us-east-1:c0da88f1-c020-4992-b8c9-c828e556889d; delta_sharing_scope=DeltaSharingScopeEnum.INTERNAL_AND_EXTERNAL |
| serverless SQL available | PASS | Row(dbr_version='19.16.x-aarch64-photon-scala2.13', dbsql_version=None, u_build_hash='6e752a5d41f14b762b6ed0416a3e401bfcf51860-dirty', r_build_hash='85d455432034a2c9b88fdc13857cc4619fa5d0d8') |
| Clean Rooms API reachable | PASS | 73 rooms visible |