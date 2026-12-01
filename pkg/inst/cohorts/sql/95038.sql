DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_start_date AS cohort_start_date,
       COALESCE(vd.visit_detail_end_date, vd.visit_detail_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
JOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id
WHERE YEAR(vd.visit_detail_start_date) - _per.year_of_birth >= 18
  AND vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_start_date IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_esrd
    JOIN @vocabulary_database_schema.concept_ancestor ca_esrd ON co_esrd.condition_concept_id = ca_esrd.descendant_concept_id
    WHERE co_esrd.person_id = vd.person_id
      AND ca_esrd.ancestor_concept_id IN (193782, 443611, 42539502)
      AND co_esrd.condition_start_date <= vd.visit_detail_start_date
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_krt
    JOIN @vocabulary_database_schema.concept_ancestor ca_krt ON po_krt.procedure_concept_id = ca_krt.descendant_concept_id
    WHERE po_krt.person_id = vd.person_id
      AND ca_krt.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
      AND po_krt.procedure_date <= vd.visit_detail_start_date
  );
