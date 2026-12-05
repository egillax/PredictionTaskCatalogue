DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, m.person_id AS subject_id,
       m.measurement_date AS cohort_start_date, m.measurement_date AS cohort_end_date
FROM @cdm_database_schema.measurement m
WHERE m.measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235, 3013826, 3033408)
  AND m.measurement_date IS NOT NULL
  AND (
  (m.unit_concept_id = 8840 AND m.value_as_number >= 10.0 AND m.value_as_number <= 70.0)
  OR (m.unit_concept_id = 8753 AND m.value_as_number >= 0.5 AND m.value_as_number <= 3.9)
  OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0)
      AND m.measurement_concept_id IN (3004501, 3000483, 3033408, 4331286, 4144235)
      AND m.value_as_number >= 10.0 AND m.value_as_number <= 70.0)
  OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0)
      AND m.measurement_concept_id IN (3001501, 3013826)
      AND m.value_as_number >= 0.5 AND m.value_as_number <= 3.9)
);
