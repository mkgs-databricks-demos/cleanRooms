# Dev setup report — 2026-12-08

Run by <user-email> · catalog `<catalog>` · run-as SP `<service-principal-application-id>` · dry run: False

**Result:** PASS (0 failures)

| Step | Status | Detail |
|---|---|---|
| catalog | PASS | exists; owner=<service-principal-application-id> |
| schema cleanrooms | PASS | CREATE SCHEMA IF NOT EXISTS `<catalog>`.cleanrooms |
| volume cleanrooms.runs | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.cleanrooms.runs |
| volume cleanrooms.plans | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.cleanrooms.plans |
| volume cleanrooms.approvals | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.cleanrooms.approvals |
| volume cleanrooms.evidence | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.cleanrooms.evidence |
| volume cleanrooms.kits | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.cleanrooms.kits |
| volume cleanrooms.artifacts | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.cleanrooms.artifacts |
| principal check owners: <user-email> | PASS | resolves in Unity Catalog |
| principal check approvers: <user-email> | PASS | resolves in Unity Catalog |
| principal check runners: <user-email> | PASS | resolves in Unity Catalog |
| principal check reviewers: <user-email> | PASS | resolves in Unity Catalog |
| remove v1 workspace-local groups | PASS | deleted cr_owners_dev (<object-id>); deleted cr_approvers_dev (<object-id>); deleted cr_runners_dev (<object-id>); deleted cr_reviewers_dev (<object-id>) |
| USE CATALOG → <user-email> | PASS | GRANT USE CATALOG ON CATALOG `<catalog>` TO `<user-email>` |
| USE SCHEMA cleanrooms → <user-email> | PASS | GRANT USE SCHEMA ON SCHEMA `<catalog>`.cleanrooms TO `<user-email>` |
| USE CATALOG → <service-principal-application-id> | PASS | GRANT USE CATALOG ON CATALOG `<catalog>` TO `<service-principal-application-id>` |
| USE SCHEMA cleanrooms → <service-principal-application-id> | PASS | GRANT USE SCHEMA ON SCHEMA `<catalog>`.cleanrooms TO `<service-principal-application-id>` |
| READ+WRITE runs → <user-email> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.runs TO `<user-email>` |
| READ+WRITE runs → <service-principal-application-id> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.runs TO `<service-principal-application-id>` |
| READ runs → <user-email> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.runs TO `<user-email>` |
| READ+WRITE plans → <user-email> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.plans TO `<user-email>` |
| READ+WRITE plans → <service-principal-application-id> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.plans TO `<service-principal-application-id>` |
| READ plans → <user-email> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.plans TO `<user-email>` |
| READ+WRITE evidence → <user-email> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.evidence TO `<user-email>` |
| READ+WRITE evidence → <service-principal-application-id> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.evidence TO `<service-principal-application-id>` |
| READ evidence → <user-email> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.evidence TO `<user-email>` |
| READ+WRITE kits → <user-email> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.kits TO `<user-email>` |
| READ+WRITE kits → <service-principal-application-id> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.kits TO `<service-principal-application-id>` |
| READ kits → <user-email> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.kits TO `<user-email>` |
| READ+WRITE artifacts → <user-email> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.artifacts TO `<user-email>` |
| READ+WRITE artifacts → <service-principal-application-id> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.artifacts TO `<service-principal-application-id>` |
| READ artifacts → <user-email> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.artifacts TO `<user-email>` |
| WRITE approvals → <user-email> | PASS | GRANT READ VOLUME, WRITE VOLUME ON VOLUME `<catalog>`.cleanrooms.approvals TO `<user-email>` |
| READ approvals → <user-email> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.approvals TO `<user-email>` |
| READ approvals → <service-principal-application-id> | PASS | GRANT READ VOLUME ON VOLUME `<catalog>`.cleanrooms.approvals TO `<service-principal-application-id>` |
| CREATE CLEAN ROOM → <user-email> | WARN | UnknownException: (com.databricks.sql.managedcatalog.acl.UnauthorizedAccessException) PERMISSION_DENIED: User is not a metastore admin for the metastore. |
| CREATE CLEAN ROOM → <service-principal-application-id> | WARN | UnknownException: (com.databricks.sql.managedcatalog.acl.UnauthorizedAccessException) PERMISSION_DENIED: User is not a metastore admin for the metastore. |
| schema study | PASS | CREATE SCHEMA IF NOT EXISTS `<catalog>`.study |
| table study.cohort | PASS | CREATE TABLE IF NOT EXISTS `<catalog>`.study.cohort AS SELECT concat('pk_', lpad(cast(id AS STRING), 6, '0')) AS patient_key, ... |
| view study.cohort_summary | PASS | CREATE VIEW IF NOT EXISTS `<catalog>`.study.cohort_summary AS SELECT region, sex, count(*) AS n FROM `<catalog>`.study.cohort GROUP BY region, sex HAVING count(*) >= 11 |
| table study.reference_features | PASS | CREATE TABLE IF NOT EXISTS `<catalog>`.study.reference_features AS SELECT cast(id AS INT) AS feature_id, concat('f_', id) AS feature_name, rand(42) AS weight FROM range(20) |
| volume study.files | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.study.files |
| volume study.jars | PASS | CREATE VOLUME IF NOT EXISTS `<catalog>`.study.jars |
| USE+SELECT study → <user-email> | PASS | GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA `<catalog>`.study TO `<user-email>` |
| USE+SELECT study → <service-principal-application-id> | PASS | GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA `<catalog>`.study TO `<service-principal-application-id>` |
| OpenSharing / Delta Sharing | PASS | metastore <sharing-identifier>; delta_sharing_scope=DeltaSharingScopeEnum.INTERNAL_AND_EXTERNAL |
| serverless SQL available | PASS | (version details omitted) |
| Clean Rooms API reachable | PASS | rooms visible |