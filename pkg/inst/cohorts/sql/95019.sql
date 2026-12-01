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
pre_aki AS (
  SELECT DISTINCT a.person_id, a.dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3) OR (a.max_cr >= 1.5 * b.min_cr)
),
iv_neph AS (
  SELECT v.person_id, v.visit_occurrence_id, v.visit_start_date, MIN(de.drug_exposure_start_date) AS idx_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN @cdm_database_schema.drug_exposure de ON de.visit_occurrence_id = v.visit_occurrence_id
  JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
  WHERE YEAR(de.drug_exposure_start_date) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
    AND ca.ancestor_concept_id IN (1707687, 1746114)
    AND de.drug_exposure_start_date IS NOT NULL
  AND (de.route_concept_id IS NULL OR de.route_concept_id NOT IN (4132161, 4186834, 4290759, 4262914, 4184451, 4263689, 4181897, 4262099, 4132711, 4243022))
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_relationship cr_df
    WHERE cr_df.concept_id_1 = de.drug_concept_id
      AND cr_df.relationship_id = 'RxNorm has dose form'
      AND cr_df.concept_id_2 NOT IN (19082103, 19082104, 46234469, 19082106, 19126920)
  )
  GROUP BY v.person_id, v.visit_occurrence_id, v.visit_start_date
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, n.person_id AS subject_id,
       n.idx_dt AS cohort_start_date, n.idx_dt AS cohort_end_date
FROM iv_neph n
WHERE 1 = 1
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_esrd
    JOIN @vocabulary_database_schema.concept_ancestor ca_esrd ON co_esrd.condition_concept_id = ca_esrd.descendant_concept_id
    WHERE co_esrd.person_id = n.person_id
      AND ca_esrd.ancestor_concept_id IN (193782, 443611, 42539502)
      AND co_esrd.condition_start_date <= n.idx_dt
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_krt
    JOIN @vocabulary_database_schema.concept_ancestor ca_krt ON po_krt.procedure_concept_id = ca_krt.descendant_concept_id
    WHERE po_krt.person_id = n.person_id
      AND ca_krt.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
      AND po_krt.procedure_date <= n.idx_dt
  )
  AND NOT EXISTS (
    SELECT 1 FROM pre_aki pa
    WHERE pa.person_id = n.person_id
      AND pa.dt BETWEEN n.visit_start_date AND n.idx_dt
  );
