#!/usr/bin/env Rscript
# Full TaskDiagnosticsV3-grade empirical screen of all IPCI expansion & rescue candidates
# (uncapped populations allowed, strict READ_ONLY IPCI version S ($IPCI_DUCKDB), minCellCount=5, 5-fold CV syAUC).
#
# Run with:
#   systemd-run --user --scope -p MemoryMax=3500M -p MemorySwapMax=0 Rscript --vanilla src/diagnostics/screen_ipci_expansion_v3.R

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(PhenotypeLibrary)
  library(CirceR)
  library(SqlRender)
})

SCRATCH_DB <- "/tmp/ptc_expand_v3.duckdb"
SPILL_DIR  <- "/tmp/duckdb_ptc_spill"
OUT_CSV    <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/ipci_expansion_v3_screen.csv")
dir.create(SPILL_DIR, recursive = TRUE, showWarnings = FALSE)
unlink(SCRATCH_DB)

con <- dbConnect(duckdb(), dbdir = SCRATCH_DB, config = list(
  memory_limit = "2200MB", threads = "2", preserve_insertion_order = "false", temp_directory = SPILL_DIR
))
on.exit({ try(dbDisconnect(con, shutdown = TRUE), silent = TRUE); unlink(SCRATCH_DB) }, add = TRUE)

dbExecute(con, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))
dbExecute(con, "CREATE TABLE work_cohorts (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE)")

DB_LAST_DATE <- as.character(dbGetQuery(con, "SELECT MAX(observation_period_end_date) AS d FROM cdm.main.observation_period")$d[1])

run_circe <- function(cid, json_str) {
  sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(json_str), CirceR::createGenerateOptions(generateStats = FALSE))
  sql <- SqlRender::render(sql, cdm_database_schema = "cdm.main", vocabulary_database_schema = "cdm.main",
                           target_database_schema = "main", results_database_schema = "main",
                           target_cohort_table = "work_cohorts", target_cohort_id = cid, warnOnMissingParameters = FALSE)
  sql <- SqlRender::translate(sql, targetDialect = "duckdb")
  for (s in SqlRender::splitSql(sql)) { s <- trimws(s); if (nzchar(s)) dbExecute(con, s) }
}
run_pl   <- function(pid) run_circe(pid, PhenotypeLibrary::getPlCohortDefinitionSet(pid)$json[1])
run_file <- function(cid, path) run_circe(cid, paste(readLines(path, warn = FALSE), collapse = "\n"))

t0 <- Sys.time()
cat("=== MATERIALIZING EXPANSION COHORTS ===\n")
for (pid in c(25, 405, 417, 710, 989, 1422)) run_pl(pid)

SAS <- file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts")
IPB <- file.path(Sys.getenv("IPB_DIR", "IpciBenchmark"), "cohorts")
run_file(5001, file.path(SAS, "1001.json"))
run_file(5007, file.path(SAS, "2007.json"))
run_file(5008, file.path(SAS, "1008.json"))
run_file(5014, file.path(SAS, "3004.json"))
run_file(5023, file.path(IPB, "target/Incident_T2DM_to_HF_5y_target.json"))
run_file(5024, file.path(IPB, "outcome/Incident_T2DM_to_AF_5y_outcome.json"))

# Fixed acute stroke: PL#1422 (+ 443454 cerebral infarction desc, - multi-infarct dementia 379778/377254/443864)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8101, w.subject_id, w.cohort_start_date, w.cohort_end_date
  FROM work_cohorts w
  WHERE w.cohort_definition_id = 1422
    AND NOT EXISTS (
      SELECT 1 FROM cdm.main.condition_occurrence co
      WHERE co.person_id = w.subject_id AND co.condition_start_date = w.cohort_start_date
        AND co.condition_concept_id IN (379778, 377254, 443864)
    )
  UNION ALL
  SELECT 8101, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 443454
")

# Adults >= 50 (from SAS 1001)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8102, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 5001 AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 50
")

# Major Osteoporotic Fracture (FRAX/QFracture: Hip/Femur + Vertebral + Radius/Forearm + Humerus)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8103, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (433856, 442560, 4174520, 4131595, 4278672, 442619)
")

# TIA (373503 + descendants)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8104, co.person_id, MIN(co.condition_start_date), MIN(co.condition_start_date)
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 373503
  GROUP BY co.person_id
")

