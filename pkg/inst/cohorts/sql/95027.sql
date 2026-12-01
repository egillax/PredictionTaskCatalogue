DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_start_date,
       COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(COALESCE(v.visit_end_date, v.visit_start_date)) - _per.year_of_birth >= 18
  AND v.visit_concept_id = 9203
  AND v.visit_start_date IS NOT NULL
  AND (d.death_date IS NULL OR d.death_date > COALESCE(v.visit_end_date, v.visit_start_date))
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.visit_occurrence v_ip
    WHERE v_ip.person_id = v.person_id
      AND v_ip.visit_concept_id IN (9201, 262)
      AND v_ip.visit_start_date BETWEEN v.visit_start_date AND COALESCE(v.visit_end_date, v.visit_start_date)
  );
