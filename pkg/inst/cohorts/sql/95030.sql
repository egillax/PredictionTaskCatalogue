
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM (
  SELECT person_id AS subject_id, death_date AS ev_dt FROM @cdm_database_schema.death WHERE death_date IS NOT NULL
  UNION
  SELECT person_id AS subject_id, visit_start_date AS ev_dt FROM @cdm_database_schema.visit_occurrence WHERE visit_concept_id IN (9201, 262) AND visit_start_date IS NOT NULL
) u;

