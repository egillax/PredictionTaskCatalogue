#!/usr/bin/env Rscript
# Read-only, memory-capped IPCI feasibility & phenotype audit on IPCI version S (set IPCI_DUCKDB env var).
# Runs real OHDSI CirceR + SqlRender (duckdb dialect) for all available PhenotypeLibrary & local
# cohort JSONs plus exact IPCI lab/GP definitions for custom tasks across all 25 primary IPCI
# tasks + 11 top backups. Outputs AGGREGATE statistics only (zero patient-level data).
#
# Run with strict cgroup memory cap:
#   systemd-run --user --scope -p MemoryMax=3500M -p MemorySwapMax=0 Rscript --vanilla src/confirmatory/check_ipci_feasibility.R

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(PhenotypeLibrary)
  library(CirceR)
  library(SqlRender)
})

out_dir <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection")
scratch_db <- "/tmp/ptc_ipci_feas_scratch.duckdb"
spill_dir <- "/tmp/duckdb_ptc_spill"
dir.create(spill_dir, recursive = TRUE, showWarnings = FALSE)
unlink(scratch_db)

con <- dbConnect(
  duckdb(),
  dbdir = scratch_db,
  config = list(
    memory_limit = "2200MB",
    threads = "2",
    preserve_insertion_order = "false",
    temp_directory = spill_dir
  )
)
on.exit({
  try(dbDisconnect(con, shutdown = TRUE), silent = TRUE)
  unlink(scratch_db)
}, add = TRUE)

dbExecute(con, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))
dbExecute(con, "CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

# Track generated cohort IDs and statuses
cohort_status <- list()

run_circe_json <- function(cid, json_str, label) {
  t0 <- Sys.time()
  status <- "OK"
  err_msg <- ""
  tryCatch({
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
  }, error = function(e) {
    status <<- "FAIL"
    err_msg <<- substr(gsub("[\r\n]+", " ", conditionMessage(e)), 1, 200)
  })
  cnt <- dbGetQuery(con, sprintf("SELECT COUNT(*) AS n_rows, COUNT(DISTINCT subject_id) AS n_persons FROM work_cohorts WHERE cohort_definition_id = %d", cid))
  dt <- round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 1)
  cat(sprintf("  [CID %6d] %-44s | %s | rows=%8d persons=%8d (%.1fs) %s\n",
              cid, substr(label, 1, 44), status, cnt$n_rows[1], cnt$n_persons[1], dt, err_msg))
  cohort_status[[as.character(cid)]] <<- list(
    cid = cid, label = label, status = status, err = err_msg,
    n_rows = cnt$n_rows[1], n_persons = cnt$n_persons[1]
  )
}

run_pl <- function(pl_id) {
  cd <- PhenotypeLibrary::getPlCohortDefinitionSet(pl_id)
  run_circe_json(pl_id, cd$json[1], sprintf("PL#%d %s", pl_id, cd$cohortName[1]))
}

run_file <- function(cid, path, label) {
  if (!file.exists(path)) {
    cat(sprintf("  [CID %6d] MISSING FILE: %s\n", cid, path))
    cohort_status[[as.character(cid)]] <<- list(cid = cid, label = label, status = "MISSING", err = path, n_rows = 0, n_persons = 0)
    return()
  }
  txt <- paste(readLines(path, warn = FALSE), collapse = "\n")
  run_circe_json(cid, txt, label)
}

run_custom_sql <- function(cid, label, insert_sql) {
  t0 <- Sys.time()
  status <- "OK_SQL"
  err_msg <- ""
  tryCatch({
    dbExecute(con, sprintf("DELETE FROM work_cohorts WHERE cohort_definition_id = %d", cid))
    dbExecute(con, insert_sql)
  }, error = function(e) {
    status <<- "FAIL"
    err_msg <<- substr(gsub("[\r\n]+", " ", conditionMessage(e)), 1, 200)
  })
  cnt <- dbGetQuery(con, sprintf("SELECT COUNT(*) AS n_rows, COUNT(DISTINCT subject_id) AS n_persons FROM work_cohorts WHERE cohort_definition_id = %d", cid))
  dt <- round(as.numeric(difftime(Sys.time(), t0, units = "secs")), 1)
  cat(sprintf("  [CID %6d] %-44s | %s | rows=%8d persons=%8d (%.1fs) %s\n",
              cid, substr(label, 1, 44), status, cnt$n_rows[1], cnt$n_persons[1], dt, err_msg))
  cohort_status[[as.character(cid)]] <<- list(
    cid = cid, label = label, status = status, err = err_msg,
    n_rows = cnt$n_rows[1], n_persons = cnt$n_persons[1]
  )
}

