-- partner_a seed for examples/demo_oq (run by the partner, in the partner's own workspace and metastore).
-- Creates the one table partner_a contributes: <catalog>.study.reference_features, which the
-- overlap notebook reads in the room as partner_a.study.reference_features.
-- Keep the schema name `study` and the table name `reference_features`: the room replaces only
-- the catalog with the collaborator alias.
-- Synthetic, non-personal data: 20 rows; rand(42) gives the same rows as the creator's own copy.
-- Idempotent (IF NOT EXISTS). Run in the SQL editor and enter `catalog` when prompted, or run as a
-- SQL file task with a `catalog` parameter. Then add the table to the room (see README.md).

CREATE SCHEMA IF NOT EXISTS IDENTIFIER(:catalog || '.study');

CREATE TABLE IF NOT EXISTS IDENTIFIER(:catalog || '.study.reference_features') AS
SELECT CAST(id AS INT) AS feature_id,
       concat('f_', id) AS feature_name,
       rand(42) AS weight
FROM range(20);

SELECT count(*) AS feature_rows, round(sum(weight), 4) AS weight_total
FROM IDENTIFIER(:catalog || '.study.reference_features');
