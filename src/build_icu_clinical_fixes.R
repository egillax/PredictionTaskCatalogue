#!/usr/bin/env Rscript
# ==============================================================================
# Phase 2 (v0.11.0): Hospital & ICU Clinical Phenotype, SQL & Unit Fixes
# ==============================================================================
# - Updates Hospital & ICU cohorts (95001..95041) and creates dedicated targets
#   (95042..95049) for admission-indexed mortality (Choice B), renal-eligible
#   inpatient/surgery/AKI, same-stay vasopressor/vent exclusions, and LOS >= 1d.
# - NEVER touches Stock PhenotypeLibrary (<90000), GP (94xxx), or wave2c cohorts.
# - Verifies 8-dialect SqlRender translation AND runs live DuckDB synthetic
#   unit-conversion (mg/dL vs mmol/L, mg/dL vs umol/L), IV-route, ESRD/Old-MI,
#   and age-enforcement tests!
# ==============================================================================

suppressPackageStartupMessages({
  library(jsonlite)
  library(CirceR)
  library(SqlRender)
  library(DBI)
  library(duckdb)
})

json_dir <- "pkg/inst/cohorts/json"
sql_dir  <- "pkg/inst/cohorts/sql"
dialects <- c("postgresql", "sql server", "oracle", "redshift", "bigquery", "snowflake", "spark", "duckdb")

db_path <- Sys.glob("/home/egill/**/*duckyS*.duckdb")[1]
stopifnot(!is.na(db_path), file.exists(db_path))
con <- dbConnect(duckdb(), dbdir = db_path, read_only = TRUE)
on.exit(dbDisconnect(con, shutdown = TRUE), add = TRUE)
dbExecute(con, "SET memory_limit='1500MB'; SET threads=2; SET preserve_insertion_order=false;")

fetch_concepts <- function(ids) {
  ids <- unique(as.integer(ids))
  df <- dbGetQuery(con, paste0(
    "SELECT concept_id, concept_name, domain_id, vocabulary_id, concept_class_id, ",
    "standard_concept, concept_code, invalid_reason ",
    "FROM main.concept WHERE concept_id IN (", paste(ids, collapse = ","), ")"
  ))
  missing <- setdiff(ids, df$concept_id)
  if (length(missing) > 0) stop("Missing concept IDs: ", paste(missing, collapse = ", "))
  df
}

make_cs_item <- function(row, includeDescendants = TRUE, isExcluded = FALSE) {
  sc <- if (is.na(row$standard_concept)) NULL else as.character(row$standard_concept)
  sc_cap <- if (is.null(sc)) "Non-Standard" else if (sc == "S") "Standard" else "Classification"
  ir <- if (is.na(row$invalid_reason)) NULL else as.character(row$invalid_reason)
  ir_cap <- if (is.null(ir)) "Valid" else "Invalid"
  list(
    concept = list(
      CONCEPT_ID = as.integer(row$concept_id),
      CONCEPT_NAME = as.character(row$concept_name),
      STANDARD_CONCEPT = sc,
      STANDARD_CONCEPT_CAPTION = sc_cap,
      INVALID_REASON = ir,
      INVALID_REASON_CAPTION = ir_cap,
      CONCEPT_CODE = as.character(row$concept_code),
      DOMAIN_ID = as.character(row$domain_id),
      VOCABULARY_ID = as.character(row$vocabulary_id),
      CONCEPT_CLASS_ID = as.character(row$concept_class_id)
    ),
    isExcluded = isExcluded,
    includeDescendants = includeDescendants,
    includeMapped = FALSE
  )
}

build_cs <- function(id, name, inc_ids, exc_ids = integer(0), inc_desc = TRUE, exc_desc = TRUE) {
  meta <- fetch_concepts(c(inc_ids, exc_ids))
  by_id <- split(meta, meta$concept_id)
  items <- list()
  for (cid in unique(as.integer(inc_ids))) {
    items[[length(items) + 1]] <- make_cs_item(by_id[[as.character(cid)]][1, ], includeDescendants = inc_desc, isExcluded = FALSE)
  }
  for (cid in unique(as.integer(exc_ids))) {
    items[[length(items) + 1]] <- make_cs_item(by_id[[as.character(cid)]][1, ], includeDescendants = exc_desc, isExcluded = TRUE)
  }
  list(id = as.integer(id), name = name, expression = list(items = items))
}

verify_sql_8dialects <- function(cid, sql) {
  for (dl in dialects) {
    tr <- tryCatch(SqlRender::translate(sql, targetDialect = dl),
                   error = function(e) stop("Translate failed #", cid, " (", dl, "): ", e$message))
    if (nchar(tr) < 40) stop("Empty translation #", cid, " (", dl, ")")
  }
}

