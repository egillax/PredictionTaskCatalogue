DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH sc_ins AS (
  SELECT v.person_id, v.visit_occurrence_id, v.visit_start_date,
         MIN(d.drug_exposure_start_date) AS idx_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN @cdm_database_schema.drug_exposure d ON d.visit_occurrence_id = v.visit_occurrence_id
  JOIN @vocabulary_database_schema.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
  WHERE YEAR(d.drug_exposure_start_date) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
    AND ca.ancestor_concept_id = 21600713
    AND (d.route_concept_id IS NULL OR d.route_concept_id != 4171047)
    AND d.drug_exposure_start_date IS NOT NULL
  GROUP BY v.person_id, v.visit_occurrence_id, v.visit_start_date
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, s.person_id AS subject_id,
       s.idx_dt AS cohort_start_date, s.idx_dt AS cohort_end_date
FROM sc_ins s
WHERE NOT EXISTS (
  SELECT 1 FROM @cdm_database_schema.measurement m
  WHERE m.person_id = s.person_id
    AND m.measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235, 3013826, 3033408)
    AND m.measurement_date BETWEEN s.visit_start_date AND s.idx_dt
    AND (
  (m.unit_concept_id = 8840 AND m.value_as_number >= 10.0 AND m.value_as_number <= 70.0)
  OR (m.unit_concept_id = 8753 AND m.value_as_number >= 0.5 AND m.value_as_number <= 3.9)
  OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0)
      AND m.measurement_concept_id IN (3004501, 3000483, 3033408, 4331286, 4144235)
      AND m.value_as_number >= 10.0 AND m.value_as_number <= 70.0)
  OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0)
      AND m.measurement_concept_id IN (3001501, 3013826)
      AND m.value_as_number >= 0.5 AND m.value_as_number <= 3.9)
)
);
