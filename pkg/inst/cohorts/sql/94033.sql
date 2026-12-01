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
  WHERE NOT EXISTS (
    SELECT 1 FROM egfr_daily p
    WHERE p.person_id = f.person_id AND p.dt <= f.idx_dt AND p.egfr < 30
  )
),
low_follow AS (
  SELECT e.person_id AS subject_id, e.dt AS ev_dt
  FROM egfr_daily e
  JOIN base_egfr b ON e.person_id = b.person_id
  WHERE e.dt > b.idx_dt AND (e.egfr <= 0.60 * b.base_val OR e.egfr < 15)
),
sustained_egfr AS (
  SELECT DISTINCT l2.subject_id, l2.ev_dt
  FROM low_follow l1
  JOIN low_follow l2 ON l1.subject_id = l2.subject_id
   AND l2.ev_dt >= DATEADD(day, 30, l1.ev_dt)
   AND l2.ev_dt <= DATEADD(day, 730, l1.ev_dt)
),
prog_events AS (
  SELECT subject_id, ev_dt FROM sustained_egfr
  UNION
  SELECT co.person_id AS subject_id, co.condition_start_date AS ev_dt
  FROM @cdm_database_schema.condition_occurrence co
  JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (193782, 443611, 42539502)
  UNION
  SELECT po.person_id AS subject_id, po.procedure_date AS ev_dt
  FROM @cdm_database_schema.procedure_occurrence po
  JOIN @vocabulary_database_schema.concept_ancestor ca ON po.procedure_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM prog_events;
