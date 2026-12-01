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
aki23_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE a.max_cr >= 2.0 * b.min_cr
     OR (a.max_cr >= 4.0 AND a.max_cr >= b.min_cr + 0.3)
  UNION
  SELECT DISTINCT po.person_id AS subject_id, po.procedure_date AS ev_dt
  FROM @cdm_database_schema.procedure_occurrence po
  JOIN @vocabulary_database_schema.concept_ancestor ca ON po.procedure_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (4120120, 37018292, 4032243)
    AND NOT EXISTS (
      SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_pd
      WHERE ca_pd.descendant_concept_id = po.procedure_concept_id AND ca_pd.ancestor_concept_id = 4324124
    )
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM aki23_hits;