cat("=== PHASE 1: MATERIALIZING PHENOTYPELIBRARY COHORTS (CirceR) ===\n")
pl_ids <- c(
  25,    # All cause mortality
  199,   # Major Depressive Disorder
  334,   # Asthma
  405,   # Atrial Fibrillation or Flutter
  417,   # Acute gastrointestinal bleeding events (v=0)
  710,   # Cirrhosis of liver or its sequela
  864,   # Earliest event of Dementia
  923,   # Persons with chronic kidney disease
  930,   # Persons with end stage renal disease
  940,   # Hyperkalemia events
  989,   # Bladder cancer
  990,   # Bone Fracture
  991,   # Breast cancer
  1003,  # Kidney cancer
  1005,  # Venous thromboembolism
  1009,  # Earliest event of Treatment resistant depression
  1020,  # Earliest event of Major depressive disorder
  1030,  # Earliest event of Prostate cancer
  1071,  # Persons at risk at start of year / GP visit
  1221,  # Osteoporosis
  1261,  # Acute Typical Pneumonia (diagnostic check — known 0!)
  1301,  # Acute Urinary tract infections UTI
  1422   # [P] Stroke events (v=0)
)
for (pid in pl_ids) run_pl(pid)

cat("\n=== PHASE 2: MATERIALIZING LOCAL COHORT JSONS (IpciBenchmark & SignalAdaptiveStudy) ===\n")
SAS <- file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts")
SASS <- file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/settings/taskScreening/cohorts")
IPB <- file.path(Sys.getenv("IPB_DIR", "IpciBenchmark"), "cohorts")

local_specs <- list(
  list(5001, file.path(SAS, "1001.json"), "SAS 1001 Adults general"),
  list(5003, file.path(SAS, "1003.json"), "SAS 1003 COPD"),
  list(5004, file.path(SAS, "2004.json"), "SAS 2004 COPD outcome"),
  list(5005, file.path(SAS, "1005.json"), "SAS 1005 Heart Failure"),
  list(5007, file.path(SAS, "2007.json"), "SAS 2007 Hip fracture"),
  list(5008, file.path(SAS, "1008.json"), "SAS 1008 T2DM"),
  list(5009, file.path(SAS, "2009.json"), "SAS 2009 MI (GP-compatible)"),
  list(5010, file.path(SAS, "2010.json"), "SAS 2010 T2DM outcome"),
  list(5011, file.path(SAS, "2005.json"), "SAS 2005 Diabetic retinopathy"),
  list(5012, file.path(SAS, "3002.json"), "SAS 3002 T2DM 2nd-line/insulin"),
  list(5013, file.path(SAS, "3003.json"), "SAS 3003 Anemia (PlpBench)"),
  list(5014, file.path(SAS, "3004.json"), "SAS 3004 Colorectal cancer (PlpBench)"),
  list(5021, file.path(IPB, "target/Incident_HTN_to_HF_3y_target.json"), "IpciBench Incident HTN target"),
  list(5022, file.path(IPB, "outcome/Incident_HTN_to_HF_3y_outcome.json"), "IpciBench HF outcome"),
  list(5023, file.path(IPB, "target/Incident_T2DM_to_HF_5y_target.json"), "IpciBench Incident T2DM target"),
  list(5024, file.path(IPB, "outcome/Incident_T2DM_to_AF_5y_outcome.json"), "IpciBench AF outcome"),
  list(5025, file.path(IPB, "outcome/Incident_COPD_to_Pneumonia_3y_outcome.json"), "IpciBench Pneumonia (GP)"),
  list(5031, file.path(SASS, "200004.json"), "SAS_scr 200004 CVD+beta-blocker"),
  list(5032, file.path(SASS, "200042.json"), "SAS_scr 200042 AF+OAC starter"),
  list(5033, file.path(SASS, "200012.json"), "SAS_scr 200012 Haematuria"),
  list(5034, file.path(SAS, "200035.json"), "SAS_scr 200035 Non-psychotic MH"),
  list(5035, file.path(SASS, "200077.json"), "SAS_scr 200077 Psychotic disorder"),
  list(5036, file.path(SAS, "101181.json"), "SAS 101181 Systemic steroids"),
  list(5037, file.path(SAS, "101157.json"), "SAS 101157 PAD/PVD")
)
for (sp in local_specs) run_file(sp[[1]], sp[[2]], sp[[3]])

cat("\n=== PHASE 3: MATERIALIZING CUSTOM GP & LAB-THRESHOLD COHORTS ===\n")

