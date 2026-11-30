
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, person_id AS subject_id, death_date AS cohort_start_date, death_date AS cohort_end_date
FROM @cdm_database_schema.death
WHERE death_date IS NOT NULL;

