#!/usr/bin/env Rscript
# TaskDiagnosticsV3: Expanded aggregate-only phenotype & prediction-task diagnostic suite
# Builds on inputs/code/TaskDiagnostics.R (v2) with OHDSI CohortDiagnostics / PhenotypeR /
# diagnosePlp / PROBAST+AI best practices (Modules 1-7):
#   M1: Target & Outcome Index Code + Source Code breakdown (with concept names)
#   M2: Orphan Concept scan (high-count DB concepts matching stem/ancestors not in concept set)
#   M3: Temporal Characterization ([-365,-31], [-30,-1], Day 0, [+1,+30] top conditions & drugs)
#   M4: Visit Context & Day-0 Timestamp alignment + Timing buckets (early-events check)
#   M5: Care-site + Calendar-year confounding (exact 5-fold CV auroc_site_plus_year from aggregates)
#   M6: 3-Way Censoring (complete / admin / LTFU / competing death) + post-obs-period death check
#   M7: Lab ETL audit (units, quantiles, baseline check) & GP proxy-outcome corroboration audit
#
# Strict privacy & memory safety:
# - Counts 1..(minCellCount-1) suppressed to -minCellCount (default 5); ZERO patient-level rows exported.
# - Read-only ATTACH to $IPCI_DUCKDB; temporary cohorts live in /tmp scratch DB.
# Run with:
#   systemd-run --user --scope -p MemoryMax=3500M -p MemorySwapMax=0 Rscript --vanilla src/diagnostics/TaskDiagnosticsV3.R

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(PhenotypeLibrary)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

DIAGNOSTICS_VERSION <- 3
MIN_CELL_COUNT <- 5L

OUT_DIR <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/diagnostics_v3/ipci")
dir.create(OUT_DIR, recursive = TRUE, showWarnings = FALSE)

SCRATCH_DB <- "/tmp/ptc_diag_v3_ipci.duckdb"
SPILL_DIR <- "/tmp/duckdb_ptc_spill"
dir.create(SPILL_DIR, recursive = TRUE, showWarnings = FALSE)
unlink(SCRATCH_DB)

con <- dbConnect(
  duckdb(),
  dbdir = SCRATCH_DB,
  config = list(
    memory_limit = "2200MB",
    threads = "2",
    preserve_insertion_order = "false",
    temp_directory = SPILL_DIR
  )
)
on.exit({
  try(dbDisconnect(con, shutdown = TRUE), silent = TRUE)
  unlink(SCRATCH_DB)
}, add = TRUE)