# 9001: Older adults >=65 from SAS 1001
run_custom_sql(9001, "Adults >=65 (from SAS 1001)", "
INSERT INTO work_cohorts
SELECT 9001, c.subject_id, c.cohort_start_date, c.cohort_end_date
FROM work_cohorts c
JOIN cdm.main.person p ON c.subject_id = p.person_id
WHERE c.cohort_definition_id = 5001
  AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 65
")

# 9002: Women >=40 from SAS 1001
run_custom_sql(9002, "Women >=40 (from SAS 1001)", "
INSERT INTO work_cohorts
SELECT 9002, c.subject_id, c.cohort_start_date, c.cohort_end_date
FROM work_cohorts c
JOIN cdm.main.person p ON c.subject_id = p.person_id
WHERE c.cohort_definition_id = 5001
  AND p.gender_concept_id = 8532
  AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 40
")

# 9003: Men >=50 from SAS 1001
run_custom_sql(9003, "Men >=50 (from SAS 1001)", "
INSERT INTO work_cohorts
SELECT 9003, c.subject_id, c.cohort_start_date, c.cohort_end_date
FROM work_cohorts c
JOIN cdm.main.person p ON c.subject_id = p.person_id
WHERE c.cohort_definition_id = 5001
  AND p.gender_concept_id = 8507
  AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 50
")

# 9004: Adults >=40 from SAS 1001 (for SCORE2 ASCVD)
run_custom_sql(9004, "Adults >=40 (from SAS 1001)", "
INSERT INTO work_cohorts
SELECT 9004, c.subject_id, c.cohort_start_date, c.cohort_end_date
FROM work_cohorts c
JOIN cdm.main.person p ON c.subject_id = p.person_id
WHERE c.cohort_definition_id = 5001
  AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 40
")

# 9005: GP MACE composite = MI (5009) U Stroke (#1422) U Death (#25)
run_custom_sql(9005, "GP MACE (MI 2009 + Stroke #1422 + Death #25)", "
INSERT INTO work_cohorts
SELECT 9005, subject_id, cohort_start_date, cohort_end_date
FROM work_cohorts
WHERE cohort_definition_id IN (5009, 1422, 25)
")

# 9006: Systemic corticosteroid burst (ATC H02AB 21602723 descendants) for GP Asthma/COPD exacerbation
run_custom_sql(9006, "GP Systemic Corticosteroid Rx (ATC H02AB)", "
INSERT INTO work_cohorts
SELECT 9006, d.person_id, d.drug_exposure_start_date, d.drug_exposure_start_date
FROM cdm.main.drug_exposure d
JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id = 21602723
")

# 9007: RAASi initiators (ACEi 21601783 or ARB 21601782) OR CKD (#923) for hyperkalemia
run_custom_sql(9007, "RAASi new users (ACEi/ARB) or CKD #923", "
INSERT INTO work_cohorts
SELECT 9007, person_id, MIN(dt), MIN(dt) FROM (
  SELECT d.person_id, d.drug_exposure_start_date AS dt
  FROM cdm.main.drug_exposure d
  JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (21601783, 21601782)
  UNION ALL
  SELECT subject_id AS person_id, cohort_start_date AS dt
  FROM work_cohorts WHERE cohort_definition_id = 923
) t GROUP BY person_id
")

# 9008: Lab-defined Hyperkalemia (Potassium 3005456 >= 5.5 mmol/L)
run_custom_sql(9008, "Lab Hyperkalemia (K+ 3005456 >= 5.5 mmol/L)", "
INSERT INTO work_cohorts
SELECT 9008, m.person_id, m.measurement_date, m.measurement_date
FROM cdm.main.measurement m
WHERE m.measurement_concept_id = 3005456
  AND m.value_as_number >= 5.5 AND m.value_as_number <= 12.0
")

# 9009: T2DM + first Metformin initiator (1503297 descendants)
run_custom_sql(9009, "T2DM first Metformin initiator", "
INSERT INTO work_cohorts
SELECT 9009, d.person_id, MIN(d.drug_exposure_start_date), MIN(d.drug_exposure_start_date)
FROM cdm.main.drug_exposure d
JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id = 1503297
  AND d.person_id IN (SELECT DISTINCT subject_id FROM work_cohorts WHERE cohort_definition_id = 5008)
GROUP BY d.person_id
")

# 9010: Glycemic failure = HbA1c >= 64 mmol/mol (40762352) OR >= 8.0% (42869630) OR 2nd-line/insulin (5012)
run_custom_sql(9010, "Glycemic failure (HbA1c>=64/8% or 2nd-line)", "
INSERT INTO work_cohorts
SELECT 9010, m.person_id, m.measurement_date, m.measurement_date
FROM cdm.main.measurement m
WHERE (m.measurement_concept_id = 40762352 AND m.value_as_number >= 64 AND m.value_as_number <= 200)
   OR (m.measurement_concept_id = 42869630 AND m.value_as_number >= 8.0 AND m.value_as_number <= 25.0)
UNION ALL
SELECT 9010, subject_id, cohort_start_date, cohort_end_date
FROM work_cohorts WHERE cohort_definition_id = 5012
")

# Build temporary slim eGFR table (only 3 concept IDs -> super fast & small!)
dbExecute(con, "
CREATE TEMP TABLE egfr_vals AS
SELECT person_id, measurement_date AS dt,
       MEDIAN(value_as_number) AS egfr
FROM cdm.main.measurement
WHERE measurement_concept_id IN (40764999, 46236952, 40771922)
  AND value_as_number > 1 AND value_as_number <= 200
GROUP BY person_id, measurement_date
")

# 9011: Lab CKD Stage 3 target (first eGFR in [30, 59.9])
run_custom_sql(9011, "Lab CKD Stage 3 (first eGFR 30-59.9)", "
INSERT INTO work_cohorts
SELECT 9011, person_id, MIN(dt), MIN(dt)
FROM egfr_vals
WHERE egfr >= 30 AND egfr < 60
GROUP BY person_id
")

# 9012: CKD progression outcome (>=40% decline from baseline eGFR30-59.9 OR eGFR <15 OR ESRD #930)
run_custom_sql(9012, "Lab CKD progression (>=40% eGFR drop / <15)", "
INSERT INTO work_cohorts
WITH base AS (
  SELECT t.subject_id AS person_id, t.cohort_start_date AS idx_dt, e.egfr AS base_egfr
  FROM work_cohorts t
  JOIN egfr_vals e ON t.subject_id = e.person_id AND t.cohort_start_date = e.dt
  WHERE t.cohort_definition_id = 9011
)
SELECT 9012, e.person_id, e.dt, e.dt
FROM egfr_vals e
JOIN base b ON e.person_id = b.person_id
WHERE e.dt > b.idx_dt
  AND (e.egfr <= 0.60 * b.base_egfr OR e.egfr < 15)
UNION ALL
SELECT 9012, subject_id, cohort_start_date, cohort_end_date
FROM work_cohorts WHERE cohort_definition_id = 930
")

# 9013: T2DM with baseline eGFR >= 60 (first eGFR >=60 on/after T2DM diagnosis, no prior <60)
run_custom_sql(9013, "T2DM with baseline eGFR >= 60", "
INSERT INTO work_cohorts
WITH t2 AS (
  SELECT subject_id AS person_id, MIN(cohort_start_date) AS t2_dt
  FROM work_cohorts WHERE cohort_definition_id = 5008 GROUP BY subject_id
),
low_first AS (
  SELECT person_id, MIN(dt) AS first_low_dt FROM egfr_vals WHERE egfr < 60 GROUP BY person_id
),
qual AS (
  SELECT e.person_id, MIN(e.dt) AS idx_dt
  FROM egfr_vals e
  JOIN t2 ON e.person_id = t2.person_id
  LEFT JOIN low_first lf ON e.person_id = lf.person_id
  WHERE e.egfr >= 60 AND e.dt >= t2.t2_dt
    AND (lf.first_low_dt IS NULL OR lf.first_low_dt > e.dt)
  GROUP BY e.person_id
)
SELECT 9013, person_id, idx_dt, idx_dt FROM qual
")

# 9014: Sustained lab CKD onset (2nd eGFR < 60 at least 90 days after first eGFR < 60)
run_custom_sql(9014, "Sustained Lab eGFR < 60 (2 vals >=90d apart)", "
INSERT INTO work_cohorts
WITH low AS (SELECT person_id, dt FROM egfr_vals WHERE egfr < 60),
first_low AS (SELECT person_id, MIN(dt) AS d1 FROM low GROUP BY person_id),
second_low AS (
  SELECT l.person_id, MIN(l.dt) AS d2
  FROM low l JOIN first_low f ON l.person_id = f.person_id
  WHERE l.dt >= f.d1 + INTERVAL 90 DAY
  GROUP BY l.person_id
)
SELECT 9014, person_id, d2, d2 FROM second_low
")
dbExecute(con, "DROP TABLE egfr_vals")

# 9015: Women UTI target (PL #1301 filtered to female)
run_custom_sql(9015, "Women Acute UTI (PL #1301 female)", "
INSERT INTO work_cohorts
SELECT 9015, c.subject_id, MIN(c.cohort_start_date), MIN(c.cohort_start_date)
FROM work_cohorts c
JOIN cdm.main.person p ON c.subject_id = p.person_id
WHERE c.cohort_definition_id = 1301 AND p.gender_concept_id = 8532
GROUP BY c.subject_id
")

# 9016: Herpes zoster target (SNOMED 443943 descendants)
run_custom_sql(9016, "Herpes zoster (SNOMED 443943 desc)", "
INSERT INTO work_cohorts
SELECT 9016, co.person_id, MIN(co.condition_start_date), MIN(co.condition_start_date)
FROM cdm.main.condition_occurrence co
JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id = 443943
GROUP BY co.person_id
")

# 9017: Postherpetic neuralgia outcome (SNOMED 4071164 descendants)
run_custom_sql(9017, "Postherpetic neuralgia (SNOMED 4071164 desc)", "
INSERT INTO work_cohorts
SELECT 9017, co.person_id, co.condition_start_date, co.condition_start_date
FROM cdm.main.condition_occurrence co
JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id = 4071164
")

# 9018: Urinary tract cancer composite (Bladder #989 U Kidney #1003)
run_custom_sql(9018, "Urinary tract cancer (PL #989 + #1003)", "
INSERT INTO work_cohorts
SELECT 9018, subject_id, cohort_start_date, cohort_end_date
FROM work_cohorts WHERE cohort_definition_id IN (989, 1003)
")

# 9019: Diabetic eye disorder (SNOMED 443767 descendants — diagnostic vs SAS 2005)
run_custom_sql(9019, "Diabetic eye disorder (SNOMED 443767 desc)", "
INSERT INTO work_cohorts
SELECT 9019, co.person_id, co.condition_start_date, co.condition_start_date
FROM cdm.main.condition_occurrence co
JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE ca.ancestor_concept_id = 443767
")

# 9020: First VTE 90-day landmark (PL #1005 + 90d)
run_custom_sql(9020, "First VTE + 90d landmark (PL #1005)", "
INSERT INTO work_cohorts
SELECT 9020, subject_id, MIN(cohort_start_date) + INTERVAL 90 DAY, MIN(cohort_start_date) + INTERVAL 90 DAY
FROM work_cohorts WHERE cohort_definition_id = 1005
GROUP BY subject_id
")

# 9021: Adults with routine blood test (SAS 1001 + creatinine 40762887) for Fibro-Predict
run_custom_sql(9021, "Adults w/ routine lab (SAS 1001 + Cr)", "
INSERT INTO work_cohorts
WITH cr AS (
  SELECT person_id, MIN(measurement_date) AS first_cr
  FROM cdm.main.measurement WHERE measurement_concept_id = 40762887 GROUP BY person_id
)
SELECT 9021, c.subject_id, GREATEST(c.cohort_start_date, cr.first_cr), GREATEST(c.cohort_start_date, cr.first_cr)
FROM work_cohorts c JOIN cr ON c.subject_id = cr.person_id
WHERE c.cohort_definition_id = 5001
")

cat("\n=== PHASE 4: EVALUATING TASK FEASIBILITY (POWER, CENSORING, COMPETING DEATH, SITE/YEAR CONFOUNDING) ===\n")

eval_task <- function(task_id, group_lbl, t_cid, o_cid, tar_start, tar_end, washout, rm_prior, sample_cap, note_src) {
  # Build clean per-person index population (first exposure, in observation period, washout, optional prior-outcome removal)
  prior_clause <- if (rm_prior) {
    sprintf("AND NOT EXISTS (SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = %d AND o.subject_id = t.subject_id AND o.cohort_start_date <= t.idx_dt)", o_cid)
  } else {
    ""
  }
  sql <- sprintf("
    WITH t_first AS (
      SELECT subject_id, MIN(cohort_start_date) AS idx_dt
      FROM work_cohorts
      WHERE cohort_definition_id = %d
      GROUP BY subject_id
    ),
    t_elig AS (
      SELECT t.subject_id, t.idx_dt, op.observation_period_end_date AS op_end,
             p.care_site_id, EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr
      FROM t_first t
      JOIN cdm.main.observation_period op
        ON t.subject_id = op.person_id
       AND t.idx_dt >= op.observation_period_start_date + INTERVAL %d DAY
       AND t.idx_dt <= op.observation_period_end_date
      JOIN cdm.main.person p ON t.subject_id = p.person_id
      WHERE 1=1 %s
    ),
    ev AS (
      SELECT e.subject_id, e.idx_dt, e.op_end, e.care_site_id, e.idx_yr,
             CASE WHEN EXISTS (
               SELECT 1 FROM work_cohorts o
               WHERE o.cohort_definition_id = %d
                 AND o.subject_id = e.subject_id
                 AND o.cohort_start_date >= e.idx_dt + INTERVAL %d DAY
                 AND o.cohort_start_date <= e.idx_dt + INTERVAL %d DAY
             ) THEN 1 ELSE 0 END AS has_event,
             CASE WHEN EXISTS (
               SELECT 1 FROM cdm.main.death d
               WHERE d.person_id = e.subject_id
                 AND d.death_date >= e.idx_dt + INTERVAL 1 DAY
                 AND d.death_date <= e.idx_dt + INTERVAL %d DAY
             ) THEN 1 ELSE 0 END AS died_in_tar,
             CASE WHEN e.op_end < e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS censored_before_tar
      FROM t_elig e
    ),
    site_agg AS (
      SELECT care_site_id, COUNT(*) AS n_site, SUM(has_event) AS ev_site
      FROM ev GROUP BY care_site_id
    ),
    yr_agg AS (
      SELECT idx_yr, COUNT(*) AS n_yr, SUM(has_event) AS ev_yr,
             1.0 * SUM(has_event) / NULLIF(COUNT(*), 0) AS rate_yr
      FROM ev GROUP BY idx_yr HAVING COUNT(*) >= 500
    )
    SELECT
      (SELECT COUNT(*) FROM t_first) AS raw_target_persons,
      COUNT(*) AS eligible_pop,
      COALESCE(SUM(has_event), 0) AS events_in_tar,
      COALESCE(SUM(CASE WHEN has_event = 0 AND died_in_tar = 1 THEN 1 ELSE 0 END), 0) AS competing_deaths,
      COALESCE(SUM(CASE WHEN has_event = 0 AND censored_before_tar = 1 THEN 1 ELSE 0 END), 0) AS censored_noncases,
      (SELECT COALESCE(SUM(CASE WHEN ev_site = 0 THEN n_site ELSE 0 END), 0) FROM site_agg) AS rows_in_zero_ev_sites,
      (SELECT COUNT(*) FROM site_agg) AS n_sites,
      (SELECT COUNT(*) FROM site_agg WHERE ev_site > 0) AS n_sites_with_ev,
      (SELECT MEDIAN(rate_yr) FROM yr_agg WHERE rate_yr > 0) AS med_yr_rate,
      (SELECT MAX(rate_yr) FROM yr_agg) AS max_yr_rate,
      (SELECT MIN(idx_yr) FROM yr_agg) AS min_yr,
      (SELECT MAX(idx_yr) FROM yr_agg) AS max_yr
    FROM ev
  ", t_cid, washout, prior_clause, o_cid, tar_start, tar_end, tar_end, tar_end)

  r <- dbGetQuery(con, sql)
  elig <- as.numeric(r$eligible_pop[1])
  ev <- as.numeric(r$events_in_tar[1])
  rate <- if (elig > 0) 100 * ev / elig else 0
  comp_d <- if (elig > 0) 100 * as.numeric(r$competing_deaths[1]) / elig else 0
  cens <- if ((elig - ev) > 0) 100 * as.numeric(r$censored_noncases[1]) / (elig - ev) else 0
  zero_site_pct <- if (elig > 0) 100 * as.numeric(r$rows_in_zero_ev_sites[1]) / elig else 100
  yr_ratio <- if (!is.na(r$med_yr_rate[1]) && r$med_yr_rate[1] > 0) as.numeric(r$max_yr_rate[1]) / as.numeric(r$med_yr_rate[1]) else NA_real_

  # Apply sample_cap scaling if cap > 0 and elig > cap
  eff_pop <- if (sample_cap > 0 && elig > sample_cap) sample_cap else elig
  eff_ev <- if (sample_cap > 0 && elig > sample_cap) round(ev * (sample_cap / elig)) else ev
  heldout_est <- round(eff_ev * 0.10)

  verdict <- if (elig == 0 || ev == 0) {
    "PHENOTYPE_EMPTY"
  } else if (zero_site_pct > 25 || (!is.na(yr_ratio) && yr_ratio > 3.5)) {
    "CONFOUNDING_FLAG"
  } else if (heldout_est >= 200) {
    "PASS_PRIMARY"
  } else if (heldout_est >= 100) {
    "PASS_SECONDARY"
  } else {
    "UNDERPOWERED"
  }

  t_st <- cohort_status[[as.character(t_cid)]]$status
  o_st <- cohort_status[[as.character(o_cid)]]$status

  cat(sprintf("  %-40s | %-15s | elig=%7d ev=%6d (cap_ho=%4d) | rate=%5.2f%% death=%4.1f%% cens=%4.1f%% | 0site=%4.1f%% yrR=%.2f\n",
              substr(task_id, 1, 40), verdict, as.integer(elig), as.integer(ev), as.integer(heldout_est),
              rate, comp_d, cens, zero_site_pct, ifelse(is.na(yr_ratio), -1, yr_ratio)))

  data.frame(
    task_id = task_id,
    slate_group = group_lbl,
    target_cid = t_cid,
    outcome_cid = o_cid,
    target_status = t_st,
    outcome_status = o_st,
    phenotype_tested = note_src,
    tar_start = tar_start,
    tar_end = tar_end,
    sample_cap = sample_cap,
    raw_target_persons = as.integer(r$raw_target_persons[1]),
    eligible_pop = as.integer(elig),
    events_in_tar = as.integer(ev),
    events_after_cap = as.integer(eff_ev),
    est_heldout_pos = as.integer(heldout_est),
    event_rate_pct = round(rate, 3),
    competing_death_pct = round(comp_d, 2),
    censored_noncase_pct = round(cens, 2),
    pct_zero_event_sites = round(zero_site_pct, 2),
    n_sites_with_ev = as.integer(r$n_sites_with_ev[1]),
    n_sites_total = as.integer(r$n_sites[1]),
    year_rate_ratio = ifelse(is.na(yr_ratio), NA_real_, round(yr_ratio, 2)),
    active_years = ifelse(is.na(r$min_yr[1]), "", sprintf("%d-%d", as.integer(r$min_yr[1]), as.integer(r$max_yr[1]))),
    ipci_verdict = verdict,
    stringsAsFactors = FALSE
  )
}

# List of all 25 primary IPCI tasks + 11 top backups (36 total)
# tuple: task_id, group, t_cid, o_cid, tar_start, tar_end, washout, rm_prior, sample_cap, note
task_specs <- list(
  # --- 25 PRIMARY IPCI TASKS ---
  list("cap_to_mortality_30d", "primary", 5025, 25, 1, 30, 365, TRUE, 0, "IpciBench Pneumonia JSON -> PL#25 Death (note PL#1261=0 in IPCI)"),
  list("adults_to_incident_af_6m", "primary", 1071, 405, 1, 180, 365, TRUE, 0, "PL#1071 GP-visit -> PL#405 AF"),
  list("af_to_mortality_1y", "primary", 405, 25, 1, 365, 365, TRUE, 0, "PL#405 AF -> PL#25 Death"),
  list("hf_to_mortality_1y", "primary", 5005, 25, 1, 365, 365, TRUE, 0, "SAS 1005 HF -> PL#25 Death"),
  list("adults_to_t2dm_1y", "primary", 5001, 5010, 1, 365, 365, TRUE, 400000, "SAS 1001 Adults (400k cap) -> SAS 2010 T2DM"),
  list("dementia_to_mortality_1y", "primary", 864, 25, 1, 365, 365, TRUE, 0, "PL#864 Dementia -> PL#25 Death"),
  list("cvd_betablocker_to_mdd_1y", "primary", 5031, 199, 1, 365, 365, TRUE, 0, "SAS_scr 200004 CVD+BB -> PL#199 MDD"),
  list("copd_to_mortality_1y", "primary", 5003, 25, 1, 365, 365, TRUE, 0, "SAS 1003 COPD -> PL#25 Death"),
  list("af_oac_to_gi_bleed_3y", "primary", 5032, 417, 1, 1095, 365, TRUE, 0, "SAS_scr 200042 AF+OAC -> PL#417 Acute GI bleed (v=0)"),
  list("incident_htn_to_hf_3y", "primary", 5021, 5022, 1, 1095, 365, TRUE, 0, "IpciBench Incident HTN -> HF"),
  list("incident_t2dm_to_mi_3y", "primary", 5008, 5009, 1, 1095, 365, TRUE, 0, "SAS 1008 T2DM -> SAS 2009 MI"),
  list("osteoporosis_to_hip_fracture_3y", "primary", 1221, 5007, 1, 1095, 365, TRUE, 0, "PL#1221 Osteoporosis -> SAS 2007 Hip fracture"),
  list("adults_to_copd_3y", "primary", 5001, 5004, 1, 1095, 365, TRUE, 400000, "SAS 1001 Adults (400k cap) -> SAS 2004 COPD"),
  list("incident_t2dm_to_hf_5y", "primary", 5023, 5022, 1, 1825, 365, TRUE, 0, "IpciBench Incident T2DM -> HF"),
  list("copd_to_acute_exacerbation_180d", "primary", 5003, 9006, 1, 180, 365, FALSE, 0, "SAS 1003 COPD -> GP Systemic Steroid Rx (ATC H02AB)"),
  list("older_adults65_to_mortality_1y", "primary", 9001, 25, 1, 365, 365, TRUE, 400000, "SAS 1001 age>=65 (400k cap) -> PL#25 Death"),
  list("ckd_or_raasi_to_hyperkalemia_lab_1y", "primary", 9007, 9008, 1, 365, 365, TRUE, 0, "RAASi/CKD -> Lab K+(3005456)>=5.5 mmol/L (also check PL#940)"),
  list("asthma_to_severe_exacerbation_1y", "primary", 334, 9006, 1, 365, 365, FALSE, 0, "PL#334 Asthma -> GP Systemic Steroid Rx (ATC H02AB)"),
  list("women40_to_breast_cancer_5y", "primary", 9002, 991, 1, 1825, 365, TRUE, 400000, "SAS 1001 Women>=40 (400k cap) -> PL#991 Breast cancer"),
  list("adults40_to_ascvd_mace_5y", "primary", 9004, 9005, 1, 1825, 365, TRUE, 400000, "SAS 1001 Adults>=40 (400k cap) -> GP MACE (MI+Stroke+Death)"),
  list("t2dm_metformin_to_glycemic_failure_1y", "primary", 9009, 9010, 1, 365, 365, FALSE, 0, "T2DM+Metformin -> HbA1c>=64/8.0% or SAS 3002 2nd-line"),
  list("lab_ckd3_to_ckd_progression_3y", "primary", 9011, 9012, 1, 1095, 365, TRUE, 0, "Lab eGFR 30-59.9 -> >=40% eGFR drop / eGFR<15 / PL#930"),
  list("t2dm_egfr60_to_lab_ckd_5y", "primary", 9013, 9014, 1, 1825, 365, TRUE, 0, "T2DM+eGFR>=60 -> Sustained 2x eGFR<60 (>=90d apart)"),
  list("women_uti_to_recurrent_uti_180d", "primary", 9015, 1301, 29, 180, 365, FALSE, 0, "PL#1301 Female UTI -> Recurrent PL#1301 [29..180d]"),
  list("herpes_zoster_to_phn_180d", "primary", 9016, 9017, 1, 180, 365, TRUE, 0, "SNOMED 443943 Zoster -> SNOMED 4071164 PHN"),

  # --- 11 TOP BACKUPS & DIAGNOSTICS ---
  list("anemia_to_colorectal_cancer_1y", "backup", 5013, 5014, 1, 365, 365, TRUE, 0, "SAS 3003 Anemia -> SAS 3004 CRC"),
  list("adults_to_hip_fracture_3y", "backup", 5001, 5007, 1, 1095, 365, TRUE, 0, "SAS 1001 Adults (UNCAPPED test!) -> SAS 2007 Hip fracture"),
  list("incident_t2dm_to_af_5y", "backup", 5023, 5024, 1, 1825, 365, TRUE, 0, "IpciBench Incident T2DM -> AF"),
  list("t2dm_to_stroke_5y", "backup", 5008, 1422, 1, 1825, 365, TRUE, 0, "SAS 1008 T2DM -> PL#1422 Stroke (v=0)"),
  list("haematuria_to_urinary_tract_cancer_1y", "backup", 5033, 9018, 1, 365, 365, TRUE, 0, "SAS_scr 200012 Haematuria -> PL#989+#1003"),
  list("first_vte_to_recurrent_vte_3y", "backup", 9020, 1005, 1, 1095, 365, FALSE, 0, "PL#1005 VTE +90d landmark -> Recurrent PL#1005"),
  list("men50_to_prostate_cancer_5y", "backup", 9003, 1030, 1, 1825, 365, TRUE, 400000, "SAS 1001 Men>=50 (400k cap) -> PL#1030 Prostate cancer"),
  list("mental_disorder_to_psychosis_2y", "backup", 5034, 5035, 1, 730, 365, TRUE, 0, "SAS_scr 200035 Non-psychotic MH -> SAS_scr 200077 Psychosis"),
  list("depression_antidepressant_to_trd_1y", "backup", 1020, 1009, 1, 365, 365, TRUE, 0, "PL#1020 MDD -> PL#1009 TRD"),
  list("systemic_steroids_to_bone_fracture_3y", "backup", 5036, 990, 1, 1095, 365, TRUE, 0, "SAS 101181 Systemic steroids -> PL#990 Bone fracture"),
  list("pad_to_mace_3y", "backup", 5037, 9005, 1, 1095, 365, TRUE, 0, "SAS 101157 PAD -> GP MACE (MI+Stroke+Death)"),
  list("adults_routine_labs_to_cirrhosis_5y", "backup", 9021, 710, 1, 1825, 365, TRUE, 400000, "SAS 1001+Cr (400k cap) -> PL#710 Cirrhosis"),
  list("t2dm_to_diabetic_retinopathy_5y", "hold_diag", 5008, 9019, 1, 1825, 365, TRUE, 0, "SAS 1008 T2DM -> SNOMED 443767 Diabetic eye (vs SAS 2005=0)")
)

res_list <- lapply(task_specs, function(sp) {
  do.call(eval_task, sp)
})
res_df <- do.call(rbind, res_list)

out_csv <- file.path(out_dir, "ipci_feasibility.csv")
write.csv(res_df, out_csv, row.names = FALSE)

# Also save per-cohort audit table
cs_df <- do.call(rbind, lapply(cohort_status, as.data.frame, stringsAsFactors = FALSE))
write.csv(cs_df, file.path(out_dir, "ipci_cohorts_audit.csv"), row.names = FALSE)

cat("\n=== SUMMARY BY VERDICT ===\n")
print(table(res_df$slate_group, res_df$ipci_verdict))
cat(sprintf("\nWrote %d task feasibility results to %s\n", nrow(res_df), out_csv))