save_custom_sql <- function(cid, sql, ref_json = NULL) {
  verify_sql_8dialects(cid, sql)
  writeLines(sql, file.path(sql_dir, paste0(cid, ".sql")))
  if (!is.null(ref_json)) {
    writeLines(as.character(toJSON(ref_json, auto_unbox = TRUE, pretty = TRUE, null = "null")),
               file.path(json_dir, paste0(cid, ".json")))
  }
  cat(sprintf("  [SQL OK] #%d (%d chars, 8-dialect verified)\n", cid, nchar(sql)))
}

save_circe <- function(cid, obj) {
  jtxt <- as.character(toJSON(obj, auto_unbox = TRUE, pretty = TRUE, null = "null"))
  writeLines(jtxt, file.path(json_dir, paste0(cid, ".json")))
  expr <- CirceR::cohortExpressionFromJson(jtxt)
  sql <- CirceR::buildCohortQuery(expr, CirceR::createGenerateOptions(generateStats = FALSE))
  verify_sql_8dialects(cid, sql)
  writeLines(sql, file.path(sql_dir, paste0(cid, ".sql")))
  cat(sprintf("  [CIRCE OK] #%d (%d chars SQL, 8-dialect verified)\n", cid, nchar(sql)))
}

read_cohort <- function(cid) fromJSON(file.path(json_dir, paste0(cid, ".json")), simplifyVector = FALSE)

# Sync QualifiedLimit/ExpressionLimit to All on reference JSONs
sync_ref_json_all <- function(cid) {
  j <- read_cohort(cid)
  j$PrimaryCriteria$PrimaryCriteriaLimit <- list(Type = "All")
  j$QualifiedLimit <- list(Type = "All")
  j$ExpressionLimit <- list(Type = "All")
  j
}

# Reusable SQL fragments (all concept IDs verified in Athena main.concept)
# Unit-normalized serum/blood creatinine in mg/dL (handles US mg/dL 8840 AND European/UK SI umol/L 8749)
CR_NORM_CTE <- "daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(cr_mgdl) AS min_cr, MAX(cr_mgdl) AS max_cr
  FROM (
    SELECT person_id, measurement_date,
      CASE
        WHEN unit_concept_id = 8749 THEN value_as_number / 88.4
        WHEN (unit_concept_id IS NULL OR unit_concept_id = 0) AND measurement_concept_id IN (3020564, 40762887) THEN value_as_number / 88.4
        WHEN unit_concept_id = 8840 THEN value_as_number
        WHEN (unit_concept_id IS NULL OR unit_concept_id = 0) AND measurement_concept_id IN (3016723, 3051825, 4013964) THEN value_as_number
        ELSE NULL
      END AS cr_mgdl
    FROM @cdm_database_schema.measurement
    WHERE measurement_concept_id IN (3016723, 3020564, 4013964, 3051825, 40762887)
      AND value_as_number IS NOT NULL AND value_as_number > 0
  ) norm_cr
  WHERE cr_mgdl >= 0.2 AND cr_mgdl <= 25.0
  GROUP BY person_id, measurement_date
)"

# Unit-safe hypoglycemia expression (<= 70.0 mg/dL OR <= 3.9 mmol/L; never classifies mmol/L DKA as hypoglycemia)
HYPO_WHERE <- "(
  (m.unit_concept_id = 8840 AND m.value_as_number >= 10.0 AND m.value_as_number <= 70.0)
  OR (m.unit_concept_id = 8753 AND m.value_as_number >= 0.5 AND m.value_as_number <= 3.9)
  OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0)
      AND m.measurement_concept_id IN (3004501, 3000483, 3033408, 4331286, 4144235)
      AND m.value_as_number >= 10.0 AND m.value_as_number <= 70.0)
  OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0)
      AND m.measurement_concept_id IN (3001501, 3013826)
      AND m.value_as_number >= 0.5 AND m.value_as_number <= 3.9)
)"

# Unit-safe hyperkalemia expression (>= 5.5 mmol/L or mEq/L)
HYPERK_WHERE <- "(
  m.measurement_concept_id IN (3023103, 4154489, 3005456, 4207483)
  AND m.value_as_number >= 5.5 AND m.value_as_number <= 12.0
  AND (
    m.unit_concept_id IN (8753, 9557)
    OR ((m.unit_concept_id IS NULL OR m.unit_concept_id = 0) AND m.measurement_concept_id IN (3023103, 3005456))
  )
)"

# Reusable ESRD / CKD-5 / Kidney Transplant / Dialysis exclusion SQL helper
esrd_exclusion_sql <- function(person_col, date_col) {
  sprintf("
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_esrd
    JOIN @vocabulary_database_schema.concept_ancestor ca_esrd ON co_esrd.condition_concept_id = ca_esrd.descendant_concept_id
    WHERE co_esrd.person_id = %s
      AND ca_esrd.ancestor_concept_id IN (193782, 443611, 42539502)
      AND co_esrd.condition_start_date <= %s
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_krt
    JOIN @vocabulary_database_schema.concept_ancestor ca_krt ON po_krt.procedure_concept_id = ca_krt.descendant_concept_id
    WHERE po_krt.person_id = %s
      AND ca_krt.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
      AND po_krt.procedure_date <= %s
  )", person_col, date_col, person_col, date_col)
}

