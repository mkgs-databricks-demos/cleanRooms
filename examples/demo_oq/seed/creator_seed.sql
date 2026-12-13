-- creator seed for examples/demo_oq: the data assets the creator shares in the room.
-- Run by the creator_seed notebook in this folder, which replaces {catalog} with its validated
-- `catalog` widget, runs each statement, then copies the files in seed_files.json into the volumes.
-- (A placeholder instead of a parameter marker because a view body cannot use parameter markers.)
-- Synthetic, non-personal data. Idempotent: IF NOT EXISTS everywhere, so it never replaces
-- existing tables, views or volumes.

CREATE SCHEMA IF NOT EXISTS `{catalog}`.study;

CREATE TABLE IF NOT EXISTS `{catalog}`.study.cohort AS
SELECT concat('pk_', lpad(cast(id AS STRING), 6, '0')) AS patient_key,
       element_at(array('F','M'), cast(id % 2 AS INT) + 1) AS sex,
       cast(18 + id % 70 AS INT) AS age,
       element_at(array('NE','SE','MW','W'), cast(id % 4 AS INT) + 1) AS region,
       to_json(named_struct('bmi', 20 + id % 15, 'a1c', 5 + (id % 40) / 10.0)) AS features
FROM range(1000);

CREATE VIEW IF NOT EXISTS `{catalog}`.study.cohort_summary AS
SELECT region, sex, count(*) AS n
FROM `{catalog}`.study.cohort
GROUP BY region, sex
HAVING count(*) >= 11;

CREATE VOLUME IF NOT EXISTS `{catalog}`.study.files;

CREATE VOLUME IF NOT EXISTS `{catalog}`.study.jars;
