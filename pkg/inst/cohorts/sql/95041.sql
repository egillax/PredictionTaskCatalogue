DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(cr_mgdl) AS min_cr, MAX(cr_mgdl) AS max_cr
  FROM (
    SELECT person_id, measurement_date,
      CASE
        WHEN unit_concept_id = 8749 THEN value_as_number / 88.4
        WHEN (unit_concept_id IS NULL OR unit_concept_id = 0) AND measurement_concept_id IN (3020564, 40762887) THEN value_as_number / 88.4
        WHEN unit_concept_id = 8840 THEN value_as_number
        WHEN (unit_concept_id IS NULL OR unit_concept_id = 0) AND measurement_concept_id IN (3016723, 3051825, 4013964) THEN value_as_number
        ELSE NULL
      END AS cr_mgdl
    FROM @cdm_database_schema.measurement
    WHERE measurement_concept_id IN (3016723, 3020564, 4013964, 3051825, 40762887)
      AND value_as_number IS NOT NULL AND value_as_number > 0
  ) norm_cr
  WHERE cr_mgdl >= 0.2 AND cr_mgdl <= 25.0
  GROUP BY person_id, measurement_date
),
aki_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3)
     OR (a.max_cr >= 1.5 * b.min_cr)
),
first_stay_aki AS (
  SELECT v.person_id, v.visit_occurrence_id, MIN(a.ev_dt) AS aki_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN aki_hits a ON a.subject_id = v.person_id
   AND a.ev_dt BETWEEN v.visit_start_date AND COALESCE(v.visit_end_date, a.ev_dt)
  WHERE YEAR(a.ev_dt) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
  GROUP BY v.person_id, v.visit_occurrence_id
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, f.person_id AS subject_id,
       f.aki_dt AS cohort_start_date, f.aki_dt AS cohort_end_date
FROM first_stay_aki f
WHERE 1 = 1
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_esrd
    JOIN @vocabulary_database_schema.concept_ancestor ca_esrd ON co_esrd.condition_concept_id = ca_esrd.descendant_concept_id
    WHERE co_esrd.person_id = f.person_id
      AND ca_esrd.ancestor_concept_id IN (193782, 443611, 42539502)
      AND co_esrd.condition_start_date <= f.aki_dt
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_krt
    JOIN @vocabulary_database_schema.concept_ancestor ca_krt ON po_krt.procedure_concept_id = ca_krt.descendant_concept_id
    WHERE po_krt.person_id = f.person_id
      AND ca_krt.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
      AND po_krt.procedure_date <= f.aki_dt
  );
