DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, de.person_id AS subject_id,
       de.drug_exposure_start_date AS cohort_start_date,
       COALESCE(de.drug_exposure_end_date, de.drug_exposure_start_date) AS cohort_end_date
FROM @cdm_database_schema.drug_exposure de
JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id IN (1321341, 1343916, 1135766, 1507835, 1337860)
  AND de.drug_exposure_start_date IS NOT NULL
  AND (de.route_concept_id IS NULL OR de.route_concept_id NOT IN (4132161, 4186834, 4290759, 4262914, 4184451, 4263689, 4181897, 4262099, 4132711, 4243022, 4142048, 4302612))
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_relationship cr_df
    WHERE cr_df.concept_id_1 = de.drug_concept_id
      AND cr_df.relationship_id = 'RxNorm has dose form'
      AND cr_df.concept_id_2 NOT IN (19082103, 19082104, 46234469, 19082106, 19126920)
  )
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_cmb
    WHERE ca_cmb.descendant_concept_id = de.drug_concept_id
      AND ca_cmb.ancestor_concept_id IN (989878, 732893, 1136487, 702774, 951279, 19080512, 1125315, 1119510, 1129625, 1192710, 1130863, 1163944, 738818, 1177480, 1153013, 1201620, 1174888)
  );
