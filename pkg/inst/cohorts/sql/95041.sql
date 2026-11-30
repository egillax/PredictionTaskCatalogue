
DELETE FROM @target_database_schema.@target_cohort_table WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND cohort_definition_id = @target_cohort_id;
WITH daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(value_as_number) AS min_cr, MAX(value_as_number) AS max_cr
  FROM @cdm_database_schema.measurement
  WHERE measurement_concept_id IN (3016723, 4013964, 3051825) AND value_as_number >= 0.2 AND value_as_number <= 25.0
  GROUP BY person_id, measurement_date
),
aki_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3)
     OR (a.max_cr >= 1.5 * b.min_cr)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(a.ev_dt) AS cohort_start_date, MIN(a.ev_dt) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN aki_hits a ON a.subject_id = v.person_id AND a.ev_dt BETWEEN v.visit_start_date AND v.visit_end_date
WHERE v.visit_concept_id IN (9201, 262)
GROUP BY v.person_id, v.visit_occurrence_id;