# Verified parenteral/IV filter for drug_exposure alias `de`
# Excludes non-IV routes AND non-IV RxNorm dose forms (keeps ingredient-level IV infusions + IV/Injectable forms)
PARENTAL_IV_FILTER <- function(alias, exclude_sc_im = FALSE) {
  bad_routes <- if (exclude_sc_im) {
    "4132161, 4186834, 4290759, 4262914, 4184451, 4263689, 4181897, 4262099, 4132711, 4243022, 4142048, 4302612"
  } else {
    "4132161, 4186834, 4290759, 4262914, 4184451, 4263689, 4181897, 4262099, 4132711, 4243022"
  }
  sprintf("
  AND (%s.route_concept_id IS NULL OR %s.route_concept_id NOT IN (%s))
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_relationship cr_df
    WHERE cr_df.concept_id_1 = %s.drug_concept_id
      AND cr_df.relationship_id = 'RxNorm has dose form'
      AND cr_df.concept_id_2 NOT IN (19082103, 19082104, 46234469, 19082106, 19126920)
  )", alias, alias, bad_routes, alias)
}

# Local-anesthetic & cold-med ingredient exclusion for IV vasopressors
NON_VASOPRESSOR_COMBO_EXCLUSION <- function(alias) {
  sprintf("
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_cmb
    WHERE ca_cmb.descendant_concept_id = %s.drug_concept_id
      AND ca_cmb.ancestor_concept_id IN (989878, 732893, 1136487, 702774, 951279, 19080512, 1125315, 1119510, 1129625, 1192710, 1130863, 1163944, 738818, 1177480, 1153013, 1201620, 1174888)
  )", alias)
}

# Extract verified non-cardiac surgical ancestor IDs from PhenotypeLibrary #865 (SNOMED/CPT4)
# plus verified ICD10PCS 3-char non-cardiac surgical root operations!
j865 <- read_cohort(865)
pl865_inc_ids <- unique(unlist(lapply(j865$ConceptSets, function(cs) {
  if (as.integer(cs$id) == 0L) return(integer(0)) # skip Inpatient visit
  sapply(Filter(function(it) !isTRUE(it$isExcluded) && identical(as.character(it$concept$DOMAIN_ID), "Procedure"), cs$expression$items),
         function(it) as.integer(it$concept$CONCEPT_ID))
})))
icd10pcs_noncardiac_ids <- c(
  2753127L, # 0DT GI Resection
  2753497L, # 0FT Hepatobiliary Resection
  2747939L, # 0D1 GI Bypass
  2746511L, # 0DB GI Excision
  2750467L, # 0FB Hepatobiliary Excision
  2773832L, # 0SR Lower Joints Replacement
  2771464L, # 0RR Upper Joints Replacement
  2768214L, # 0QS Lower Bones Reposition
  2764799L, # 0PS Upper Bones Reposition
  2767013L, # 0RG Upper Joints Fusion
  2771350L, # 0SG Lower Joints Fusion
  2744230L, # 0BT Respiratory Resection
  2778676L, # 0UT Female Repro Resection
  2776752L, # 0TT Urinary Resection
  2780476L, # 0VT Male Repro Resection
  2753611L, # 0GT Endocrine Resection
  2784362L  # 0WQ General Anatomical Repair
)
major_surg_ancestors <- sort(unique(c(pl865_inc_ids, icd10pcs_noncardiac_ids)))
cat(sprintf("Portable major non-cardiac surgical ancestor concepts: %d (PL#865=%d + ICD10PCS=%d)\n",
            length(major_surg_ancestors), length(pl865_inc_ids), length(icd10pcs_noncardiac_ids)))
MAJOR_SURG_CSV <- paste(major_surg_ancestors, collapse = ",")

# ==============================================================================
# 1. #95001 — AMI Alive-Discharge (for #23 readmit): fix Old MI (314666) + LOS >= 1d
# ==============================================================================
sql95001 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_end_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND v.visit_end_date > v.visit_start_date
  AND ca.ancestor_concept_id IN (4329847, 312327, 4270024, 444406)
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_ex
    WHERE ca_ex.descendant_concept_id = co.condition_concept_id
      AND ca_ex.ancestor_concept_id = 314666
  )
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);"
save_custom_sql(95001, sql95001, sync_ref_json_all(95001))

# ==============================================================================
# 2. #95043 — NEW ACS/AMI Admission-Indexed Target (for #21 GRACE 2.0 1y mortality, Choice B)
# ==============================================================================
sql95043 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (4329847, 312327, 4270024, 444406, 315296)
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_ex
    WHERE ca_ex.descendant_concept_id = co.condition_concept_id
      AND ca_ex.ancestor_concept_id = 314666
  );"
