
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, person_id AS subject_id,
       visit_detail_start_date AS cohort_start_date,
       COALESCE(visit_detail_end_date, visit_detail_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_detail
WHERE visit_detail_concept_id = 32037 AND visit_detail_start_date IS NOT NULL;

