DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262, 9203)
  AND v.visit_start_date IS NOT NULL
  AND (
    co.condition_concept_id = 376713
    OR EXISTS (
      SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca
      WHERE ca.descendant_concept_id = co.condition_concept_id
        AND ca.ancestor_concept_id IN (43530727, 43530674, 42535425)
    )
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_tbi
    JOIN @vocabulary_database_schema.concept_ancestor ca_tbi ON co_tbi.condition_concept_id = ca_tbi.descendant_concept_id
    WHERE co_tbi.visit_occurrence_id = v.visit_occurrence_id
      AND ca_tbi.ancestor_concept_id = 4132546
  );
