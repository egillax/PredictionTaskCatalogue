
DELETE FROM @target_database_schema.@target_cohort_table WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(p.procedure_date) AS cohort_start_date, MIN(p.procedure_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.procedure_occurrence p ON p.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept c ON c.concept_id = p.procedure_concept_id
WHERE v.visit_concept_id IN (9201, 262)
  AND c.vocabulary_id IN ('ICD10PCS', 'ICD9Proc')
  AND p.procedure_date BETWEEN v.visit_start_date AND v.visit_end_date
  AND LOWER(c.concept_name) NOT LIKE '%diagnostic%'
  AND LOWER(c.concept_name) NOT LIKE '%biopsy%'
  AND LOWER(c.concept_name) NOT LIKE '%dilation%'
  AND LOWER(c.concept_name) NOT LIKE '%percutaneous approach%'
  AND LOWER(c.concept_name) NOT LIKE '%via natural%'
  AND LOWER(c.concept_name) NOT LIKE '%products of conception%'
  AND LOWER(c.concept_name) NOT LIKE '%perineum%'
  AND LOWER(c.concept_name) NOT LIKE '%cesarean%'
  AND (
    LOWER(c.concept_name) LIKE '%resection%' OR LOWER(c.concept_name) LIKE '%bypass%'
    OR LOWER(c.concept_name) LIKE '%replacement%' OR LOWER(c.concept_name) LIKE '%arthroplasty%'
    OR LOWER(c.concept_name) LIKE '%colectomy%' OR LOWER(c.concept_name) LIKE '%gastrectomy%'
    OR LOWER(c.concept_name) LIKE '%craniotomy%' OR LOWER(c.concept_name) LIKE '%cholecystectomy%'
    OR LOWER(c.concept_name) LIKE '%hysterectomy%' OR LOWER(c.concept_name) LIKE '%amputation%'
    OR LOWER(c.concept_name) LIKE '%appendectomy%' OR LOWER(c.concept_name) LIKE '%nephrectomy%'
    OR LOWER(c.concept_name) LIKE '%lobectomy%' OR LOWER(c.concept_name) LIKE '%open approach%'
  )
GROUP BY v.person_id, v.visit_occurrence_id;