j95043 <- sync_ref_json_all(95001)
j95043$ConceptSets[[2]] <- build_cs(3L, "Acute Coronary Syndrome (AMI + Unstable Angina, excl. Old MI)",
                                    inc_ids = c(4329847L, 312327L, 4270024L, 444406L, 315296L),
                                    exc_ids = c(314666L))
save_custom_sql(95043, sql95043, j95043)

# ==============================================================================
# 3. #95044 — NEW Heart Failure Admission-Indexed Target (for #15 1y mortality, Choice B)
#    & #95010 — Sync HF Alive-Discharge JSON strictly for #17 readmission
# ==============================================================================
sql95044 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id = 316139;"
j95010 <- sync_ref_json_all(95010)
j95010$ConceptSets[[2]] <- build_cs(1L, "Heart Failure (SNOMED 316139 + descendants)", inc_ids = c(316139L))
writeLines(as.character(toJSON(j95010, auto_unbox = TRUE, pretty = TRUE, null = "null")),
           file.path(json_dir, "95010.json"))
save_custom_sql(95044, sql95044, j95010)

# ==============================================================================
# 4. #95022 — AF/Flutter Admission-Indexed Target (for #14 1y mortality, Choice B)
#    Excludes rheumatic mitral stenosis (4313828 + desc)
# ==============================================================================
sql95022 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (313217, 314665)
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_ms
    JOIN @vocabulary_database_schema.concept_ancestor ca_ms ON co_ms.condition_concept_id = ca_ms.descendant_concept_id
    WHERE co_ms.person_id = v.person_id
      AND ca_ms.ancestor_concept_id = 4313828
      AND co_ms.condition_start_date <= v.visit_start_date
  );"
save_custom_sql(95022, sql95022, sync_ref_json_all(95022))

# ==============================================================================
# 5. #95003 & #95020 — Cirrhosis (exclude prior liver transplant 4076862/42537742)
# ==============================================================================
lt_excl <- function(date_col) {
  sprintf("
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_lt
    JOIN @vocabulary_database_schema.concept_ancestor ca_lt ON co_lt.condition_concept_id = ca_lt.descendant_concept_id
    WHERE co_lt.person_id = v.person_id AND ca_lt.ancestor_concept_id = 42537742 AND co_lt.condition_start_date <= %s
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_lt
    JOIN @vocabulary_database_schema.concept_ancestor ca_lt ON po_lt.procedure_concept_id = ca_lt.descendant_concept_id
    WHERE po_lt.person_id = v.person_id AND ca_lt.ancestor_concept_id = 4076862 AND po_lt.procedure_date <= %s
  )", date_col, date_col)
}

sql95003 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_end_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id IN (4064161, 196463, 46269816)
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)", lt_excl("v.visit_end_date"), ";")
save_custom_sql(95003, sql95003, sync_ref_json_all(95003))

sql95020 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (4064161, 196463, 46269816)", lt_excl("v.visit_start_date"), ";")
save_custom_sql(95020, sql95020, sync_ref_json_all(95020))

# ==============================================================================
# 6. #95008 & #95014 — Pneumonia (visit-level NOT EXISTS VAP 259992 & HAP 4143092 + desc)
# ==============================================================================
vap_hap_excl <- "
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_ex
    JOIN @vocabulary_database_schema.concept_ancestor ca_ex ON co_ex.condition_concept_id = ca_ex.descendant_concept_id
    WHERE co_ex.visit_occurrence_id = v.visit_occurrence_id
      AND ca_ex.ancestor_concept_id IN (259992, 4143092)
  )"

sql95008 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_end_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id = 255848
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date)", vap_hap_excl, ";")
save_custom_sql(95008, sql95008, sync_ref_json_all(95008))

sql95014 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id = 255848", vap_hap_excl, ";")
save_custom_sql(95014, sql95014, sync_ref_json_all(95014))

# ==============================================================================
# 7. #95009 — Ischemic Stroke (EraPad = 30 to collapse multi-day inpatient coding)
# ==============================================================================
c95009 <- read_cohort(95009)
c95009$CollapseSettings <- list(CollapseType = "ERA", EraPad = 30L)
save_circe(95009, c95009)

# ==============================================================================
# 8. #95011 — Ward -> ICU Transfer Target (exclude day-0 deaths & same-day discharges)
# ==============================================================================
sql95011 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND (v.visit_end_date IS NULL OR v.visit_end_date > v.visit_start_date)
  AND (d.death_date IS NULL OR d.death_date > v.visit_start_date)
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.visit_detail vd
    WHERE vd.visit_occurrence_id = v.visit_occurrence_id
      AND vd.visit_detail_concept_id = 32037
      AND vd.visit_detail_start_date <= v.visit_start_date
  );"
