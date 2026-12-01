DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_end_date AS cohort_start_date, vd.visit_detail_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
JOIN @cdm_database_schema.visit_occurrence v ON v.visit_occurrence_id = vd.visit_occurrence_id
JOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id
LEFT JOIN @cdm_database_schema.death d ON vd.person_id = d.person_id
WHERE YEAR(vd.visit_detail_end_date) - _per.year_of_birth >= 18
  AND vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_start_date IS NOT NULL
  AND vd.visit_detail_end_date IS NOT NULL
  AND DATEDIFF(day, vd.visit_detail_start_date, vd.visit_detail_end_date) >= 1
  AND v.visit_end_date > vd.visit_detail_end_date
  AND (d.death_date IS NULL OR d.death_date > vd.visit_detail_end_date);
