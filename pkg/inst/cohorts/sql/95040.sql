DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, m.person_id AS subject_id,
       m.measurement_date AS cohort_start_date, m.measurement_date AS cohort_end_date
FROM @cdm_database_schema.measurement m
WHERE m.measurement_date IS NOT NULL
  AND (
  m.measurement_concept_id IN (3023103, 4154489, 3005456, 4207483)
  AND m.value_as_number >= 5.5 AND m.value_as_number <= 12.0
  AND (
    m.unit_concept_id IN (8753, 9557)
    OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0) AND m.measurement_concept_id IN (3023103, 3005456))
  )
);