# Cirrhosis decompensation (Ascites 200528, Esophageal varices 24966, Hepatic enceph 377604, Jaundice 137977) U Death (#25)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8105, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (200528, 24966, 377604, 137977)
  UNION ALL
  SELECT 8105, subject_id, cohort_start_date, cohort_end_date FROM work_cohorts WHERE cohort_definition_id = 25
")

# New-onset T2DM age >= 50 (from SAS 1008) & Pancreatic cancer (4180793 + desc)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8106, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c JOIN cdm.main.person p ON c.subject_id = p.person_id
  WHERE c.cohort_definition_id = 5008 AND (EXTRACT(YEAR FROM c.cohort_start_date) - p.year_of_birth) >= 50
")
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8107, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 4180793
")

# Adults with routine baseline lab (Creatinine 40762887 -> uncapped SAS 1001)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8108, c.subject_id, c.cohort_start_date, c.cohort_end_date
  FROM work_cohorts c
  WHERE c.cohort_definition_id = 5001
    AND c.subject_id IN (SELECT DISTINCT person_id FROM cdm.main.measurement WHERE measurement_concept_id = 40762887)
")

# Herpes zoster (443943) -> PHN (4071164)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8109, co.person_id, MIN(co.condition_start_date), MIN(co.condition_start_date)
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 443943 GROUP BY co.person_id
")
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8110, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 4071164
")

# RESCUE 1: Haematuria (437038 Blood in urine + 197381 Hematuria + desc) -> Urinary tract cancer (PL#989 Bladder U 196653 Kidney)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8111, co.person_id, MIN(co.condition_start_date), MIN(co.condition_start_date)
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (437038, 197381) GROUP BY co.person_id
")
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8112, subject_id, cohort_start_date, cohort_end_date FROM work_cohorts WHERE cohort_definition_id = 989
  UNION ALL
  SELECT 8112, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (197508, 196653)
")

# RESCUE 2: Oral Anticoagulant new-users (VKA 21600962 + FXa 43534760 + DTI 21600984): (a) AF + OAC, (b) All OAC new-users -> PL#417 GI Bleed 3y
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8113, d.person_id, MIN(d.drug_exposure_start_date), MIN(d.drug_exposure_start_date)
  FROM cdm.main.drug_exposure d
  JOIN cdm.main.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (21600962, 43534760, 21600984)
  GROUP BY d.person_id
")
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8114, o.subject_id, o.cohort_start_date, o.cohort_end_date
  FROM work_cohorts o
  WHERE o.cohort_definition_id = 8113
    AND EXISTS (
      SELECT 1 FROM work_cohorts af
      WHERE af.cohort_definition_id = 405 AND af.subject_id = o.subject_id
        AND af.cohort_start_date <= o.cohort_start_date + INTERVAL 30 DAY
    )
")

# RESCUE 3: Lab CKD Stage 3 (5 eGFR LOINCs) -> Lab Hyperkalemia (K+ 3005456 >= 5.5 mmol/L)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8115, person_id, MIN(measurement_date), MIN(measurement_date)
  FROM cdm.main.measurement
  WHERE measurement_concept_id IN (40764999, 46236952, 40771922, 36660257, 1619025)
    AND value_as_number >= 30 AND value_as_number < 60
  GROUP BY person_id
")
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8116, person_id, measurement_date, measurement_date
  FROM cdm.main.measurement
  WHERE measurement_concept_id = 3005456 AND value_as_number >= 5.5 AND value_as_number <= 12.0
")

# BONUS 1: Colorectal cancer (4180790 colon + 37168850 colorectal + 443390 rectum + SAS 3004)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8117, subject_id, cohort_start_date, cohort_end_date FROM work_cohorts WHERE cohort_definition_id = 5014
  UNION ALL
  SELECT 8117, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (4180790, 37168850, 443390)
")

# BONUS 2: Diabetic neuropathy (4044391 + desc)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8118, co.person_id, co.condition_start_date, co.condition_start_date
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 4044391
")

