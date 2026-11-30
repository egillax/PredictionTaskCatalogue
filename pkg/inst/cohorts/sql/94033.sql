
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;

WITH egfr_daily AS (
  SELECT person_id, measurement_date AS dt, AVG(value_as_number) AS egfr
  FROM @cdm_database_schema.measurement
  WHERE measurement_concept_id IN (40764999, 46236952, 40771922, 36660257, 1619025)
    AND value_as_number > 1 AND value_as_number <= 200
  GROUP BY person_id, measurement_date
),
ckd3_first AS (
  SELECT person_id, MIN(dt) AS idx_dt
  FROM egfr_daily
  WHERE egfr >= 30 AND egfr < 60
  GROUP BY person_id
),
base_egfr AS (
  SELECT f.person_id, f.idx_dt, e.egfr AS base_val
  FROM ckd3_first f
  JOIN egfr_daily e ON f.person_id = e.person_id AND f.idx_dt = e.dt
),
prog_events AS (
  SELECT e.person_id AS subject_id, e.dt AS ev_dt
  FROM egfr_daily e
  JOIN base_egfr b ON e.person_id = b.person_id
  WHERE e.dt > b.idx_dt AND (e.egfr <= 0.60 * b.base_val OR e.egfr < 15)
  UNION
  SELECT co.person_id AS subject_id, co.condition_start_date AS ev_dt
  FROM @cdm_database_schema.condition_occurrence co
  JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (193782, 443611)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM prog_events;

