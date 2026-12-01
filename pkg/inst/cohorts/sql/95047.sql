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
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po
    JOIN @vocabulary_database_schema.concept_ancestor ca ON po.procedure_concept_id = ca.descendant_concept_id
    WHERE po.person_id = vd.person_id
      AND ca.ancestor_concept_id IN (37158404, 4013354, 4230167, 2008008, 2008009, 2788036, 2788037, 2788038, 2007912)
      AND NOT EXISTS (
        SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_niv
        WHERE ca_niv.descendant_concept_id = po.procedure_concept_id
          AND ca_niv.ancestor_concept_id IN (4177224, 4165535)
      )
      AND (
        (po.visit_occurrence_id = vd.visit_occurrence_id AND po.procedure_date <= vd.visit_detail_start_date)
        OR po.procedure_date BETWEEN DATEADD(day, -1, vd.visit_detail_start_date) AND vd.visit_detail_start_date
      )
  );
