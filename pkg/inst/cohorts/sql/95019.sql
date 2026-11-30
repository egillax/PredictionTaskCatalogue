
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(d.drug_exposure_start_date) AS cohort_start_date,
       MIN(d.drug_exposure_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.drug_exposure d ON d.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
WHERE YEAR(d.drug_exposure_start_date) - _per.year_of_birth >= 18 AND v.visit_concept_id IN (9201, 262)
  AND ca.ancestor_concept_id IN (1707687, 1746114)
  AND d.drug_exposure_start_date IS NOT NULL
GROUP BY v.person_id, v.visit_occurrence_id;