# BONUS 3: Iron-deficiency / any anemia (436659 + 439777 + desc) -> Colorectal cancer (8117) 1y (vs SAS 3003=807 ev!)
dbExecute(con, "
  INSERT INTO work_cohorts
  SELECT 8119, co.person_id, MIN(co.condition_start_date), MIN(co.condition_start_date)
  FROM cdm.main.condition_occurrence co
  JOIN cdm.main.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (436659, 439777) GROUP BY co.person_id
")

cat(sprintf("Materialized all expansion cohorts in %.1fs\n", as.numeric(difftime(Sys.time(), t0, units = "secs"))))

# Exact 5-fold CV site+year AUROC
compute_site_year_auroc <- function(cell_df) {
  if (nrow(cell_df) == 0 || sum(cell_df$pos) < 20 || sum(cell_df$neg) < 20) return(NA_real_)
  set.seed(20261126); K <- 5L
  split_counts <- function(cnt_vec) {
    mat <- matrix(0L, nrow = length(cnt_vec), ncol = K)
    for (i in seq_along(cnt_vec)) {
      n <- as.integer(cnt_vec[i]); if (n <= 0L) next
      base <- n %/% K; rem <- n %% K; mat[i, ] <- base
      if (rem > 0L) mat[i, sample.int(K, rem)] <- base + 1L
    }
    mat
  }
  pos_f <- split_counts(cell_df$pos); neg_f <- split_counts(cell_df$neg)
  weighted_auc <- function(sc, pw, nw) {
    keep <- (pw + nw) > 0; sc <- sc[keep]; pw <- as.numeric(pw[keep]); nw <- as.numeric(nw[keep])
    tot_p <- sum(pw); tot_n <- sum(nw); if (tot_p == 0 || tot_n == 0) return(NA_real_)
    ord <- order(sc); sc <- sc[ord]; pw <- pw[ord]; nw <- nw[ord]
    g <- cumsum(c(TRUE, diff(sc) != 0))
    p_g <- as.numeric(tapply(pw, g, sum)); n_g <- as.numeric(tapply(nw, g, sum))
    cum_n_below <- c(0, cumsum(n_g)[-length(n_g)])
    sum(p_g * (cum_n_below + 0.5 * n_g)) / (tot_p * tot_n)
  }
  aucs <- numeric(K); m_smooth <- 20.0
  logit <- function(p) log(pmin(pmax(p, 1e-6), 1 - 1e-6) / (1 - pmin(pmax(p, 1e-6), 1 - 1e-6)))
  for (k in seq_len(K)) {
    p_tr <- rowSums(pos_f[, -k, drop = FALSE]); n_tr <- rowSums(neg_f[, -k, drop = FALSE])
    p_te <- pos_f[, k]; n_te <- neg_f[, k]
    p0 <- (sum(p_tr) + 1) / (sum(p_tr + n_tr) + 2)
    s_p <- tapply(p_tr, cell_df$care_site_id, sum); s_t <- tapply(p_tr + n_tr, cell_df$care_site_id, sum)
    y_p <- tapply(p_tr, cell_df$idx_yr, sum); y_t <- tapply(p_tr + n_tr, cell_df$idx_yr, sum)
    site_rate <- (s_p + m_smooth * p0) / (s_t + m_smooth)
    yr_rate   <- (y_p + m_smooth * p0) / (y_t + m_smooth)
    sc <- logit(site_rate[as.character(cell_df$care_site_id)]) + logit(yr_rate[as.character(cell_df$idx_yr)]) - logit(p0)
    aucs[k] <- weighted_auc(sc, p_te, n_te)
  }
  round(mean(aucs, na.rm = TRUE), 4)
}

specs <- list(
  # Group A: Already PASS_PRIMARY backups
  list("incident_t2dm_to_af_5y",                    "A_int", 5023, 5024, 1, 1825, TRUE,  "IpciBench Incident T2DM -> AF"),
  list("t2dm_to_stroke_5y",                         "A_ext", 5008, 8101, 1, 1825, TRUE,  "SAS 1008 T2DM -> Fixed Acute Stroke (+443454 -VascDem)"),
  list("adults_to_hip_fracture_3y",                 "A_ext", 5001, 5007, 1, 1095, TRUE,  "SAS 1001 Adults (uncapped) -> SAS 2007 Hip fracture"),
  # Group B: Untested Grade A external backups
  list("adults50_to_major_osteoporotic_fracture_5y","A_ext", 8102, 8103, 1, 1825, TRUE,  "SAS 1001 Age>=50 -> FRAX MOF (Hip+Vert+Radius/Forearm+Humerus)"),
  list("tia_to_ischemic_stroke_90d",                "A_ext", 8104, 8101, 1,   90, TRUE,  "SNOMED 373503 TIA -> Fixed Acute Stroke [1..90d]"),
  list("tia_to_ischemic_stroke_90d_d2",             "A_ext", 8104, 8101, 2,   90, TRUE,  "SNOMED 373503 TIA -> Fixed Acute Stroke [2..90d]"),
  list("cirrhosis_to_decompensation_or_mortality_3y","A_ext", 710, 8105, 1, 1095, TRUE,  "PL#710 Cirrhosis -> Decomp (Ascites/Varices/HE/Jaundice)+Death"),
  list("new_t2dm50_to_pancreatic_cancer_3y",        "A_ext", 8106, 8107, 1, 1095, TRUE,  "SAS 1008 T2DM Age>=50 -> Pancreatic cancer (4180793)"),
  # Group C: Uncapped / Borderline / Rescues
  list("adults_routine_labs_to_cirrhosis_5y",       "A_ext", 8108,  710, 1, 1825, TRUE,  "SAS 1001+Cr (uncapped) -> PL#710 Cirrhosis"),
  list("herpes_zoster_to_phn_180d",                 "B_ext", 8109, 8110, 1,  180, TRUE,  "SNOMED 443943 Zoster -> SNOMED 4071164 PHN"),
  list("haematuria_to_urinary_tract_cancer_1y",     "A_ext", 8111, 8112, 1,  365, TRUE,  "RESCUE: 437038 Blood in urine -> PL#989 Bladder + 196653 Kidney"),
  list("af_oac_to_gi_bleed_3y_all_oac",             "A_ext", 8114,  417, 1, 1095, TRUE,  "RESCUE: AF + ANY OAC (VKA+DOAC) -> PL#417 Acute GI Bleed 3y"),
  list("oac_new_user_to_gi_bleed_3y",               "A_ext", 8113,  417, 1, 1095, TRUE,  "RESCUE: ALL OAC new-users (VKA+DOAC) -> PL#417 Acute GI Bleed 3y"),
  list("lab_ckd3_to_hyperkalemia_lab_3y",           "A_ext", 8115, 8116, 1, 1095, TRUE,  "RESCUE: Lab CKD3 (eGFR 30-59.9) -> Lab K+>=5.5 mmol/L 3y"),
  list("lab_ckd3_to_hyperkalemia_lab_1y",           "A_ext", 8115, 8116, 1,  365, TRUE,  "RESCUE: Lab CKD3 (eGFR 30-59.9) -> Lab K+>=5.5 mmol/L 1y"),
  list("anemia_to_colorectal_cancer_1y_broad",      "A_ext", 8119, 8117, 1,  365, TRUE,  "RESCUE: Anemia (436659+439777) -> CRC (4180790/37168850/443390) 1y"),
  # Group D: High-power Grade A external bonus candidates
  list("adults50_to_colorectal_cancer_5y",          "A_ext", 8102, 8117, 1, 1825, TRUE,  "BONUS: SAS 1001 Age>=50 -> CRC (QCancer-Colorectal) 5y"),
  list("t2dm_to_diabetic_neuropathy_5y",            "A_ext", 5008, 8118, 1, 1825, TRUE,  "BONUS: SAS 1008 T2DM -> Diabetic neuropathy 4044391 (RECODe) 5y")
)

cat("\n=== V3 SCREENING RESULTS (ALL UNCAPPED) ===\n")
rows <- list()
for (sp in specs) {
  tid <- sp[[1]]; gr <- sp[[2]]; tc <- sp[[3]]; oc <- sp[[4]]
  t_s <- sp[[5]]; t_e <- sp[[6]]; rm_p <- sp[[7]]; desc <- sp[[8]]
  prior_clause <- if (rm_p) sprintf("AND NOT EXISTS (SELECT 1 FROM work_cohorts o WHERE o.cohort_definition_id = %d AND o.subject_id = t.subject_id AND o.cohort_start_date < t.idx_dt + INTERVAL %d DAY)", oc, t_s) else ""
  dbExecute(con, "DROP TABLE IF EXISTS ev_t")
  dbExecute(con, sprintf("
    CREATE TEMP TABLE ev_t AS
    WITH t_first AS (SELECT subject_id, MIN(cohort_start_date) AS idx_dt FROM work_cohorts WHERE cohort_definition_id = %d GROUP BY subject_id),
    t_elig AS (
      SELECT t.subject_id, t.idx_dt, op.observation_period_end_date AS op_end, p.care_site_id,
             EXTRACT(YEAR FROM t.idx_dt)::INT AS idx_yr, (EXTRACT(YEAR FROM t.idx_dt) - p.year_of_birth)::INT AS age
      FROM t_first t
      JOIN cdm.main.observation_period op ON t.subject_id = op.person_id
       AND t.idx_dt >= op.observation_period_start_date + INTERVAL 365 DAY AND t.idx_dt <= op.observation_period_end_date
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
           CASE WHEN d.death_date IS NOT NULL AND d.death_date >= e.idx_dt + INTERVAL 1 DAY AND d.death_date <= e.idx_dt + INTERVAL %d DAY THEN 1 ELSE 0 END AS died_in_tar
    FROM t_elig e LEFT JOIN o_first o ON e.subject_id = o.subject_id
    LEFT JOIN cdm.main.death d ON e.subject_id = d.person_id
  ", tc, prior_clause, oc, t_s, t_e, t_s, t_s, t_e, t_e))

  s <- dbGetQuery(con, sprintf("
    SELECT COUNT(*) AS pop, SUM(has_event) AS ev, ROUND(MEDIAN(age), 1) AS med_age,
           SUM(CASE WHEN has_event = 1 AND tar_day <= 7 THEN 1 ELSE 0 END) AS ev_d1_7,
           SUM(CASE WHEN has_event = 0 AND follow_days >= %d THEN 1 ELSE 0 END) AS comp_nc,
           SUM(CASE WHEN has_event = 0 AND died_in_tar = 1 THEN 1 ELSE 0 END) AS comp_d,
           SUM(CAST(CASE WHEN has_event = 1 THEN tar_day ELSE tar_follow END AS BIGINT)) AS pdays
    FROM ev_t
  ", t_e))
  cells <- dbGetQuery(con, "SELECT care_site_id, idx_yr, SUM(has_event)::INT AS pos, (COUNT(*) - SUM(has_event))::INT AS neg FROM ev_t WHERE care_site_id IS NOT NULL GROUP BY 1, 2")
  sy <- compute_site_year_auroc(cells)
  sagg <- dbGetQuery(con, "SELECT care_site_id, COUNT(*) AS n, SUM(has_event) AS ev FROM ev_t GROUP BY 1")
  zsite <- round(100 * sum(sagg$n[sagg$ev == 0]) / max(1, sum(sagg$n)), 2)

  pop <- as.numeric(s$pop[1]); ev <- as.numeric(s$ev[1])
  ho <- round(ev * 0.10)
  d17 <- if (ev > 0) round(100 * as.numeric(s$ev_d1_7[1]) / ev, 1) else 0
  csh <- min(1, 7 * pop / max(1, as.numeric(s$pdays[1])))
  er  <- if (t_e >= 31 && csh > 0 && ev > 0) round((as.numeric(s$ev_d1_7[1]) / ev) / csh, 2) else NA_real_

  verdict <- if (ev < 1000) "UNDERPOWERED"
             else if (!is.na(sy) && sy >= 0.70 || zsite > 25) "CONFOUNDING_FLAG"
             else if (!is.na(er) && er > 5) "EARLY_SPIKE_REVIEW"
             else if (ev >= 2000) "PASS_PRIMARY_V3"
             else "PASS_SECONDARY_V3"

  cat(sprintf("  %-44s | %-18s | N=%7d ev=%6d (HO=%4d) rate=%5.2f%% | d1-7=%4.1f%% (x%4.2f) | syAUC=%.4f 0site=%5.1f%%\n",
              tid, verdict, as.integer(pop), as.integer(ev), as.integer(ho), 100*ev/max(1,pop),
              d17, ifelse(is.na(er), 0, er), ifelse(is.na(sy), -1, sy), zsite))

  rows[[tid]] <- data.frame(
    task_id = tid, grade = gr, tar_start = t_s, tar_end = t_e,
    eligible_pop = as.integer(pop), events_in_tar = as.integer(ev), est_ho_uncapped = as.integer(ho),
    event_rate_pct = round(100 * ev / max(1, pop), 3), median_age = s$med_age[1],
    early_d1_7_pct = d17, early_ratio = er, auroc_site_plus_year = sy, pct_zero_event_sites = zsite,
    verdict = verdict, description = desc, stringsAsFactors = FALSE
  )
}

res_df <- do.call(rbind, rows)
write.csv(res_df, OUT_CSV, row.names = FALSE)
cat(sprintf("\nWrote %d expansion screening results to %s\n", nrow(res_df), OUT_CSV))
print(table(res_df$verdict))
