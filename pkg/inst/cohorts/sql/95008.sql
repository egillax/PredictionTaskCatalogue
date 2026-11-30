
DELETE FROM @target_database_schema.@target_cohort_table WHERE YEAR(v.visit_end_date) - _per.year_of_birth >= 18
  AND cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id = 255848
  AND co.condition_concept_id != 259992
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);

