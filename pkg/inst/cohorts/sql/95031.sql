
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, person_id AS subject_id,
       DATEADD(day, 7, visit_start_date) AS cohort_start_date,
       DATEADD(day, 7, visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence
WHERE visit_concept_id IN (9201, 262)
  AND visit_start_date IS NOT NULL AND visit_end_date IS NOT NULL
  AND DATEDIFF(day, visit_start_date, visit_end_date) > 7;