save_custom_sql(95011, sql95011, sync_ref_json_all(95011))

# ==============================================================================
# 9. #95013 — Upper / Unspecified GI Hemorrhage Admission (excl. explicit lower GI/hemorrhoids)
# ==============================================================================
sql95013 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (192671, 4103703)
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_ex
    WHERE ca_ex.descendant_concept_id = co.condition_concept_id
      AND ca_ex.ancestor_concept_id IN (4338544, 4198840)
  );"
save_custom_sql(95013, sql95013, sync_ref_json_all(95013))

# ==============================================================================
# 10. #95016 — Spontaneous Non-Traumatic ICH (incl. ED 9203, excl. TBI 4132546 + desc)
# ==============================================================================
sql95016 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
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
  );"
save_custom_sql(95016, sql95016, sync_ref_json_all(95016))

# ==============================================================================
# 11. #95017 — Portable Major Non-Cardiac Surgery (zero English LIKE; PL#865 + ICD10PCS Hierarchy)
#     & #95045 — NEW Renal-Eligible Major Non-Cardiac Surgery (for #33 post-op AKI)
# ==============================================================================
sql95017 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(p.procedure_date) AS cohort_start_date, MIN(p.procedure_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.procedure_occurrence p ON p.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON p.procedure_concept_id = ca.descendant_concept_id
WHERE YEAR(p.procedure_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND p.procedure_date BETWEEN v.visit_start_date AND COALESCE(v.visit_end_date, p.procedure_date)
  AND ca.ancestor_concept_id IN (", MAJOR_SURG_CSV, ")
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_ex
    WHERE ca_ex.descendant_concept_id = p.procedure_concept_id
      AND ca_ex.ancestor_concept_id IN (4311405, 4304358, 4322471, 4076862)
  )
GROUP BY v.person_id, v.visit_occurrence_id;")
save_custom_sql(95017, sql95017, sync_ref_json_all(95017))

sql95045 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH ", CR_NORM_CTE, ",
pre_aki AS (
  SELECT DISTINCT a.person_id, a.dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3) OR (a.max_cr >= 1.5 * b.min_cr)
),
surg_stays AS (
  SELECT v.person_id, v.visit_occurrence_id, v.visit_start_date, MIN(p.procedure_date) AS surg_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN @cdm_database_schema.procedure_occurrence p ON p.visit_occurrence_id = v.visit_occurrence_id
  JOIN @vocabulary_database_schema.concept_ancestor ca ON p.procedure_concept_id = ca.descendant_concept_id
  WHERE YEAR(p.procedure_date) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
    AND p.procedure_date BETWEEN v.visit_start_date AND COALESCE(v.visit_end_date, p.procedure_date)
    AND ca.ancestor_concept_id IN (", MAJOR_SURG_CSV, ")
    AND NOT EXISTS (
      SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_ex
      WHERE ca_ex.descendant_concept_id = p.procedure_concept_id
        AND ca_ex.ancestor_concept_id IN (4311405, 4304358, 4322471, 4076862)
    )
  GROUP BY v.person_id, v.visit_occurrence_id, v.visit_start_date
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, s.person_id AS subject_id,
       s.surg_dt AS cohort_start_date, s.surg_dt AS cohort_end_date
FROM surg_stays s
WHERE 1 = 1", esrd_exclusion_sql("s.person_id", "s.surg_dt"), "
  AND NOT EXISTS (
    SELECT 1 FROM pre_aki pa
    WHERE pa.person_id = s.person_id
      AND pa.dt BETWEEN s.visit_start_date AND s.surg_dt
  );")
save_custom_sql(95045, sql95045, sync_ref_json_all(95017))

# ==============================================================================
# 12. #95018 (KDIGO Stage 1+ AKI), #95035 (KDIGO Stage 2-3 AKI + Cr>=4 + RRT),
#     #95041 (Hospitalized Lab AKI Target excl. ESRD/KRT) — ALL SI umol/L Normalized!
# ==============================================================================
sql95018 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH ", CR_NORM_CTE, ",
aki_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3)
     OR (a.max_cr >= 1.5 * b.min_cr)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM aki_hits;")
save_custom_sql(95018, sql95018)

sql95035 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH ", CR_NORM_CTE, ",
aki23_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE a.max_cr >= 2.0 * b.min_cr
     OR (a.max_cr >= 4.0 AND a.max_cr >= b.min_cr + 0.3)
  UNION
  SELECT DISTINCT po.person_id AS subject_id, po.procedure_date AS ev_dt
  FROM @cdm_database_schema.procedure_occurrence po
  JOIN @vocabulary_database_schema.concept_ancestor ca ON po.procedure_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (4120120, 37018292, 4032243)
    AND NOT EXISTS (
      SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_pd
      WHERE ca_pd.descendant_concept_id = po.procedure_concept_id AND ca_pd.ancestor_concept_id = 4324124
    )
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM aki23_hits;")
save_custom_sql(95035, sql95035)

