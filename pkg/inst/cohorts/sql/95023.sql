DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.drug_exposure de ON de.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_end_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id IN (21600962, 43534760, 40228152)
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)
  AND EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_af
    JOIN @vocabulary_database_schema.concept_ancestor ca_af ON co_af.condition_concept_id = ca_af.descendant_concept_id
    WHERE co_af.person_id = v.person_id
      AND ca_af.ancestor_concept_id IN (313217, 314665)
      AND co_af.condition_start_date <= v.visit_end_date
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_gib
    JOIN @vocabulary_database_schema.concept_ancestor ca_gib ON co_gib.condition_concept_id = ca_gib.descendant_concept_id
    WHERE co_gib.visit_occurrence_id = v.visit_occurrence_id
      AND ca_gib.ancestor_concept_id IN (192671, 4103703)
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_esrd
    JOIN @vocabulary_database_schema.concept_ancestor ca_esrd ON co_esrd.condition_concept_id = ca_esrd.descendant_concept_id
    WHERE co_esrd.person_id = v.person_id
      AND ca_esrd.ancestor_concept_id IN (193782, 443611, 42539502)
      AND co_esrd.condition_start_date <= v.visit_end_date
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_krt
    JOIN @vocabulary_database_schema.concept_ancestor ca_krt ON po_krt.procedure_concept_id = ca_krt.descendant_concept_id
    WHERE po_krt.person_id = v.person_id
      AND ca_krt.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
      AND po_krt.procedure_date <= v.visit_end_date
  );
