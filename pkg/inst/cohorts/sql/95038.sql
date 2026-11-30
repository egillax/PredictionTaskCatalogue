
DELETE FROM @target_database_schema.@target_cohort_table WHERE YEAR(vd.visit_detail_start_date) - _per.year_of_birth >= 18
  AND cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_start_date AS cohort_start_date,
       COALESCE(vd.visit_detail_end_date, vd.visit_detail_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
JOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id
WHERE vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_start_date IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co
    JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
    WHERE co.person_id = vd.person_id
      AND ca.ancestor_concept_id IN (193782, 443611)
      AND co.condition_start_date <= vd.visit_detail_start_date
  );