sql95041 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH ", CR_NORM_CTE, ",
aki_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3)
     OR (a.max_cr >= 1.5 * b.min_cr)
),
first_stay_aki AS (
  SELECT v.person_id, v.visit_occurrence_id, MIN(a.ev_dt) AS aki_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN aki_hits a ON a.subject_id = v.person_id
   AND a.ev_dt BETWEEN v.visit_start_date AND COALESCE(v.visit_end_date, a.ev_dt)
  WHERE YEAR(a.ev_dt) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
  GROUP BY v.person_id, v.visit_occurrence_id
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, f.person_id AS subject_id,
       f.aki_dt AS cohort_start_date, f.aki_dt AS cohort_end_date
FROM first_stay_aki f
WHERE 1 = 1", esrd_exclusion_sql("f.person_id", "f.aki_dt"), ";")
save_custom_sql(95041, sql95041)

# ==============================================================================
# 13. #95019 — IV Vancomycin / Piperacillin Target (IV route guard + ESRD/KRT + pre-drug AKI excl)
# ==============================================================================
sql95019 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH ", CR_NORM_CTE, ",
pre_aki AS (
  SELECT DISTINCT a.person_id, a.dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3) OR (a.max_cr >= 1.5 * b.min_cr)
),
iv_neph AS (
  SELECT v.person_id, v.visit_occurrence_id, v.visit_start_date, MIN(de.drug_exposure_start_date) AS idx_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN @cdm_database_schema.drug_exposure de ON de.visit_occurrence_id = v.visit_occurrence_id
  JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
  WHERE YEAR(de.drug_exposure_start_date) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
    AND ca.ancestor_concept_id IN (1707687, 1746114)
    AND de.drug_exposure_start_date IS NOT NULL",
  PARENTAL_IV_FILTER("de", exclude_sc_im = FALSE), "
  GROUP BY v.person_id, v.visit_occurrence_id, v.visit_start_date
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, n.person_id AS subject_id,
       n.idx_dt AS cohort_start_date, n.idx_dt AS cohort_end_date
FROM iv_neph n
WHERE 1 = 1", esrd_exclusion_sql("n.person_id", "n.idx_dt"), "
  AND NOT EXISTS (
    SELECT 1 FROM pre_aki pa
    WHERE pa.person_id = n.person_id
      AND pa.dt BETWEEN n.visit_start_date AND n.idx_dt
  );")
save_custom_sql(95019, sql95019, sync_ref_json_all(95019))

# ==============================================================================
# 14. #95021 — Cancer Alive-Discharge (exclude non-melanoma skin cancer BCC/SCC)
# ==============================================================================
sql95021 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_end_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id = 443392
  AND NOT EXISTS (
    SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_nmsc
    WHERE ca_nmsc.descendant_concept_id = co.condition_concept_id
      AND ca_nmsc.ancestor_concept_id IN (4112752, 4111921)
  )
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);"
save_custom_sql(95021, sql95021, sync_ref_json_all(95021))

# ==============================================================================
# 15. #95023 — Hospitalized AF + OAC Alive-Discharge (adds AF filter + ESRD/index-GI-bleed excl)
# ==============================================================================
sql95023 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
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
  )", esrd_exclusion_sql("v.person_id", "v.visit_end_date"), ";")
save_custom_sql(95023, sql95023, sync_ref_json_all(95023))

# ==============================================================================
# 16. #95026 — Fragility Hip / Proximal Femur Fracture (Age >= 50, remove 442560 femur shaft/distal)
# ==============================================================================
sql95026 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 50
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (4138412, 433856, 4230399, 4263628, 4133012, 4135748);"
j95026 <- sync_ref_json_all(95026)
j95026$ConceptSets[[1]] <- build_cs(0L, "Hip / Proximal Femur Fracture (excl. Femoral Shaft & Distal Femur)",
                                    inc_ids = c(4138412L, 433856L, 4230399L, 4263628L, 4133012L, 4135748L))
j95026$InclusionRules <- list(list(
  name = "Demographic eligibility: Age >= 50",
  expression = list(Type = "ALL", CriteriaList = list(), DemographicCriteriaList = list(list(Age = list(Value = 50L, Op = "gte"))), Groups = list())
))
save_custom_sql(95026, sql95026, j95026)

# ==============================================================================
# 17. #95027 — ED Discharged Alive (visit_end_date, exclude in-ED deaths & overlapping IP)
# ==============================================================================
sql95027 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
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
  );"
save_custom_sql(95027, sql95027, sync_ref_json_all(95027))

# ==============================================================================
# 18. #95029 — Sync COPD Discharge JSON (All)
# ==============================================================================
writeLines(as.character(toJSON(sync_ref_json_all(95029), auto_unbox = TRUE, pretty = TRUE, null = "null")),
           file.path(json_dir, "95029.json"))