dbExecute(con, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))
dbExecute(con, "CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

# Database release cutoff for separating admin censoring vs true LTFU
db_info <- dbGetQuery(con, "
  SELECT COUNT(*) AS persons,
         (SELECT COUNT(*) FROM cdm.main.death) AS deaths,
         (SELECT MIN(observation_period_start_date) FROM cdm.main.observation_period) AS first_date,
         (SELECT MAX(observation_period_end_date) FROM cdm.main.observation_period) AS last_date
  FROM cdm.main.person
")
DB_LAST_DATE <- as.character(db_info$last_date[1])
cat(sprintf("Connected IPCI version S (READ_ONLY): %d persons, %d deaths, obs span %s .. %s\n",
            db_info$persons[1], db_info$deaths[1], db_info$first_date[1], DB_LAST_DATE))

# Helper: suppress small counts < MIN_CELL_COUNT
suppress_small <- function(x) {
  ifelse(!is.na(x) & x > 0 & x < MIN_CELL_COUNT, -MIN_CELL_COUNT, x)
}

# Helper: extract entry concept set items from Circe JSON (reused from TaskDiagnostics.R)
entry_concept_items <- function(json_str) {
  expr <- jsonlite::fromJSON(json_str, simplifyVector = FALSE)
  ids <- unlist(lapply(expr$PrimaryCriteria$CriteriaList, function(crit) lapply(crit, function(x) x$CodesetId)))
  rows <- lapply(expr$ConceptSets, function(set) {
    if (!set$id %in% ids) return(NULL)
    do.call(rbind, lapply(set$expression$items, function(item) {
      data.frame(
        concept_id = as.numeric(item$concept$CONCEPT_ID),
        include_descendants = as.integer(isTRUE(item$includeDescendants)),
        is_excluded = as.integer(isTRUE(item$isExcluded))
      )
    }))
  })
  res <- do.call(rbind, rows)
  if (is.null(res) || nrow(res) == 0) return(NULL)
  unique(res)
}

# Store concept_set metadata per materialized cohort ID for Modules 1 & 2
cohort_meta <- list()

run_circe <- function(cid, json_str, label) {
  opts <- CirceR::createGenerateOptions(generateStats = FALSE)
  sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(json_str), opts)
  sql <- SqlRender::render(
    sql,
    cdm_database_schema = "cdm.main",
    vocabulary_database_schema = "cdm.main",
    target_database_schema = "main",
    results_database_schema = "main",
    target_cohort_table = "work_cohorts",
    target_cohort_id = cid,
    warnOnMissingParameters = FALSE
  )
  sql <- SqlRender::translate(sql, targetDialect = "duckdb")
  for (s in SqlRender::splitSql(sql)) {
    s <- trimws(s)
    if (nzchar(s)) dbExecute(con, s)
  }
  cohort_meta[[as.character(cid)]] <<- list(
    cid = cid, label = label, kind = "circe", items = entry_concept_items(json_str)
  )
}

run_pl <- function(pid) {
  cd <- PhenotypeLibrary::getPlCohortDefinitionSet(pid)
  run_circe(pid, cd$json[1], sprintf("PL#%d %s", pid, cd$cohortName[1]))
}

run_file <- function(cid, path, label) {
  txt <- paste(readLines(path, warn = FALSE), collapse = "\n")
  run_circe(cid, txt, label)
}

run_sql <- function(cid, label, sql, items_df = NULL, domain_hint = NULL) {
  dbExecute(con, sprintf("DELETE FROM work_cohorts WHERE cohort_definition_id = %d", cid))
  dbExecute(con, sql)
  cohort_meta[[as.character(cid)]] <<- list(
    cid = cid, label = label, kind = "custom_sql", items = items_df, domain_hint = domain_hint
  )
}

cat("=== MATERIALIZING COHORTS FOR 25 IPCI PRIMARY TASKS (POST-V3 REFINEMENTS) ===\n")
t_mat <- Sys.time()
for (pid in c(25, 405, 864, 930, 990, 991, 1009, 1020, 1030, 1071, 1301, 1422)) {
  run_pl(pid)
}

SAS <- file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts")
IPB <- file.path(Sys.getenv("IPB_DIR", "IpciBenchmark"), "cohorts")
run_file(5001, file.path(SAS, "1001.json"), "SAS 1001 Adults general")
run_file(5003, file.path(SAS, "1003.json"), "SAS 1003 COPD")
run_file(5004, file.path(SAS, "2004.json"), "SAS 2004 COPD outcome")
run_file(5005, file.path(SAS, "1005.json"), "SAS 1005 Heart Failure")
run_file(5008, file.path(SAS, "1008.json"), "SAS 1008 T2DM")
run_file(5009, file.path(SAS, "2009.json"), "SAS 2009 MI (GP)")
run_file(5010, file.path(SAS, "2010.json"), "SAS 2010 T2DM outcome")
run_file(5012, file.path(SAS, "3002.json"), "SAS 3002 T2DM 2nd-line")
run_file(5021, file.path(IPB, "target/Incident_HTN_to_HF_3y_target.json"), "IpciBench Incident HTN")
run_file(5022, file.path(IPB, "outcome/Incident_HTN_to_HF_3y_outcome.json"), "IpciBench HF outcome")
run_file(5023, file.path(IPB, "target/Incident_T2DM_to_HF_5y_target.json"), "IpciBench Incident T2DM")
run_file(5025, file.path(IPB, "outcome/Incident_COPD_to_Pneumonia_3y_outcome.json"), "IpciBench Pneumonia (GP)")
run_file(5037, file.path(SAS, "101157.json"), "SAS 101157 PAD/PVD (replaces confounded VTE)")

# Custom GP & lab cohorts (with post-V3 refinements + concept-set metadata for Modules 1 & 2)
run_sql(9001, "Adults >=65 (SAS 1001)", "
  INSERT INTO work_cohorts
  SELECT 9001, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 5001 AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 65
")
run_sql(9002, "Women >=40 (SAS 1001)", "
  INSERT INTO work_cohorts
  SELECT 9002, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 5001 AND p.gender_concept_id = 8532 AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 40
")
run_sql(9003, "Men >=50 (SAS 1001)", "
  INSERT INTO work_cohorts
  SELECT 9003, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 5001 AND p.gender_concept_id = 8507 AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 50
")
run_sql(9004, "Adults >=40 (SAS 1001)", "
  INSERT INTO work_cohorts
  SELECT 9004, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 5001 AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 40
")

# V3 FIX (MACE): add missing SNOMED 443454 (Cerebral infarction + desc) and exclude multi-infarct dementia (379778, 377254)
mace_items <- unique(rbind(
  cohort_meta[["5009"]]$items,
  cohort_meta[["1422"]]$items,
  data.frame(concept_id = c(443454, 379778, 377254), include_descendants = c(1L, 0L, 0L), is_excluded = c(0L, 1L, 1L))
))
run_sql(9005, "GP MACE (MI 2009 + Stroke #1422/+443454 -VascDem + Death #25)", "
  INSERT INTO work_cohorts
  SELECT 9005, subject_id, cohort_start_date, cohort_end_date FROM work_cohorts WHERE cohort_definition_id IN (5009, 25)
  UNION ALL
  SELECT 9005, w.subject_id, w.cohort_start_date, w.cohort_end_date
  FROM work_cohorts w
  WHERE w.cohort_definition_id = 1422
    AND NOT EXISTS (
      SELECT 1 FROM cdm.main.condition_occurrence co
      WHERE co.person_id = w.subject_id AND co.condition_start_date = w.cohort_start_date
        AND co.condition_concept_id IN (379778, 377254)
    )
  UNION ALL
  SELECT 9005, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 443454
", items_df = mace_items)

# V3 FIX (Oral Systemic Corticosteroids): ATC H02AB (21602723) restricted to oral formulations only (excludes Kenacort-A injections & topical/otic/ophthalmic)
oral_h02ab_ids <- dbGetQuery(con, "
  SELECT DISTINCT c.concept_id
  FROM cdm.main.concept_ancestor ca
  JOIN cdm.main.concept c ON c.concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 21602723
    AND c.domain_id = 'Drug'
    AND REGEXP_MATCHES(LOWER(c.concept_name), 'oral|tablet|capsule|lozenge|elixir|syrup')
    AND NOT REGEXP_MATCHES(LOWER(c.concept_name), 'inject|topical|cream|ointment|ophthalmic|otic|nasal|rectal|inhal|syringe|enema|foam')
")$concept_id
oral_h02ab_items <- data.frame(concept_id = oral_h02ab_ids, include_descendants = 0L, is_excluded = 0L)
run_sql(9006, "GP Oral Systemic Corticosteroid Rx (Oral ATC H02AB)", "
  INSERT INTO work_cohorts
  SELECT 9006, d.person_id, d.drug_exposure_start_date, d.drug_exposure_start_date
  FROM cdm.main.drug_exposure d
  JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
  JOIN cdm.main.concept c ON c.concept_id = d.drug_concept_id
  WHERE ca.ancestor_concept_id = 21602723
    AND REGEXP_MATCHES(LOWER(c.concept_name), 'oral|tablet|capsule|lozenge|elixir|syrup')
    AND NOT REGEXP_MATCHES(LOWER(c.concept_name), 'inject|topical|cream|ointment|ophthalmic|otic|nasal|rectal|inhal|syringe|enema|foam')
", items_df = oral_h02ab_items, domain_hint = "Drug")

# V3 FIX (Systemic Steroids target): 1st oral H02AB initiator (replaces SAS 101181 which was >50% topical creams/ear drops)
run_sql(9136, "Oral Systemic Corticosteroid 1st initiator (Oral H02AB)", "
  INSERT INTO work_cohorts
  SELECT 9136, subject_id, MIN(cohort_start_date), MIN(cohort_start_date)
  FROM work_cohorts WHERE cohort_definition_id = 9006 GROUP BY subject_id
", items_df = oral_h02ab_items, domain_hint = "Drug")

# V3 FIX (Asthma target): Diagnosis-confirmed Asthma (SNOMED 317009 descendants, excludes Salbutamol-only entries in PL#334)
run_sql(9134, "Diagnosis-confirmed Asthma (SNOMED 317009 desc)", "
  INSERT INTO work_cohorts
  SELECT 9134, co.person_id, MIN(co.condition_start_date), MIN(co.condition_start_date)
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 317009
  GROUP BY co.person_id
", items_df = data.frame(concept_id = 317009, include_descendants = 1L, is_excluded = 0L), domain_hint = "Condition")

run_sql(9009, "T2DM first Metformin initiator", "
  INSERT INTO work_cohorts
  SELECT 9009, d.person_id, MIN(d.drug_exposure_start_date), MIN(d.drug_exposure_start_date)
  FROM cdm.main.drug_exposure d
  JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 1503297
    AND d.person_id IN (SELECT DISTINCT subject_id FROM work_cohorts WHERE cohort_definition_id = 5008)
  GROUP BY d.person_id
", items_df = data.frame(concept_id = 1503297, include_descendants = 1L, is_excluded = 0L), domain_hint = "Drug")

# V3 FIX (Glycemic failure): add orphan LOINC 3004410 with explicit IFCC/DCCT range guards + 90d post-start blanking [91..455d]
run_sql(9010, "Glycemic failure (HbA1c>=64/8.0% incl 3004410 or 2nd-line)", "
  INSERT INTO work_cohorts
  SELECT 9010, m.person_id, m.measurement_date, m.measurement_date
  FROM cdm.main.measurement m
  WHERE (m.measurement_concept_id = 40762352 AND m.value_as_number >= 64 AND m.value_as_number <= 200)
     OR (m.measurement_concept_id = 42869630 AND m.value_as_number >= 8.0 AND m.value_as_number <= 25.0)
     OR (m.measurement_concept_id = 3004410 AND (
          (m.value_as_number >= 64 AND m.value_as_number <= 200) OR
          (m.value_as_number >= 8.0 AND m.value_as_number <= 25.0)
        ))
  UNION ALL
  SELECT 9010, subject_id, cohort_start_date, cohort_end_date
  FROM work_cohorts WHERE cohort_definition_id = 5012
", items_df = data.frame(concept_id = c(40762352, 42869630, 3004410), include_descendants = c(0L, 0L, 0L), is_excluded = c(0L, 0L, 0L)), domain_hint = "Measurement")

# V3 FIX (Lab eGFR): include all 5 populated IPCI eGFR LOINCs (+36660257 CKD-EPI Cr+CysC, +1619025 CKD-EPI 2021)
dbExecute(con, "
  CREATE TEMP TABLE egfr_vals AS
  SELECT person_id, measurement_date AS dt, MEDIAN(value_as_number) AS egfr
  FROM cdm.main.measurement
  WHERE measurement_concept_id IN (40764999, 46236952, 40771922, 36660257, 1619025)
    AND value_as_number > 1 AND value_as_number <= 200
  GROUP BY person_id, measurement_date
")
egfr_items <- data.frame(concept_id = c(40764999, 46236952, 40771922, 36660257, 1619025), include_descendants = rep(0L, 5), is_excluded = rep(0L, 5))

run_sql(9011, "Lab CKD Stage 3 (first eGFR 30-59.9, 5 LOINCs)", "
  INSERT INTO work_cohorts
  SELECT 9011, person_id, MIN(dt), MIN(dt) FROM egfr_vals WHERE egfr >= 30 AND egfr < 60 GROUP BY person_id
", items_df = egfr_items, domain_hint = "Measurement")

run_sql(9012, "Lab CKD progression (>=40% eGFR drop / <15, 5 LOINCs)", "
  INSERT INTO work_cohorts
  WITH base AS (
    SELECT t.subject_id AS person_id, t.cohort_start_date AS idx_dt, e.egfr AS base_egfr
    FROM work_cohorts t JOIN egfr_vals e ON t.subject_id = e.person_id AND t.cohort_start_date = e.dt
    WHERE t.cohort_definition_id = 9011
  )
  SELECT 9012, e.person_id, e.dt, e.dt
  FROM egfr_vals e JOIN base b ON e.person_id = b.person_id
  WHERE e.dt > b.idx_dt AND (e.egfr <= 0.60 * b.base_egfr OR e.egfr < 15)
  UNION ALL
  SELECT 9012, subject_id, cohort_start_date, cohort_end_date FROM work_cohorts WHERE cohort_definition_id = 930
", items_df = egfr_items, domain_hint = "Measurement")

run_sql(9013, "T2DM with baseline eGFR >= 60 (5 LOINCs)", "
  INSERT INTO work_cohorts
  WITH t2 AS (SELECT subject_id AS person_id, MIN(cohort_start_date) AS t2_dt FROM work_cohorts WHERE cohort_definition_id = 5008 GROUP BY 1),
  low_first AS (SELECT person_id, MIN(dt) AS first_low_dt FROM egfr_vals WHERE egfr < 60 GROUP BY 1)
  SELECT 9013, e.person_id, MIN(e.dt), MIN(e.dt)
  FROM egfr_vals e JOIN t2 ON e.person_id = t2.person_id
  LEFT JOIN low_first lf ON e.person_id = lf.person_id
  WHERE e.egfr >= 60 AND e.dt >= t2.t2_dt AND (lf.first_low_dt IS NULL OR lf.first_low_dt > e.dt)
  GROUP BY e.person_id
", items_df = egfr_items, domain_hint = "Measurement")

run_sql(9014, "Sustained Lab eGFR < 60 (2 vals >=90d, 5 LOINCs)", "
  INSERT INTO work_cohorts
  WITH low AS (SELECT person_id, dt FROM egfr_vals WHERE egfr < 60),
  first_low AS (SELECT person_id, MIN(dt) AS d1 FROM low GROUP BY 1)
  SELECT 9014, l.person_id, MIN(l.dt), MIN(l.dt)
  FROM low l JOIN first_low f ON l.person_id = f.person_id
  WHERE l.dt >= f.d1 + INTERVAL 90 DAY GROUP BY l.person_id
", items_df = egfr_items, domain_hint = "Measurement")
dbExecute(con, "DROP TABLE egfr_vals")

run_sql(9015, "Women Acute UTI (PL#1301 female)", "
  INSERT INTO work_cohorts
  SELECT 9015, c.subject_id, MIN(c.cohort_start_date), MIN(c.cohort_start_date)
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 1301 AND p.gender_concept_id = 8532 GROUP BY c.subject_id
", items_df = cohort_meta[["1301"]]$items)

run_sql(9019, "Diabetic eye disorder (SNOMED 443767 desc)", "
  INSERT INTO work_cohorts
  SELECT 9019, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 443767
", items_df = data.frame(concept_id = 443767, include_descendants = 1L, is_excluded = 0L), domain_hint = "Condition")

cat(sprintf("Materialized all cohorts in %.1fs\n", as.numeric(difftime(Sys.time(), t_mat, units = "secs"))))

# ----------------------------------------------------------------------------
# HELPER FUNCTIONS FOR MODULES 1-7
# ----------------------------------------------------------------------------

# Resolve concept_set items into a temp table #cs_ids(concept_id, domain_id)
build_concept_set_table <- function(items_df) {
  dbExecute(con, "DROP TABLE IF EXISTS cs_items; DROP TABLE IF EXISTS cs_ids;")
  if (is.null(items_df) || nrow(items_df) == 0) return(character(0))
  dbWriteTable(con, "cs_items", items_df, temporary = TRUE, overwrite = TRUE)
  dbExecute(con, "
    CREATE TEMP TABLE cs_ids AS
    SELECT DISTINCT c.concept_id, c.domain_id
    FROM (
      SELECT a.descendant_concept_id AS concept_id FROM cs_items i
      JOIN cdm.main.concept_ancestor a ON a.ancestor_concept_id = i.concept_id
      WHERE i.include_descendants = 1 AND i.is_excluded = 0
      UNION ALL
      SELECT i.concept_id FROM cs_items i WHERE i.include_descendants = 0 AND i.is_excluded = 0
    ) inc
    JOIN cdm.main.concept c ON c.concept_id = inc.concept_id
    WHERE c.concept_id NOT IN (
      SELECT a.descendant_concept_id FROM cs_items i
      JOIN cdm.main.concept_ancestor a ON a.ancestor_concept_id = i.concept_id
      WHERE i.include_descendants = 1 AND i.is_excluded = 1
      UNION ALL
      SELECT i.concept_id FROM cs_items i WHERE i.include_descendants = 0 AND i.is_excluded = 1
    )
  ")
  dbGetQuery(con, "SELECT DISTINCT domain_id FROM cs_ids")$domain_id
}

# Module 1: Index Event Breakdown (standard + source concepts) for a cohort sample table (subject_id, event_dt)
compute_index_codes <- function(task_id, role, cid, sample_tbl) {
  meta <- cohort_meta[[as.character(cid)]]
  if (is.null(meta) || is.null(meta$items)) return(NULL)
  domains <- build_concept_set_table(meta$items)
  dom_map <- list(
    Condition   = c("condition_occurrence", "condition_concept_id", "condition_source_value", "condition_start_date"),
    Drug        = c("drug_exposure", "drug_concept_id", "drug_source_value", "drug_exposure_start_date"),
    Measurement = c("measurement", "measurement_concept_id", "measurement_source_value", "measurement_date"),
    Procedure   = c("procedure_occurrence", "procedure_concept_id", "procedure_source_value", "procedure_date"),
    Observation = c("observation", "observation_concept_id", "observation_source_value", "observation_date")
  )
  use_doms <- intersect(domains, names(dom_map))
  if (length(use_doms) == 0) return(NULL)
  parts <- vapply(use_doms, function(d) {
    m <- dom_map[[d]]
    sprintf("
      SELECT r.person_id AS subject_id, r.%s AS concept_id, COALESCE(CAST(r.%s AS VARCHAR), '') AS source_val
      FROM cdm.main.%s r
      JOIN %s s ON s.subject_id = r.person_id AND r.%s = s.event_dt
      JOIN cs_ids cs ON cs.concept_id = r.%s
    ", m[2], m[3], m[1], sample_tbl, m[4], m[2])
  }, character(1))
  q <- sprintf("
    WITH hits AS (%s),
    tot AS (SELECT COUNT(DISTINCT subject_id) AS n_tot FROM %s)
    SELECT h.concept_id, c.concept_name, c.vocabulary_id, c.domain_id,
           STRING_AGG(DISTINCT NULLIF(h.source_val, ''), ', ') FILTER (WHERE h.source_val != '') AS sample_source_vals,
           COUNT(DISTINCT h.subject_id) AS n_persons,
           ROUND(100.0 * COUNT(DISTINCT h.subject_id) / NULLIF((SELECT n_tot FROM tot), 0), 2) AS pct_of_sample
    FROM hits h
    JOIN cdm.main.concept c ON c.concept_id = h.concept_id
    GROUP BY 1, 2, 3, 4
    ORDER BY n_persons DESC
    LIMIT 10
  ", paste(parts, collapse = " UNION ALL "), sample_tbl)
  df <- dbGetQuery(con, q)
  if (nrow(df) == 0) return(NULL)
  df$sample_source_vals <- substr(ifelse(is.na(df$sample_source_vals), "", df$sample_source_vals), 1, 80)
  df$n_persons <- suppress_small(df$n_persons)
  cbind(task_id = task_id, role = role, cohort_id = cid, df, stringsAsFactors = FALSE)
}

# Module 2: Orphan Concept Scan against main.concept_counts (lexical + parent-neighbor concepts not in cs_ids)
compute_orphans <- function(task_id, role, cid, kw_regex) {
  if (!nzchar(kw_regex)) return(NULL)
  meta <- cohort_meta[[as.character(cid)]]
  if (is.null(meta) || is.null(meta$items)) return(NULL)
  domains <- build_concept_set_table(meta$items)
  dom_filter <- if (length(domains)) paste0("AND c.domain_id IN (", paste(sprintf("'%s'", domains), collapse = ","), ")") else ""
  q <- sprintf("
    SELECT c.concept_id, c.concept_name, c.domain_id, c.vocabulary_id, cc.person_count
    FROM cdm.main.concept_counts cc
    JOIN cdm.main.concept c ON c.concept_id = cc.concept_id
    WHERE c.standard_concept = 'S'
      AND cc.person_count >= 500
      %s
      AND REGEXP_MATCHES(LOWER(c.concept_name), '%s')
      AND c.concept_id NOT IN (SELECT concept_id FROM cs_ids)
    ORDER BY cc.person_count DESC
    LIMIT 8
  ", dom_filter, kw_regex)
  df <- tryCatch(dbGetQuery(con, q), error = function(e) data.frame())
  if (nrow(df) == 0) return(NULL)
  df$person_count <- suppress_small(df$person_count)
  cbind(task_id = task_id, role = role, cohort_id = cid, df, stringsAsFactors = FALSE)
}

# Module 3: Temporal Characterization around Outcome entry ([-365,-31], [-30,-1], Day 0, [+1,+30]) on <=5,000 cases
compute_temporal_profile <- function(task_id, sample_tbl) {
  n_samp <- dbGetQuery(con, sprintf("SELECT COUNT(*) AS n FROM %s", sample_tbl))$n[1]
  if (n_samp == 0) return(NULL)
  q_cond <- sprintf("
    WITH ev AS (
      SELECT s.subject_id, co.condition_concept_id AS concept_id,
             CASE WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                  WHEN co.condition_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                  WHEN co.condition_start_date = s.event_dt THEN 'day0'
                  WHEN co.condition_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
             END AS win
      FROM %s s
      JOIN cdm.main.condition_occurrence co ON co.person_id = s.subject_id
       AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
    )
    SELECT 'Condition' AS domain, e.concept_id, c.concept_name,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / %d, 1) AS pct_m365_m31,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / %d, 1) AS pct_m30_m1,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / %d, 1) AS pct_day0,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / %d, 1) AS pct_p1_p30,
           COUNT(DISTINCT subject_id) AS any_n
    FROM ev e JOIN cdm.main.concept c ON c.concept_id = e.concept_id
    WHERE e.win IS NOT NULL
    GROUP BY 1, 2, 3
    ORDER BY pct_day0 DESC, pct_m30_m1 DESC, any_n DESC
    LIMIT 8
  ", sample_tbl, n_samp, n_samp, n_samp, n_samp)

  q_drug <- sprintf("
    WITH ev AS (
      SELECT s.subject_id, ca.ancestor_concept_id AS concept_id,
             CASE WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt - INTERVAL 31 DAY THEN 'm365_m31'
                  WHEN d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY THEN 'm30_m1'
                  WHEN d.drug_exposure_start_date = s.event_dt THEN 'day0'
                  WHEN d.drug_exposure_start_date BETWEEN s.event_dt + INTERVAL 1 DAY AND s.event_dt + INTERVAL 30 DAY THEN 'p1_p30'
             END AS win
      FROM %s s
      JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
       AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 365 DAY AND s.event_dt + INTERVAL 30 DAY
      JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
      JOIN cdm.main.concept ac ON ca.ancestor_concept_id = ac.concept_id
       AND ac.vocabulary_id = 'ATC' AND ac.concept_class_id = 'ATC 4th'
    )
    SELECT 'Drug_ATC4' AS domain, e.concept_id, c.concept_name,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m365_m31' THEN subject_id END) / %d, 1) AS pct_m365_m31,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='m30_m1'   THEN subject_id END) / %d, 1) AS pct_m30_m1,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='day0'     THEN subject_id END) / %d, 1) AS pct_day0,
           ROUND(100.0 * COUNT(DISTINCT CASE WHEN win='p1_p30'   THEN subject_id END) / %d, 1) AS pct_p1_p30,
           COUNT(DISTINCT subject_id) AS any_n
    FROM ev e JOIN cdm.main.concept c ON c.concept_id = e.concept_id
    WHERE e.win IS NOT NULL
    GROUP BY 1, 2, 3
    ORDER BY pct_day0 DESC, pct_p1_p30 DESC, any_n DESC
    LIMIT 6
  ", sample_tbl, n_samp, n_samp, n_samp, n_samp)

  df <- rbind(dbGetQuery(con, q_cond), dbGetQuery(con, q_drug))
  if (nrow(df) == 0) return(NULL)
  df$any_n <- suppress_small(df$any_n)
  cbind(task_id = task_id, df, stringsAsFactors = FALSE)
}

# Module 5: Exact unbiased 5-fold CV AUROC of (care_site_id + index_year) computed purely from aggregate cell counts
compute_site_year_auroc <- function(cell_df) {
  if (nrow(cell_df) == 0 || sum(cell_df$pos) < 20 || sum(cell_df$neg) < 20) return(NA_real_)
  set.seed(20261126)
  K <- 5L
  # Deterministic multinomial split of aggregate cell counts into 5 folds (zero patient rows needed!)
  split_counts <- function(cnt_vec) {
    mat <- matrix(0L, nrow = length(cnt_vec), ncol = K)
    for (i in seq_along(cnt_vec)) {
      n <- as.integer(cnt_vec[i])
      if (n <= 0L) next
      base <- n %/% K
      rem <- n %% K
      mat[i, ] <- base
      if (rem > 0L) mat[i, sample.int(K, rem)] <- base + 1L
    }
    mat
  }
  pos_f <- split_counts(cell_df$pos)
  neg_f <- split_counts(cell_df$neg)

  # Weighted AUROC from (score, pos_w, neg_w)
  weighted_auc <- function(sc, pw, nw) {
    keep <- (pw + nw) > 0
    sc <- sc[keep]; pw <- as.numeric(pw[keep]); nw <- as.numeric(nw[keep])
    tot_p <- sum(pw); tot_n <- sum(nw)
    if (tot_p == 0 || tot_n == 0) return(NA_real_)
    # Group exact ties
    ord <- order(sc)
    sc <- sc[ord]; pw <- pw[ord]; nw <- nw[ord]
    g <- cumsum(c(TRUE, diff(sc) != 0))
    p_g <- as.numeric(tapply(pw, g, sum))
    n_g <- as.numeric(tapply(nw, g, sum))
    cum_n_below <- c(0, cumsum(n_g)[-length(n_g)])
    # Concordant + 0.5 * ties
    sum(p_g * (cum_n_below + 0.5 * n_g)) / (tot_p * tot_n)
  }

  aucs <- numeric(K)
  m_smooth <- 20.0
  for (k in seq_len(K)) {
    p_tr <- rowSums(pos_f[, -k, drop = FALSE])
    n_tr <- rowSums(neg_f[, -k, drop = FALSE])
    p_te <- pos_f[, k]
    n_te <- neg_f[, k]
    p0 <- (sum(p_tr) + 1) / (sum(p_tr + n_tr) + 2)
    logit <- function(p) log(pmin(pmax(p, 1e-6), 1 - 1e-6) / (1 - pmin(pmax(p, 1e-6), 1 - 1e-6)))
    # Smoothed site & year additive log-odds
    s_p <- tapply(p_tr, cell_df$care_site_id, sum)
    s_t <- tapply(p_tr + n_tr, cell_df$care_site_id, sum)
    site_rate <- (s_p + m_smooth * p0) / (s_t + m_smooth)

    y_p <- tapply(p_tr, cell_df$idx_yr, sum)
    y_t <- tapply(p_tr + n_tr, cell_df$idx_yr, sum)
    yr_rate <- (y_p + m_smooth * p0) / (y_t + m_smooth)

    sc <- logit(site_rate[as.character(cell_df$care_site_id)]) +
          logit(yr_rate[as.character(cell_df$idx_yr)]) - logit(p0)
    aucs[k] <- weighted_auc(sc, p_te, n_te)
  }
  round(mean(aucs, na.rm = TRUE), 4)
}

# Module 7: Proxy corroboration & Lab ETL audits
compute_corroboration_or_lab <- function(task_id, case_tbl, elig_tbl) {
  out <- list(audit_type = "", metric_summary = "", flag = "")
  if (task_id %in% c("asthma_to_severe_exacerbation_1y", "copd_to_acute_exacerbation_180d")) {
    # Check % of steroid bursts with respiratory dx/inhaler/antibiotic within +-14d vs unrelated indication (gout/RA/PMR/IBD)
    r <- dbGetQuery(con, sprintf("
      WITH tot AS (SELECT COUNT(*) AS n FROM %s),
      resp_dx AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.condition_occurrence co ON co.person_id = s.subject_id
         AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 14 DAY AND s.event_dt + INTERVAL 14 DAY
        JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id IN (317009, 255573, 255848, 260139, 320136, 4170143)
      ),
      abx_or_inh AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
         AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 14 DAY AND s.event_dt + INTERVAL 14 DAY
        JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id IN (21602796, 21603248)
      ),
      alt_ind AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.condition_occurrence co ON co.person_id = s.subject_id
         AND co.condition_start_date BETWEEN s.event_dt - INTERVAL 14 DAY AND s.event_dt + INTERVAL 14 DAY
        JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id IN (440674, 80809, 255348, 4074815)
      )
      SELECT (SELECT n FROM tot) AS n_samp,
             (SELECT COUNT(*) FROM resp_dx) AS n_resp_dx,
             (SELECT COUNT(*) FROM abx_or_inh) AS n_abx_inh,
             (SELECT COUNT(*) FROM (SELECT subject_id FROM resp_dx UNION SELECT subject_id FROM abx_or_inh) u) AS n_resp_any,
             (SELECT COUNT(*) FROM alt_ind) AS n_alt_ind
    ", case_tbl, case_tbl, case_tbl, case_tbl))
    pct_resp <- round(100 * r$n_resp_any[1] / max(1, r$n_samp[1]), 1)
    pct_dx <- round(100 * r$n_resp_dx[1] / max(1, r$n_samp[1]), 1)
    pct_alt <- round(100 * r$n_alt_ind[1] / max(1, r$n_samp[1]), 1)
    out <- list(
      audit_type = "proxy_corroboration",
      metric_summary = sprintf("Within +/-14d of steroid Rx: %.1f%% resp dx/inhaler/abx (%.1f%% resp dx); %.1f%% non-resp steroid dx (gout/RA/PMR/IBD)", pct_resp, pct_dx, pct_alt),
      flag = ifelse(pct_resp < 50, "proxy-corroboration-low", "")
    )
  } else if (task_id == "first_vte_to_recurrent_vte_3y") {
    r <- dbGetQuery(con, sprintf("
      WITH tot AS (SELECT COUNT(*) AS n FROM %s),
      oac AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
         AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 14 DAY AND s.event_dt + INTERVAL 14 DAY
        JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id = 21600961
      ),
      prev30 AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN work_cohorts w ON w.cohort_definition_id = 1005 AND w.subject_id = s.subject_id
         AND w.cohort_start_date BETWEEN s.event_dt - INTERVAL 30 DAY AND s.event_dt - INTERVAL 1 DAY
      )
      SELECT (SELECT n FROM tot) AS n_samp,
             (SELECT COUNT(*) FROM oac) AS n_oac,
             (SELECT COUNT(*) FROM prev30) AS n_prev30
    ", case_tbl, case_tbl, case_tbl))
    pct_oac <- round(100 * r$n_oac[1] / max(1, r$n_samp[1]), 1)
    pct_p30 <- round(100 * r$n_prev30[1] / max(1, r$n_samp[1]), 1)
    out <- list(
      audit_type = "proxy_corroboration",
      metric_summary = sprintf("Recurrent VTE +/-14d antithrombotic Rx: %.1f%%; VTE code in prior 30d (carry-over risk): %.1f%%", pct_oac, pct_p30),
      flag = ifelse(pct_p30 > 20 || pct_oac < 35, "proxy-corroboration-review", "")
    )
  } else if (task_id == "women_uti_to_recurrent_uti_180d") {
    r <- dbGetQuery(con, sprintf("
      WITH tot AS (SELECT COUNT(*) AS n FROM %s),
      abx AS (
        SELECT DISTINCT s.subject_id FROM %s s
        JOIN cdm.main.drug_exposure d ON d.person_id = s.subject_id
         AND d.drug_exposure_start_date BETWEEN s.event_dt - INTERVAL 7 DAY AND s.event_dt + INTERVAL 7 DAY
        JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
        WHERE ca.ancestor_concept_id = 21602796
      )
      SELECT (SELECT n FROM tot) AS n_samp, (SELECT COUNT(*) FROM abx) AS n_abx
    ", case_tbl, case_tbl))
    pct_abx <- round(100 * r$n_abx[1] / max(1, r$n_samp[1]), 1)
    out <- list(
      audit_type = "proxy_corroboration",
      metric_summary = sprintf("Recurrent UTI [29..180d] corroborated by antibiotic Rx (ATC J01) within +/-7d: %.1f%%", pct_abx),
      flag = ifelse(pct_abx < 50, "proxy-corroboration-low", "")
    )
  } else if (task_id == "t2dm_to_diabetic_retinopathy_5y") {
    r <- dbGetQuery(con, sprintf("
      SELECT c.concept_name, COUNT(DISTINCT s.subject_id) AS n
      FROM %s s
      JOIN cdm.main.condition_occurrence co ON co.person_id = s.subject_id AND co.condition_start_date = s.event_dt
      JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id AND ca.ancestor_concept_id = 443767
      JOIN cdm.main.concept c ON c.concept_id = co.condition_concept_id
      GROUP BY 1 ORDER BY 2 DESC LIMIT 4
    ", case_tbl))
    tot_n <- max(1, dbGetQuery(con, sprintf("SELECT COUNT(*) AS n FROM %s", case_tbl))$n[1])
    parts <- sprintf("%s (%.1f%%)", r$concept_name, 100 * r$n / tot_n)
    has_cat <- any(grepl("cataract", r$concept_name, ignore.case = TRUE) & (100 * r$n / tot_n) > 15)
    out <- list(
      audit_type = "concept_specificity",
      metric_summary = paste("SNOMED 443767 breakdown:", paste(parts, collapse = "; ")),
      flag = ifelse(has_cat, "specificity-check-cataract", "")
    )
  } else if (task_id == "t2dm_metformin_to_glycemic_failure_1y") {
    r <- dbGetQuery(con, sprintf("
      WITH base_hba1c AS (
        SELECT e.subject_id,
               MAX(CASE WHEN m.measurement_concept_id = 40762352 THEN m.value_as_number
                        WHEN m.measurement_concept_id = 42869630 THEN (m.value_as_number - 2.15) * 10.929 END) AS pre_ifcc
        FROM (SELECT subject_id, idx_dt FROM %s ORDER BY HASH(subject_id) LIMIT 5000) e
        JOIN cdm.main.measurement m ON m.person_id = e.subject_id
         AND m.measurement_concept_id IN (40762352, 42869630)
         AND m.measurement_date BETWEEN e.idx_dt - INTERVAL 90 DAY AND e.idx_dt
         AND m.value_as_number IS NOT NULL
        GROUP BY 1
      )
      SELECT COUNT(*) AS n_with_base,
             ROUND(APPROX_QUANTILE(pre_ifcc, 0.5), 1) AS p50_ifcc,
             ROUND(100.0 * SUM(CASE WHEN pre_ifcc >= 64 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_ge64_at_base
      FROM base_hba1c
    ", elig_tbl))
    out <- list(
      audit_type = "lab_etl_audit",
      metric_summary = sprintf("Pre-metformin HbA1c [-90..0d]: %d/5000 measured, median %.1f mmol/mol, %.1f%% >=64 at index (mitigated via 90d post-start blanking TAR [91..455d] + LOINC 3004410)", r$n_with_base[1], r$p50_ifcc[1], r$pct_ge64_at_base[1]),
      flag = ""
    )
  } else if (task_id %in% c("lab_ckd3_to_ckd_progression_3y", "t2dm_egfr60_to_lab_ckd_5y")) {
    r <- dbGetQuery(con, sprintf("
      SELECT c.concept_name, COUNT(*) AS n_rows,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.05), 1) AS p05,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.50), 1) AS p50,
             ROUND(APPROX_QUANTILE(m.value_as_number, 0.95), 1) AS p95
      FROM (SELECT subject_id, idx_dt FROM %s ORDER BY HASH(subject_id) LIMIT 5000) e
      JOIN cdm.main.measurement m ON m.person_id = e.subject_id
       AND m.measurement_concept_id IN (40764999, 46236952, 40771922, 36660257, 1619025)
       AND m.measurement_date = e.idx_dt
      JOIN cdm.main.concept c ON c.concept_id = m.measurement_concept_id
      GROUP BY 1 ORDER BY 2 DESC
    ", elig_tbl))
    parts <- sprintf("%s (n=%d, p50=%.1f)", substr(r$concept_name, 1, 35), r$n_rows, r$p50)
    out <- list(
      audit_type = "lab_etl_audit",
      metric_summary = paste("Baseline eGFR formula mix:", paste(parts, collapse = "; ")),
      flag = ""
    )
  }
  out
}

# ----------------------------------------------------------------------------
# RUN FULL V3 DIAGNOSTICS ON ALL 25 IPCI PRIMARY TASKS
# ----------------------------------------------------------------------------
# tuple: task_id, t_cid, o_cid, tar_start, tar_end, washout, rm_prior, outcome_kind, t_kw, o_kw
tasks_v3 <- list(
  list("cap_to_mortality_30d", 5025, 25, 1, 30, 365, TRUE, "death", "pneumonia", ""),
  list("adults_to_incident_af_6m", 1071, 405, 1, 180, 365, TRUE, "chronic", "", "atrial fibrillation|atrial flutter"),
  list("af_to_mortality_1y", 405, 25, 1, 365, 365, TRUE, "death", "atrial fibrillation|atrial flutter", ""),
  list("hf_to_mortality_1y", 5005, 25, 1, 365, 365, TRUE, "death", "heart failure", ""),
  list("adults_to_t2dm_1y", 5001, 5010, 1, 365, 365, TRUE, "chronic", "", "type 2 diabetes"),
  list("dementia_to_mortality_1y", 864, 25, 1, 365, 365, TRUE, "death", "dementia|alzheimer", ""),
  list("copd_to_mortality_1y", 5003, 25, 1, 365, 365, TRUE, "death", "chronic obstructive|emphysema", ""),
  list("incident_htn_to_hf_3y", 5021, 5022, 1, 1095, 365, TRUE, "chronic", "hypertension", "heart failure"),
  list("incident_t2dm_to_mi_3y", 5008, 5009, 1, 1095, 365, TRUE, "acute", "type 2 diabetes", "myocardial infarction"),
  list("adults_to_copd_3y", 5001, 5004, 1, 1095, 365, TRUE, "chronic", "", "chronic obstructive|emphysema"),
  list("incident_t2dm_to_hf_5y", 5023, 5022, 1, 1825, 365, TRUE, "chronic", "type 2 diabetes", "heart failure"),
  list("copd_to_acute_exacerbation_180d", 5003, 9006, 14, 193, 365, FALSE, "acute", "chronic obstructive", "(prednisolone|prednisone|dexamethasone).*oral"),
  list("older_adults65_to_mortality_1y", 9001, 25, 1, 365, 365, TRUE, "death", "", ""),
  list("asthma_to_severe_exacerbation_1y", 9134, 9006, 14, 378, 365, FALSE, "acute", "asthma", "(prednisolone|prednisone|dexamethasone).*oral"),
  list("women40_to_breast_cancer_5y", 9002, 991, 1, 1825, 365, TRUE, "chronic", "", "malignant neoplasm of breast|breast cancer"),
  list("men50_to_prostate_cancer_5y", 9003, 1030, 1, 1825, 365, TRUE, "chronic", "", "malignant tumor of prostate|prostate cancer"),
  list("adults40_to_ascvd_mace_5y", 9004, 9005, 1, 1825, 365, TRUE, "acute", "", "myocardial infarction|cerebral infarction|ischemic stroke"),
  list("t2dm_metformin_to_glycemic_failure_1y", 9009, 9010, 91, 455, 365, FALSE, "chronic", "metformin", "hemoglobin a1c"),
  list("lab_ckd3_to_ckd_progression_3y", 9011, 9012, 1, 1095, 365, TRUE, "chronic", "glomerular filtration", "glomerular filtration"),
  list("t2dm_egfr60_to_lab_ckd_5y", 9013, 9014, 1, 1825, 365, TRUE, "chronic", "glomerular filtration", "glomerular filtration"),
  list("women_uti_to_recurrent_uti_180d", 9015, 1301, 29, 180, 365, FALSE, "acute", "urinary tract infection|cystitis", "urinary tract infection|cystitis"),
  list("pad_to_mace_3y", 5037, 9005, 1, 1095, 365, TRUE, "acute", "peripheral vascular|peripheral arterial|claudication", "myocardial infarction|cerebral infarction|ischemic stroke"),
  list("systemic_steroids_to_bone_fracture_3y", 9136, 990, 1, 1095, 365, TRUE, "acute", "(prednisolone|prednisone|dexamethasone).*oral", "fracture of femur|fracture of hip|vertebral fracture"),
  list("t2dm_to_diabetic_retinopathy_5y", 5008, 9019, 1, 1825, 365, TRUE, "chronic", "type 2 diabetes", "diabetic retinopathy|retinopathy"),
  list("depression_antidepressant_to_trd_1y", 1020, 1009, 1, 365, 365, TRUE, "chronic", "depressive disorder", "treatment resistant depression|depressive disorder")
)

all_summary <- list()
all_codes <- list()
all_orphans <- list()
all_temporal <- list()
all_visits <- list()

cat("\n=== RUNNING V3 DIAGNOSTICS (MODULES 1-7) ON 25 IPCI PRIMARY TASKS ===\n")
for (sp in tasks_v3) {
  tid <- sp[[1]]; t_cid <- sp[[2]]; o_cid <- sp[[3]]
  tar_start <- sp[[4]]; tar_end <- sp[[5]]; washout <- sp[[6]]; rm_prior <- sp[[7]]
  okind <- sp[[8]]; t_kw <- sp[[9]]; o_kw <- sp[[10]]
  t0 <- Sys.time()

  prior_clause <- if (rm_prior) {
    sprintf("AND NOT EXISTS (SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = %d AND o.subject_id = t.subject_id AND o.cohort_start_date < t.idx_dt + INTERVAL %d DAY)", o_cid, tar_start)
  } else ""

  dbExecute(con, "DROP TABLE IF EXISTS diag_ev; DROP TABLE IF EXISTS samp_t; DROP TABLE IF EXISTS samp_o;")
  dbExecute(con, sprintf("
    CREATE TEMP TABLE diag_ev AS
    WITH t_first AS (
      SELECT subject_id, MIN(cohort_start_date) AS idx_dt
      FROM work_cohorts WHERE cohort_definition_id = %d GROUP BY subject_id
    ),
    t_elig AS (
      SELECT t.subject_id, t.idx_dt, op.observation_period_start_date AS op_start, op.observation_period_end_date AS op_end,
             p.care_site_id, p.gender_concept_id, (EXTRACT(YEAR FROM t.idx_dt) - p.year_of_birth)::INT AS age_at_idx,
             EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr
      FROM t_first t
      JOIN cdm.main.observation_period op
        ON t.subject_id = op.person_id
       AND t.idx_dt >= op.observation_period_start_date + INTERVAL %d DAY
       AND t.idx_dt <= op.observation_period_end_date
      JOIN cdm.main.person p ON t.subject_id = p.person_id
      WHERE 1=1 %s
    ),
    o_first AS (
      SELECT e.subject_id, MIN(o.cohort_start_date) AS ev_dt
      FROM t_elig e
      JOIN work_cohorts o ON o.cohort_definition_id = %d AND o.subject_id = e.subject_id
       AND o.cohort_start_date >= e.idx_dt + INTERVAL %d DAY
       AND o.cohort_start_date <= e.idx_dt + INTERVAL %d DAY
       AND o.cohort_start_date <= e.op_end
      GROUP BY e.subject_id
    )
    SELECT e.*, o.ev_dt,
           CASE WHEN o.ev_dt IS NOT NULL THEN 1 ELSE 0 END AS has_event,
           CASE WHEN o.ev_dt IS NOT NULL THEN DATE_DIFF('day', e.idx_dt + INTERVAL %d DAY, o.ev_dt) + 1 ELSE NULL END AS tar_day,
           GREATEST(0, DATE_DIFF('day', e.idx_dt + INTERVAL %d DAY, LEAST(e.op_end, e.idx_dt + INTERVAL %d DAY)) + 1) AS tar_follow,
           DATE_DIFF('day', e.idx_dt, e.op_end) AS follow_days,
           CASE WHEN d.death_date IS NOT NULL AND d.death_date >= e.idx_dt + INTERVAL 1 DAY AND d.death_date <= e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS died_in_tar,
           CASE WHEN d.death_date IS NOT NULL AND d.death_date > e.op_end AND d.death_date <= e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS died_post_obs
    FROM t_elig e
    LEFT JOIN o_first o ON e.subject_id = o.subject_id
    LEFT JOIN cdm.main.death d ON e.subject_id = d.person_id
  ", t_cid, washout, prior_clause, o_cid, tar_start, tar_end, tar_start, tar_start, tar_end, tar_end, tar_end))

  # Sample tables for fast Modules 1, 3, 4, 7
  dbExecute(con, "CREATE TEMP TABLE samp_t AS SELECT subject_id, idx_dt AS event_dt FROM diag_ev ORDER BY HASH(subject_id) LIMIT 25000")
  dbExecute(con, "CREATE TEMP TABLE samp_o AS SELECT subject_id, ev_dt AS event_dt, idx_dt FROM diag_ev WHERE has_event = 1 ORDER BY HASH(subject_id) LIMIT 5000")

  # Core summary + Module 6 (3-way censoring + post-obs death) + Timing (early-events relative to tar_start)
  s <- dbGetQuery(con, sprintf("
    SELECT COUNT(*) AS population,
           SUM(has_event) AS events,
           ROUND(MEDIAN(age_at_idx), 1) AS median_age,
           ROUND(100.0 * SUM(CASE WHEN gender_concept_id = 8532 THEN 1 ELSE 0 END) / NULLIF(COUNT(*),0), 1) AS pct_female,
           SUM(CASE WHEN has_event = 1 AND tar_day <= 7 THEN 1 ELSE 0 END) AS events_d1_7,
           SUM(CASE WHEN has_event = 1 AND tar_day <= 30 THEN 1 ELSE 0 END) AS events_d1_30,
           SUM(CASE WHEN has_event = 0 AND follow_days >= %d THEN 1 ELSE 0 END) AS complete_noncases,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 1 THEN 1 ELSE 0 END) AS competing_deaths,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 0 AND follow_days < %d AND op_end >= DATE '%s' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS admin_censored,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 0 AND follow_days < %d AND op_end <  DATE '%s' - INTERVAL 90 DAY THEN 1 ELSE 0 END) AS true_ltfu,
           SUM(died_post_obs) AS post_obs_deaths_in_tar,
           SUM(CAST(CASE WHEN has_event = 1 THEN tar_day ELSE tar_follow END AS BIGINT)) AS person_days
    FROM diag_ev
  ", tar_end, tar_end, DB_LAST_DATE, tar_end, DB_LAST_DATE))

  # Module 5: Site + year aggregate cells & 5-fold CV AUROC
  cells <- dbGetQuery(con, "
    SELECT care_site_id, idx_yr, SUM(has_event)::INT AS pos, (COUNT(*) - SUM(has_event))::INT AS neg
    FROM diag_ev WHERE care_site_id IS NOT NULL GROUP BY 1, 2
  ")
  auroc_sy <- compute_site_year_auroc(cells)
  site_agg <- dbGetQuery(con, "
    SELECT care_site_id, COUNT(*) AS n, SUM(has_event) AS ev, 1.0 * SUM(has_event) / COUNT(*) AS r
    FROM diag_ev GROUP BY 1
  ")
  zero_site_pct <- round(100 * sum(site_agg$n[site_agg$ev == 0]) / max(1, sum(site_agg$n)), 2)

  # Module 4: Visit context on outcome event_dt
  vc <- dbGetQuery(con, "
    WITH v AS (
      SELECT s.subject_id,
             COALESCE(c.concept_name, 'No_Visit_On_Day') AS visit_type,
             MAX(CASE WHEN vo.visit_start_date = s.event_dt THEN 1 ELSE 0 END) AS eq_vstart
      FROM samp_o s
      LEFT JOIN cdm.main.visit_occurrence vo ON vo.person_id = s.subject_id
       AND s.event_dt BETWEEN vo.visit_start_date AND vo.visit_end_date
      LEFT JOIN cdm.main.concept c ON c.concept_id = vo.visit_concept_id
      GROUP BY 1, 2
    )
    SELECT visit_type, COUNT(DISTINCT subject_id) AS n_cases,
           ROUND(100.0 * COUNT(DISTINCT subject_id) / NULLIF((SELECT COUNT(*) FROM samp_o), 0), 1) AS pct_cases,
           ROUND(100.0 * SUM(eq_vstart) / NULLIF(COUNT(*), 0), 1) AS pct_on_vstart
    FROM v GROUP BY 1 ORDER BY n_cases DESC LIMIT 6
  ")
  if (nrow(vc) > 0) {
    vc$n_cases <- suppress_small(vc$n_cases)
    all_visits[[tid]] <- cbind(task_id = tid, vc, stringsAsFactors = FALSE)
  }

  # Module 1: Target & Outcome Index Codes
  c_t <- compute_index_codes(tid, "target", t_cid, "samp_t")
  c_o <- compute_index_codes(tid, "outcome", o_cid, "samp_o")
  if (!is.null(c_t)) all_codes[[paste0(tid, "_t")]] <- c_t
  if (!is.null(c_o)) all_codes[[paste0(tid, "_o")]] <- c_o

  # Module 2: Orphan concepts
  o_t <- compute_orphans(tid, "target", t_cid, t_kw)
  o_o <- compute_orphans(tid, "outcome", o_cid, o_kw)
  if (!is.null(o_t)) all_orphans[[paste0(tid, "_t")]] <- o_t
  if (!is.null(o_o)) all_orphans[[paste0(tid, "_o")]] <- o_o
  n_orph <- (if (!is.null(o_t)) nrow(o_t) else 0L) + (if (!is.null(o_o)) nrow(o_o) else 0L)

  # Module 3: Temporal Characterization around Outcome
  tp <- compute_temporal_profile(tid, "samp_o")
  if (!is.null(tp)) all_temporal[[tid]] <- tp

  # Module 7: Proxy corroboration / Lab ETL audit
  m7 <- compute_corroboration_or_lab(tid, "samp_o", "diag_ev")

  # Compute early-event ratio (against constant hazard) & V3 flags
  pop <- as.numeric(s$population[1]); ev <- as.numeric(s$events[1])
  early_share <- if (ev > 0) as.numeric(s$events_d1_7[1]) / ev else 0
  const_share <- min(1, 7 * pop / max(1, as.numeric(s$person_days[1])))
  early_ratio <- if (tar_end >= 31 && const_share > 0) round(early_share / const_share, 2) else NA_real_

  flags <- c()
  if (!is.na(auroc_sy) && auroc_sy >= 0.70) flags <- c(flags, "site-year-auroc>=0.70")
  if (zero_site_pct > 25) flags <- c(flags, "zero-sites>25%")
  if (!is.na(early_ratio) && early_ratio > 5) flags <- c(flags, "early-events-spike")
  if (nzchar(m7$flag)) flags <- c(flags, m7$flag)
  if (n_orph > 0) flags <- c(flags, sprintf("orphans(%d)", n_orph))
  v3_status <- if (any(grepl("site-year-auroc|zero-sites", flags))) "CONFOUNDING_FLAG"
               else if (any(grepl("early-events|proxy-corroboration|specificity|baseline-above", flags))) "REVIEW_FLAG"
               else "PASS_V3"

  top_o_code <- if (!is.null(c_o) && nrow(c_o) > 0) sprintf("%s (%.0f%%)", substr(c_o$concept_name[1], 1, 35), c_o$pct_of_sample[1]) else "(death/visit/lab)"
  dt <- round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 1)
  cat(sprintf("  %-38s | %-12s | syAUC=%.3f 0site=%4.1f%% | d1-7=%4.1f%% (x%.1f) | comp=%.1f%% adm=%.1f%% ltfu=%.1f%% dth=%.1f%% | %s (%.1fs)\n",
              substr(tid, 1, 38), v3_status, ifelse(is.na(auroc_sy), -1, auroc_sy), zero_site_pct,
              100 * early_share, ifelse(is.na(early_ratio), 0, early_ratio),
              100 * s$complete_noncases[1] / max(1, pop), 100 * s$admin_censored[1] / max(1, pop),
              100 * s$true_ltfu[1] / max(1, pop), 100 * s$competing_deaths[1] / max(1, pop),
              paste(flags, collapse = ","), dt))

  all_summary[[tid]] <- data.frame(
    task_id = tid, database = "ipci", outcome_kind = okind,
    tar_start = tar_start, tar_end = tar_end, horizon_days = tar_end - tar_start + 1L,
    population = suppress_small(pop), events = suppress_small(ev),
    event_rate_pct = round(100 * ev / max(1, pop), 3),
    median_age = s$median_age[1], pct_female = s$pct_female[1],
    early_d1_7_pct = round(100 * early_share, 1), early_ratio = early_ratio,
    pct_complete_noncase = round(100 * s$complete_noncases[1] / max(1, pop), 1),
    pct_admin_censored = round(100 * s$admin_censored[1] / max(1, pop), 1),
    pct_true_ltfu = round(100 * s$true_ltfu[1] / max(1, pop), 1),
    pct_competing_death = round(100 * s$competing_deaths[1] / max(1, pop), 1),
    post_obs_deaths_in_tar = suppress_small(s$post_obs_deaths_in_tar[1]),
    auroc_site_plus_year = auroc_sy,
    pct_zero_event_sites = zero_site_pct,
    top_outcome_code = top_o_code,
    n_orphan_candidates = n_orph,
    m7_audit_type = m7$audit_type,
    m7_summary = m7$metric_summary,
    v3_flags = paste(flags, collapse = "; "),
    v3_verdict = v3_status,
    stringsAsFactors = FALSE
  )
}

write.csv(do.call(rbind, all_summary), file.path(OUT_DIR, "summary_v3.csv"), row.names = FALSE)
if (length(all_codes))    write.csv(do.call(rbind, all_codes), file.path(OUT_DIR, "index_codes.csv"), row.names = FALSE)
if (length(all_orphans))  write.csv(do.call(rbind, all_orphans), file.path(OUT_DIR, "orphan_concepts.csv"), row.names = FALSE)
if (length(all_temporal)) write.csv(do.call(rbind, all_temporal), file.path(OUT_DIR, "temporal_profile.csv"), row.names = FALSE)
if (length(all_visits))   write.csv(do.call(rbind, all_visits), file.path(OUT_DIR, "visit_context.csv"), row.names = FALSE)

cat("\n=== IPCI V3 DIAGNOSTICS COMPLETE ===\n")
print(table(do.call(rbind, all_summary)$v3_verdict))