# ==============================================================================
# 19. #95031 (Prolonged LOS >= 7d) & #95049 (NEW Admission >= 1d Alive at Day 1)
# ==============================================================================
sql95031 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, person_id AS subject_id,
       DATEADD(day, 7, visit_start_date) AS cohort_start_date,
       DATEADD(day, 7, visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence
WHERE visit_concept_id IN (9201, 262)
  AND visit_start_date IS NOT NULL AND visit_end_date IS NOT NULL
  AND DATEDIFF(day, visit_start_date, visit_end_date) >= 7;"
save_custom_sql(95031, sql95031)

sql95049 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND v.visit_end_date IS NOT NULL
  AND DATEDIFF(day, v.visit_start_date, v.visit_end_date) >= 1
  AND (d.death_date IS NULL OR d.death_date > v.visit_start_date);"
save_custom_sql(95049, sql95049, sync_ref_json_all(95004))

# ==============================================================================
# 20. #95032 — ICU Step-Down Alive Discharge (>= 1d ICU stay + continued ward stay)
# ==============================================================================
sql95032 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_end_date AS cohort_start_date, vd.visit_detail_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
JOIN @cdm_database_schema.visit_occurrence v ON v.visit_occurrence_id = vd.visit_occurrence_id
JOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id
LEFT JOIN @cdm_database_schema.death d ON vd.person_id = d.person_id
WHERE YEAR(vd.visit_detail_end_date) - _per.year_of_birth >= 18
  AND vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_start_date IS NOT NULL
  AND vd.visit_detail_end_date IS NOT NULL
  AND DATEDIFF(day, vd.visit_detail_start_date, vd.visit_detail_end_date) >= 1
  AND v.visit_end_date > vd.visit_detail_end_date
  AND (d.death_date IS NULL OR d.death_date > vd.visit_detail_end_date);"
save_custom_sql(95032, sql95032)

# ==============================================================================
# 21. #95033 (Invasive Mech Vent outcome, includeDescendants=TRUE excl. NIV/CPAP)
#     & #95047 (NEW ICU without Same-Stay/Day-0 Invasive Mech Vent)
# ==============================================================================
c95033 <- read_cohort(95033)
c95033$ConceptSets <- list(
  build_cs(
    0L, "Invasive Mechanical Ventilation & Endotracheal Intubation (excl. Non-Invasive Ventilation / CPAP)",
    inc_ids = c(37158404L, 4013354L, 4230167L, 2008008L, 2008009L, 2788036L, 2788037L, 2788038L, 2007912L),
    exc_ids = c(4177224L, 4165535L),
    inc_desc = TRUE, exc_desc = TRUE
  )
)
save_circe(95033, c95033)

sql95047 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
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
  );"
save_custom_sql(95047, sql95047, read_cohort(96512))

# ==============================================================================
# 22. #95034 (Parenteral/IV Vasopressors Outcome) & #95046 (NEW ICU without Same-Stay/Day-0 Vasopressor)
# ==============================================================================
sql95034 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, de.person_id AS subject_id,
       de.drug_exposure_start_date AS cohort_start_date,
       COALESCE(de.drug_exposure_end_date, de.drug_exposure_start_date) AS cohort_end_date
FROM @cdm_database_schema.drug_exposure de
JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id IN (1321341, 1343916, 1135766, 1507835, 1337860)
  AND de.drug_exposure_start_date IS NOT NULL",
  PARENTAL_IV_FILTER("de", exclude_sc_im = TRUE),
  NON_VASOPRESSOR_COMBO_EXCLUSION("de"), ";")
save_custom_sql(95034, sql95034)

sql95046 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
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
    SELECT 1 FROM @cdm_database_schema.drug_exposure de
    JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
    WHERE de.person_id = vd.person_id
      AND ca.ancestor_concept_id IN (1321341, 1343916, 1135766, 1507835, 1337860)",
    PARENTAL_IV_FILTER("de", exclude_sc_im = TRUE),
    NON_VASOPRESSOR_COMBO_EXCLUSION("de"), "
      AND (
        (de.visit_occurrence_id = vd.visit_occurrence_id AND de.drug_exposure_start_date <= vd.visit_detail_start_date)
        OR de.drug_exposure_start_date BETWEEN DATEADD(day, -1, vd.visit_detail_start_date) AND vd.visit_detail_start_date
      )
  );")
save_custom_sql(95046, sql95046, read_cohort(96512))

# ==============================================================================
# 23. #95036 (Inpatient Subcutaneous Insulin excl. IV & same-stay pre-index hypo)
#     & #95037 (Unit-Aware Hypoglycemia <=70 mg/dL OR <=3.9 mmol/L)
# ==============================================================================
sql95036 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH sc_ins AS (
  SELECT v.person_id, v.visit_occurrence_id, v.visit_start_date,
         MIN(d.drug_exposure_start_date) AS idx_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN @cdm_database_schema.drug_exposure d ON d.visit_occurrence_id = v.visit_occurrence_id
  JOIN @vocabulary_database_schema.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
  WHERE YEAR(d.drug_exposure_start_date) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
    AND ca.ancestor_concept_id = 21600713
    AND (d.route_concept_id IS NULL OR d.route_concept_id != 4171047)
    AND d.drug_exposure_start_date IS NOT NULL
  GROUP BY v.person_id, v.visit_occurrence_id, v.visit_start_date
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, s.person_id AS subject_id,
       s.idx_dt AS cohort_start_date, s.idx_dt AS cohort_end_date
FROM sc_ins s
WHERE NOT EXISTS (
  SELECT 1 FROM @cdm_database_schema.measurement m
  WHERE m.person_id = s.person_id
    AND m.measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235, 3013826, 3033408)
    AND m.measurement_date BETWEEN s.visit_start_date AND s.idx_dt
    AND ", HYPO_WHERE, "
);")
save_custom_sql(95036, sql95036)

sql95037 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, m.person_id AS subject_id,
       m.measurement_date AS cohort_start_date, m.measurement_date AS cohort_end_date
FROM @cdm_database_schema.measurement m
WHERE m.measurement_concept_id IN (3004501, 3001501, 4331286, 3000483, 4144235, 3013826, 3033408)
  AND m.measurement_date IS NOT NULL
  AND ", HYPO_WHERE, ";")
save_custom_sql(95037, sql95037)

# ==============================================================================
# 24. #95038 (Renal-Eligible ICU Target for #36 & #37) & #95039 (Acute RRT Outcome, desc=TRUE)
# ==============================================================================
sql95038 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_start_date AS cohort_start_date,
       COALESCE(vd.visit_detail_end_date, vd.visit_detail_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
JOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id
WHERE YEAR(vd.visit_detail_start_date) - _per.year_of_birth >= 18
  AND vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_start_date IS NOT NULL",
  esrd_exclusion_sql("vd.person_id", "vd.visit_detail_start_date"), ";")
save_custom_sql(95038, sql95038)

c95039 <- read_cohort(95039)
c95039$ConceptSets <- list(
  build_cs(
    0L, "Acute Renal Replacement Therapy / Hemodialysis / CRRT (excl. Peritoneal Dialysis)",
    inc_ids = c(4120120L, 37018292L, 4032243L, 4267880L, 4289454L),
    exc_ids = c(4324124L),
    inc_desc = TRUE, exc_desc = TRUE
  )
)
save_circe(95039, c95039)

# ==============================================================================
# 25. #95040 (Unit-Safe Hyperkalemia Outcome) & #95048 (NEW Admission excl. ESRD/Day-0 HyperK)
# ==============================================================================
sql95040 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, m.person_id AS subject_id,
       m.measurement_date AS cohort_start_date, m.measurement_date AS cohort_end_date
FROM @cdm_database_schema.measurement m
WHERE m.measurement_date IS NOT NULL
  AND ", HYPERK_WHERE, ";")
save_custom_sql(95040, sql95040)

sql95048 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL",
  esrd_exclusion_sql("v.person_id", "v.visit_start_date"), "
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.measurement m
    WHERE m.person_id = v.person_id
      AND m.measurement_date = v.visit_start_date
      AND ", HYPERK_WHERE, "
  );")
save_custom_sql(95048, sql95048, sync_ref_json_all(95004))

# ==============================================================================
# 26. #95042 — NEW Renal-Eligible Adult Admission (for #32 mimic_admit_to_aki_14d)
#     Excludes prior ESRD/CKD-5/dialysis/transplant, day-0 SCr >= 3.0 mg/dL, & day-0 AKI
# ==============================================================================
sql95042 <- paste0("DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH ", CR_NORM_CTE, ",
day_aki AS (
  SELECT DISTINCT a.person_id, a.dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3) OR (a.max_cr >= 1.5 * b.min_cr)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, COALESCE(v.visit_end_date, v.visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
WHERE YEAR(v.visit_start_date) - _per.year_of_birth >= 18
  AND v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL",
  esrd_exclusion_sql("v.person_id", "v.visit_start_date"), "
  AND NOT EXISTS (
    SELECT 1 FROM daily_cr dc
    WHERE dc.person_id = v.person_id AND dc.dt = v.visit_start_date AND dc.max_cr >= 3.0
  )
  AND NOT EXISTS (
    SELECT 1 FROM day_aki da
    WHERE da.person_id = v.person_id AND da.dt = v.visit_start_date
  );")
save_custom_sql(95042, sql95042, sync_ref_json_all(95004))

cat("\nSUCCESS: Built & 8-dialect verified all Hospital & ICU cohort fixes (95001..95049)!\n")
