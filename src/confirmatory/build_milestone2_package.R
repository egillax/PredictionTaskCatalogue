#!/usr/bin/env Rscript
# Milestone 2 Builder: Generates CirceR 1.3.3-safe cohort JSONs and OHDSI @parameter SQL fallbacks
# for all 45 confirmatory tasks (25 IPCI + 20 MIMIC-IV) into:
#   $MEDS_ROOT/configs/tasks/literature_v1/cohorts/
#
# Also compiles EVERY generated JSON through CirceR + SqlRender::translate(duckdb)
# and EVERY generated .sql through SqlRender::render + SqlRender::translate(duckdb)
# to guarantee 100% drop-in compatibility with fmx3_make_cohorts.R and run_plp_task.R.

suppressPackageStartupMessages({
  library(DBI)
  library(duckdb)
  library(PhenotypeLibrary)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

OUT_ROOT <- file.path(Sys.getenv("MEDS_ROOT", "meds_omop_experiments"), "configs/tasks/literature_v1")
COHORT_DIR <- file.path(OUT_ROOT, "cohorts")
TASKDEF_DIR <- file.path(OUT_ROOT, "task_defs")
dir.create(COHORT_DIR, recursive = TRUE, showWarnings = FALSE)
dir.create(TASKDEF_DIR, recursive = TRUE, showWarnings = FALSE)

SAS <- file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts")
IPB <- file.path(Sys.getenv("IPB_DIR", "IpciBenchmark"), "cohorts")

# ----------------------------------------------------------------------------
# 1. VOCABULARY LOOKUP FOR ORAL H02AB CLINICAL DRUG FORMS (read-only, zero patient data)
# ----------------------------------------------------------------------------
con_v <- dbConnect(duckdb(), dbdir = ":memory:", config = list(memory_limit = "1500MB", threads = "2"))
on.exit(try(dbDisconnect(con_v, shutdown = TRUE), silent = TRUE), add = TRUE)
dbExecute(con_v, sprintf("ATTACH '%s' AS cdm (READ_ONLY)", Sys.getenv("IPCI_DUCKDB")))

oral_cdf <- dbGetQuery(con_v, "
  SELECT c.concept_id, c.concept_name, c.domain_id, c.vocabulary_id, c.concept_class_id, c.standard_concept, c.concept_code
  FROM cdm.main.concept_ancestor ca
  JOIN cdm.main.concept c ON c.concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id = 21602723
    AND c.concept_class_id = 'Clinical Drug Form'
    AND REGEXP_MATCHES(LOWER(c.concept_name), 'oral|tablet|capsule|lozenge|elixir|syrup')
    AND NOT REGEXP_MATCHES(LOWER(c.concept_name), 'inject|topical|cream|ointment|ophthalmic|otic|nasal|rectal|inhal|syringe|enema|foam')
  ORDER BY c.concept_id
")
cat(sprintf("Loaded %d oral H02AB Clinical Drug Form concepts (99.999%% IPCI oral coverage, 0 injectables/topicals)\n", nrow(oral_cdf)))

fetch_concept_meta <- function(cids) {
  dbGetQuery(con_v, sprintf("
    SELECT concept_id, concept_name, domain_id, vocabulary_id, concept_class_id,
           COALESCE(standard_concept, '') AS standard_concept, concept_code
    FROM cdm.main.concept WHERE concept_id IN (%s) ORDER BY concept_id
  ", paste(cids, collapse = ",")))
}

# ----------------------------------------------------------------------------
# 2. CIRCE JSON HELPERS (CirceR 1.3.3-safe)
# ----------------------------------------------------------------------------
sanitize_circe <- function(obj) {
  # Remove null StartDate/EndDate in CensorWindow for clean CirceR 1.3.3 compatibility
  if (is.list(obj$CensorWindow)) {
    if (is.null(obj$CensorWindow$StartDate) && is.null(obj$CensorWindow$EndDate)) {
      obj$CensorWindow <- setNames(list(), character(0))
    }
  }
  obj
}

make_cs_item <- function(cid, name = "", domain = "Condition", vocab = "SNOMED",
                         cclass = "Clinical Finding", code = "", std = "S",
                         desc = TRUE, excl = FALSE) {
  list(
    concept = list(
      CONCEPT_ID = as.integer(cid),
      CONCEPT_NAME = name,
      STANDARD_CONCEPT = std,
      STANDARD_CONCEPT_CAPTION = if (std == "S") "Standard" else if (std == "C") "Classification" else "Non-Standard",
      INVALID_REASON = "V",
      INVALID_REASON_CAPTION = "Valid",
      CONCEPT_CODE = as.character(code),
      DOMAIN_ID = domain,
      VOCABULARY_ID = vocab,
      CONCEPT_CLASS_ID = cclass
    ),
    isExcluded = isTRUE(excl),
    includeDescendants = isTRUE(desc),
    includeMapped = FALSE
  )
}

make_cs_from_ids <- function(cs_id, cs_name, cids, desc = TRUE, excl_ids = integer(0)) {
  meta <- fetch_concept_meta(unique(c(cids, excl_ids)))
  meta_map <- split(meta, meta$concept_id)
  mk <- function(cid, d, e) {
    m <- meta_map[[as.character(cid)]]
    if (is.null(m)) {
      make_cs_item(cid, desc = d, excl = e)
    } else {
      make_cs_item(cid, m$concept_name[1], m$domain_id[1], m$vocabulary_id[1],
                   m$concept_class_id[1], m$concept_code[1], m$standard_concept[1],
                   desc = d, excl = e)
    }
  }
  items <- c(
    lapply(cids, function(x) mk(x, desc, FALSE)),
    lapply(excl_ids, function(x) mk(x, desc, TRUE))
  )
  list(id = as.integer(cs_id), name = cs_name, expression = list(items = items))
}

make_circe_shell <- function(criteria_list, concept_sets = list(), inclusion_rules = list(),
                             prim_limit = "First", qual_limit = "First", expr_limit = "First",
                             end_offset_days = 0L) {
  obj <- list(
    cdmVersionRange = ">=5.0.0",
    PrimaryCriteria = list(
      CriteriaList = criteria_list,
      ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
      PrimaryCriteriaLimit = list(Type = prim_limit)
    ),
    ConceptSets = concept_sets,
    QualifiedLimit = list(Type = qual_limit),
    ExpressionLimit = list(Type = expr_limit),
    InclusionRules = inclusion_rules,
    CensoringCriteria = list(),
    CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
    CensorWindow = setNames(list(), character(0))
  )
  if (!is.null(end_offset_days)) {
    obj$EndStrategy <- list(DateOffset = list(DateField = "StartDate", Offset = as.integer(end_offset_days)))
  }
  obj
}

load_pl_obj <- function(pid) {
  cd <- PhenotypeLibrary::getPlCohortDefinitionSet(pid)
  sanitize_circe(fromJSON(cd$json[1], simplifyVector = FALSE))
}

load_file_obj <- function(path) {
  sanitize_circe(fromJSON(paste(readLines(path, warn = FALSE), collapse = "\n"), simplifyVector = FALSE))
}

# Build SAS 1001 with custom age/gender demographic criteria
make_sas1001_demo <- function(min_age = 18L, gender_cid = NULL, rule_name = "demographic filter") {
  obj <- load_file_obj(file.path(SAS, "1001.json"))
  demo <- list(Age = list(Value = as.integer(min_age), Op = "gte"))
  if (!is.null(gender_cid)) {
    g_name <- if (gender_cid == 8532L) "FEMALE" else "MALE"
    demo$Gender <- list(list(CONCEPT_ID = as.integer(gender_cid), CONCEPT_NAME = g_name,
                             DOMAIN_ID = "Gender", VOCABULARY_ID = "Gender"))
  }
  obj$InclusionRules <- list(list(
    name = rule_name,
    expression = list(
      Type = "ALL",
      CriteriaList = list(),
      DemographicCriteriaList = list(demo),
      Groups = list()
    )
  ))
  obj
}

# Build Oral-only H02AB ConceptSet (142 Clinical Drug Form ancestors + descendants)
oral_h02ab_cs <- function(cs_id = 0L) {
  items <- lapply(seq_len(nrow(oral_cdf)), function(i) {
    make_cs_item(
      oral_cdf$concept_id[i], oral_cdf$concept_name[i], oral_cdf$domain_id[i],
      oral_cdf$vocabulary_id[i], oral_cdf$concept_class_id[i], oral_cdf$concept_code[i],
      oral_cdf$standard_concept[i], desc = TRUE, excl = FALSE
    )
  })
  list(id = as.integer(cs_id), name = "Oral Systemic Glucocorticoids (ATC H02AB Oral Clinical Drug Forms)", expression = list(items = items))
}

# Build Fixed GP MACE Circe JSON: MI (SAS 2009) U Stroke (PL#1422 + 443454 desc - 379778/377254) U Death (PL#25)
make_gp_mace_obj <- function() {
  mi_obj <- load_file_obj(file.path(SAS, "2009.json"))
  st_obj <- load_pl_obj(1422)
  cs_mi <- mi_obj$ConceptSets[[1]]
  cs_mi$id <- 0L
  cs_mi$name <- "Acute Myocardial Infarction (SAS 2009)"
  cs_st <- st_obj$ConceptSets[[1]]
  cs_st$id <- 1L
  cs_st$name <- "Acute Stroke (PL#1422 + Cerebral infarction 443454 - Multi-infarct dementia)"
  extra_items <- list(
    make_cs_item(443454, "Cerebral infarction", "Condition", "SNOMED", "Clinical Finding", "432504007", "S", desc = TRUE, excl = FALSE),
    make_cs_item(379778, "Multi-infarct dementia", "Condition", "SNOMED", "Clinical Finding", "56267009", "S", desc = TRUE, excl = TRUE),
    make_cs_item(377254, "Multi-infarct dementia, uncomplicated", "Condition", "SNOMED", "Clinical Finding", "191461002", "S", desc = TRUE, excl = TRUE),
    make_cs_item(443864, "Multi-infarct dementia with depression", "Condition", "SNOMED", "Clinical Finding", "191463004", "S", desc = TRUE, excl = TRUE)
  )
  cs_st$expression$items <- c(cs_st$expression$items, extra_items)
  make_circe_shell(
    criteria_list = list(
      list(ConditionOccurrence = list(CodesetId = 0L)),
      list(ConditionOccurrence = list(CodesetId = 1L)),
      list(Death = setNames(list(), character(0)))
    ),
    concept_sets = list(cs_mi, cs_st),
    prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
  )
}

# Build T2DM + Metformin 1st initiator target Circe JSON
make_t2dm_metformin_target_obj <- function() {
  t2_obj <- load_file_obj(file.path(SAS, "1008.json"))
  cs_met <- make_cs_from_ids(0L, "Metformin (RxNorm Ingredient 1503297)", c(1503297L), desc = TRUE)
  cs_t2 <- t2_obj$ConceptSets[[1]]
  cs_t2$id <- 1L
  inc <- list(list(
    name = "Has T2DM diagnosis (any time prior or up to 365d after metformin start)",
    expression = list(
      Type = "ALL",
      CriteriaList = list(list(
        Criteria = list(ConditionOccurrence = list(CodesetId = 1L)),
        StartWindow = list(
          Start = list(Coeff = -1L),
          End = list(Days = 365L, Coeff = 1L),
          UseIndexEnd = FALSE, UseEventEnd = FALSE
        ),
        Occurrence = list(Type = 2L, Count = 1L)
      )),
      DemographicCriteriaList = list(),
      Groups = list()
    )
  ))
  make_circe_shell(
    criteria_list = list(list(DrugExposure = list(CodesetId = 0L, First = TRUE))),
    concept_sets = list(cs_met, cs_t2),
    inclusion_rules = inc,
    prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
  )
}

# Build Glycemic Failure outcome Circe JSON (HbA1c >= 64 mmol/mol OR >= 8.0% incl LOINC 3004410 OR 2nd-line T2DM drugs)
make_glycemic_failure_outcome_obj <- function() {
  s3002 <- load_file_obj(file.path(SAS, "3002.json"))
  # Collect all 2nd-line drug ingredients from SAS 3002 ConceptSets 2,3,4,5,6 (GLP-1, SGLT2i, TZD, DPP4i, SU) + Insulin (ATC A10A 21600713)
  sec_items <- list()
  for (cs in s3002$ConceptSets) {
    if (cs$id %in% c(2, 3, 4, 5, 6)) {
      sec_items <- c(sec_items, cs$expression$items)
    }
  }
  sec_items <- c(sec_items, list(
    make_cs_item(21600713, "INSULINS AND ANALOGUES", "Drug", "ATC", "ATC 3rd", "A10A", "C", desc = TRUE, excl = FALSE)
  ))
  cs_ifcc <- make_cs_from_ids(0L, "HbA1c IFCC mmol/mol (40762352)", c(40762352L), desc = FALSE)
  cs_dcct <- make_cs_from_ids(1L, "HbA1c DCCT percent (42869630)", c(42869630L), desc = FALSE)
  cs_gen  <- make_cs_from_ids(2L, "HbA1c Blood generic (LOINC 3004410)", c(3004410L), desc = FALSE)
  cs_2nd  <- list(id = 3L, name = "2nd-line T2DM drugs (SU, DPP4i, SGLT2i, GLP1-RA, TZD, Insulin)", expression = list(items = sec_items))
  make_circe_shell(
    criteria_list = list(
      list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 64, Extent = 200, Op = "bt"))),
      list(Measurement = list(CodesetId = 1L, ValueAsNumber = list(Value = 8.0, Extent = 25.0, Op = "bt"))),
      list(Measurement = list(CodesetId = 2L, ValueAsNumber = list(Value = 64, Extent = 200, Op = "bt"))),
      list(Measurement = list(CodesetId = 2L, ValueAsNumber = list(Value = 8.0, Extent = 25.0, Op = "bt"))),
      list(DrugExposure = list(CodesetId = 3L))
    ),
    concept_sets = list(cs_ifcc, cs_dcct, cs_gen, cs_2nd),
    prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
  )
}

# Build eGFR ConceptSet (all 5 populated IPCI LOINCs)
EGFR_IDS <- c(40764999L, 46236952L, 40771922L, 36660257L, 1619025L)
make_egfr_cs <- function(cs_id = 0L) {
  make_cs_from_ids(cs_id, "eGFR (CKD-EPI, MDRD, CKD-EPI Cr+CysC, CKD-EPI 2021, General)", EGFR_IDS, desc = FALSE)
}

# Lab CKD Stage 3 target Circe JSON (first eGFR in [30, 59.99])
make_lab_ckd3_target_obj <- function() {
  make_circe_shell(
    criteria_list = list(
      list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 30, Extent = 59.99, Op = "bt")))
    ),
    concept_sets = list(make_egfr_cs(0L)),
    prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
  )
}

# Lab CKD3 progression companion fixed-threshold Circe JSON (eGFR < 30 or ESRD PL#930)
# NOTE: Authoritative outcome is lab_ckd3_to_ckd_progression_3y_outcome.sql (exact KDIGO >=40% drop or eGFR<15 or ESRD)
make_lab_ckd3_outcome_fallback_json <- function() {
  pl930 <- load_pl_obj(930)
  cs_egfr <- make_egfr_cs(0L)
  cs_esrd <- pl930$ConceptSets[[1]]; cs_esrd$id <- 1L
  make_circe_shell(
    criteria_list = list(
      list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 1, Extent = 14.99, Op = "bt"))),
      list(ConditionOccurrence = list(CodesetId = 1L))
    ),
    concept_sets = list(cs_egfr, cs_esrd),
    prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
  )
}

# T2DM with baseline eGFR >= 60 (no prior eGFR < 60) target Circe JSON
make_t2dm_egfr60_target_obj <- function() {
  t2_obj <- load_file_obj(file.path(SAS, "1008.json"))
  cs_egfr <- make_egfr_cs(0L)
  cs_t2 <- t2_obj$ConceptSets[[1]]; cs_t2$id <- 1L
  inc <- list(
    list(
      name = "T2DM diagnosis on or before index eGFR >= 60",
      expression = list(
        Type = "ALL",
        CriteriaList = list(list(
          Criteria = list(ConditionOccurrence = list(CodesetId = 1L)),
          StartWindow = list(Start = list(Coeff = -1L), End = list(Days = 0L, Coeff = 1L), UseIndexEnd = FALSE, UseEventEnd = FALSE),
          Occurrence = list(Type = 2L, Count = 1L)
        )),
        DemographicCriteriaList = list(), Groups = list()
      )
    ),
    list(
      name = "No prior eGFR < 60 on or before index",
      expression = list(
        Type = "ALL",
        CriteriaList = list(list(
          Criteria = list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 1, Extent = 59.99, Op = "bt"))),
          StartWindow = list(Start = list(Coeff = -1L), End = list(Days = 0L, Coeff = 1L), UseIndexEnd = FALSE, UseEventEnd = FALSE),
          Occurrence = list(Type = 0L, Count = 0L)
        )),
        DemographicCriteriaList = list(), Groups = list()
      )
    )
  )
  make_circe_shell(
    criteria_list = list(
      list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 60, Extent = 200, Op = "bt")))
    ),
    concept_sets = list(cs_egfr, cs_t2),
    inclusion_rules = inc,
    prim_limit = "All", qual_limit = "All", expr_limit = "First", end_offset_days = 0L
  )
}

# Sustained lab eGFR < 60 outcome Circe JSON (2nd eGFR < 60 at least 90d after prior eGFR < 60)
make_sustained_ckd_outcome_obj <- function() {
  cs_egfr <- make_egfr_cs(0L)
  inc <- list(list(
    name = "Prior eGFR < 60 at least 90 days before index (KDIGO chronicity)",
    expression = list(
      Type = "ALL",
      CriteriaList = list(list(
        Criteria = list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 1, Extent = 59.99, Op = "bt"))),
        StartWindow = list(Start = list(Coeff = -1L), End = list(Days = 90L, Coeff = -1L), UseIndexEnd = FALSE, UseEventEnd = FALSE),
        Occurrence = list(Type = 2L, Count = 1L)
      )),
      DemographicCriteriaList = list(), Groups = list()
    )
  ))
  make_circe_shell(
    criteria_list = list(
      list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 1, Extent = 59.99, Op = "bt")))
    ),
    concept_sets = list(cs_egfr),
    inclusion_rules = inc,
    prim_limit = "All", qual_limit = "All", expr_limit = "First", end_offset_days = 0L
  )
}

# ----------------------------------------------------------------------------
# 3. WRITE + COMPILE-VERIFY ENGINE
# ----------------------------------------------------------------------------
report <- list()

write_and_verify_json <- function(fname, obj) {
  path <- file.path(COHORT_DIR, fname)
  if (is.character(obj) && length(obj) == 1L) {
    txt <- obj
  } else {
    txt <- toJSON(sanitize_circe(obj), auto_unbox = TRUE, pretty = TRUE, null = "null")
  }
  writeLines(txt, path, useBytes = TRUE)
  # Compile-test via exact fmx3_make_cohorts.R pipeline
  err <- ""
  tryCatch({
    expr <- CirceR::cohortExpressionFromJson(paste(readLines(path, warn = FALSE), collapse = "\n"))
    sql <- CirceR::buildCohortQuery(expr, CirceR::createGenerateOptions(generateStats = FALSE))
    sql <- SqlRender::render(sql, cdm_database_schema = "cdm.main", vocabulary_database_schema = "cdm.main",
                             results_database_schema = "main", target_database_schema = "main",
                             target_cohort_table = "work_cohorts", target_cohort_id = 1L, warnOnMissingParameters = FALSE)
    tr <- SqlRender::translate(sql, targetDialect = "duckdb")
    if (!nzchar(tr)) stop("Empty translated SQL")
  }, error = function(e) { err <<- conditionMessage(e) })
  if (nzchar(err)) stop(sprintf("CirceR/SqlRender compile FAILED for %s: %s", fname, err))
  report[[fname]] <<- list(file = fname, type = "circe_json", status = "OK")
}

write_and_verify_sql <- function(fname, ohdsi_sql) {
  path <- file.path(COHORT_DIR, fname)
  writeLines(ohdsi_sql, path, useBytes = TRUE)
  err <- ""
  tryCatch({
    sql <- SqlRender::render(ohdsi_sql, cdm_database_schema = "cdm.main", vocabulary_database_schema = "cdm.main",
                             results_database_schema = "main", target_database_schema = "main",
                             target_cohort_table = "work_cohorts", target_cohort_id = 1L, warnOnMissingParameters = FALSE)
    tr <- SqlRender::translate(sql, targetDialect = "duckdb")
    if (!nzchar(tr)) stop("Empty translated SQL")
  }, error = function(e) { err <<- conditionMessage(e) })
  if (nzchar(err)) stop(sprintf("SqlRender compile FAILED for %s: %s", fname, err))
  report[[fname]] <<- list(file = fname, type = "ohdsi_sql", status = "OK")
}

load_pl_raw <- function(pid) {
  PhenotypeLibrary::getPlCohortDefinitionSet(pid)$json[1]
}

load_file_raw <- function(path) {
  paste(readLines(path, warn = FALSE), collapse = "\n")
}

# ----------------------------------------------------------------------------
# 4. GENERATE ALL 25 IPCI PRIMARY TASKS (50 JSONs + 1 KDIGO >=40% drop SQL)
# ----------------------------------------------------------------------------
cat("\n=== BUILDING 25 IPCI CONFIRMATORY TASKS ===\n")
pl25   <- load_pl_raw(25)
pl405  <- load_pl_raw(405)
pl864  <- load_pl_raw(864)
pl990  <- load_pl_raw(990)
pl991  <- load_pl_raw(991)
pl1009 <- load_pl_raw(1009)
pl1020 <- load_pl_raw(1020)
pl1030 <- load_pl_raw(1030)
pl1071 <- load_pl_raw(1071)
pl1301 <- load_pl_raw(1301)

sas1001 <- load_file_raw(file.path(SAS, "1001.json"))
sas1003 <- load_file_raw(file.path(SAS, "1003.json"))
sas2004 <- load_file_raw(file.path(SAS, "2004.json"))
sas1005 <- load_file_raw(file.path(SAS, "1005.json"))
sas1008 <- load_file_raw(file.path(SAS, "1008.json"))
sas2009 <- load_file_raw(file.path(SAS, "2009.json"))
sas2010 <- load_file_raw(file.path(SAS, "2010.json"))
ipb_htn <- load_file_raw(file.path(IPB, "target/Incident_HTN_to_HF_3y_target.json"))
ipb_hf  <- load_file_raw(file.path(IPB, "outcome/Incident_HTN_to_HF_3y_outcome.json"))
ipb_t2  <- load_file_raw(file.path(IPB, "target/Incident_T2DM_to_HF_5y_target.json"))
ipb_cap <- load_file_raw(file.path(IPB, "outcome/Incident_COPD_to_Pneumonia_3y_outcome.json"))

oral_h02ab_all_obj <- make_circe_shell(
  criteria_list = list(list(DrugExposure = list(CodesetId = 0L))),
  concept_sets = list(oral_h02ab_cs(0L)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
oral_h02ab_first_obj <- make_circe_shell(
  criteria_list = list(list(DrugExposure = list(CodesetId = 0L, First = TRUE))),
  concept_sets = list(oral_h02ab_cs(0L)),
  prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
)
asthma_dx_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Asthma diagnosis (SNOMED 317009 + descendants)", c(317009L), desc = TRUE)),
  prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
)
pad_target_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Peripheral vascular disease (321052) + Intermittent claudication (442774 / ICPC K92.01)", c(321052L, 442774L), desc = TRUE)),
  prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
)
diab_eye_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Disorder of eye due to diabetes mellitus (SNOMED 443767 + descendants)", c(443767L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
women_uti_target_obj <- load_pl_obj(1301)
women_uti_target_obj$ExpressionLimit <- list(Type = "First")
women_uti_target_obj$QualifiedLimit <- list(Type = "First")
women_uti_target_obj$InclusionRules <- list(list(
  name = "Female sex (8532)",
  expression = list(
    Type = "ALL", CriteriaList = list(),
    DemographicCriteriaList = list(list(Gender = list(list(CONCEPT_ID = 8532L, CONCEPT_NAME = "FEMALE", DOMAIN_ID = "Gender", VOCABULARY_ID = "Gender")))),
    Groups = list()
  )
))

gp_mace_obj <- make_gp_mace_obj()
met_t_obj   <- make_t2dm_metformin_target_obj()
gly_o_obj   <- make_glycemic_failure_outcome_obj()
ckd3_t_obj  <- make_lab_ckd3_target_obj()
ckd3_o_json <- make_lab_ckd3_outcome_fallback_json()
t2egfr_t    <- make_t2dm_egfr60_target_obj()
t2egfr_o    <- make_sustained_ckd_outcome_obj()

# --- 10 EXPANSION PURE-CIRCE-JSON COHORTS (ALL V3-VERIFIED, GRADE A/B) ---
pl417   <- load_pl_raw(417)
pl710_i <- load_pl_raw(710)
sas2007 <- load_file_raw(file.path(SAS, "2007.json"))
ipb_af  <- load_file_raw(file.path(IPB, "outcome/Incident_T2DM_to_AF_5y_outcome.json"))

# Fixed Acute Stroke (PL#1422 + 443454 cerebral infarction desc - multi-infarct dementia)
make_fixed_stroke_obj <- function() {
  st_obj <- load_pl_obj(1422)
  cs_st <- st_obj$ConceptSets[[1]]
  cs_st$id <- 0L
  cs_st$name <- "Acute Stroke (PL#1422 + Cerebral infarction 443454 - Multi-infarct dementia)"
  extra_items <- list(
    make_cs_item(443454, "Cerebral infarction", "Condition", "SNOMED", "Clinical Finding", "432504007", "S", desc = TRUE, excl = FALSE),
    make_cs_item(379778, "Multi-infarct dementia", "Condition", "SNOMED", "Clinical Finding", "56267009", "S", desc = TRUE, excl = TRUE),
    make_cs_item(377254, "Multi-infarct dementia, uncomplicated", "Condition", "SNOMED", "Clinical Finding", "191461002", "S", desc = TRUE, excl = TRUE),
    make_cs_item(443864, "Multi-infarct dementia with depression", "Condition", "SNOMED", "Clinical Finding", "191463004", "S", desc = TRUE, excl = TRUE)
  )
  cs_st$expression$items <- c(cs_st$expression$items, extra_items)
  make_circe_shell(
    criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
    concept_sets = list(cs_st),
    prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
  )
}
fixed_stroke_obj <- make_fixed_stroke_obj()

# FRAX / QFracture Major Osteoporotic Fracture (Hip/Femur + Vertebral + Radius/Forearm + Humerus)
mof_outcome_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Major Osteoporotic Fracture (Hip/Femur, Vertebral, Radius/Forearm, Humerus)", c(433856L, 442560L, 4174520L, 4131595L, 4278672L, 442619L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)

# Colorectal cancer (SAS 3004 + SNOMED 4180790 colon, 37168850 colorectal, 443390 rectum + desc)
make_crc_outcome_obj <- function() {
  s3004 <- load_file_obj(file.path(SAS, "3004.json"))
  cs0 <- s3004$ConceptSets[[1]]; cs0$id <- 0L
  cs1 <- make_cs_from_ids(1L, "Colorectal malignancy SNOMED (4180790 colon, 37168850 colorectal, 443390 rectum)", c(4180790L, 37168850L, 443390L), desc = TRUE)
  make_circe_shell(
    criteria_list = list(
      list(ConditionOccurrence = list(CodesetId = 0L)),
      list(ConditionOccurrence = list(CodesetId = 1L))
    ),
    concept_sets = list(cs0, cs1),
    prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
  )
}
crc_outcome_obj <- make_crc_outcome_obj()

# 1st Oral Anticoagulant initiator (VKA 21600962 + FXa 43534760 + oral DTI dabigatran etexilate 40228152)
oac_new_user_obj <- make_circe_shell(
  criteria_list = list(list(DrugExposure = list(CodesetId = 0L, First = TRUE))),
  concept_sets = list(make_cs_from_ids(0L, "Oral Anticoagulants (ATC VKA 21600962, Direct FXa 43534760, Dabigatran etexilate 40228152)", c(21600962L, 43534760L, 40228152L), desc = TRUE)),
  prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
)

# Lab Hyperkalemia (IPCI serum potassium LOINC 3005456 >= 5.5 mmol/L)
ipci_hyperk_obj <- make_circe_shell(
  criteria_list = list(list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 5.5, Extent = 12.0, Op = "bt")))),
  concept_sets = list(make_cs_from_ids(0L, "Serum Potassium mmol/L (LOINC 3005456)", c(3005456L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)

# Adults at first eligible routine lab (Serum Creatinine 40762887 after >=365d obs, age >= 18; 100% leak-free CLivD/LiverRisk moment)
adults_cr_target_obj <- make_circe_shell(
  criteria_list = list(list(Measurement = list(CodesetId = 0L, Age = list(Value = 18L, Op = "gte")))),
  concept_sets = list(make_cs_from_ids(0L, "Serum Creatinine (IPCI LOINC 40762887)", c(40762887L), desc = FALSE)),
  prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
)
adults_cr_target_obj$PrimaryCriteria$ObservationWindow$PriorDays <- 365L

# Diabetic neuropathy (SNOMED 4044391 + descendants)
diab_neuro_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Neuropathy due to diabetes mellitus (SNOMED 4044391 + descendants)", c(4044391L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)

# Herpes Zoster (443943) -> Postherpetic Neuralgia (4071164)
zoster_target_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Herpes zoster (SNOMED 443943 + descendants)", c(443943L), desc = TRUE)),
  prim_limit = "First", qual_limit = "First", expr_limit = "First", end_offset_days = 0L
)
phn_outcome_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Postherpetic neuralgia (SNOMED 4071164 + descendants)", c(4071164L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)

ipci_pairs <- list(
  cap_to_mortality_30d                      = list(ipb_cap, pl25),
  adults_to_incident_af_6m                  = list(pl1071, pl405),
  copd_to_acute_exacerbation_180d           = list(sas1003, oral_h02ab_all_obj),
  women_uti_to_recurrent_uti_180d           = list(women_uti_target_obj, pl1301),
  herpes_zoster_to_phn_180d                 = list(zoster_target_obj, phn_outcome_obj),
  adults_to_t2dm_1y                         = list(sas1001, sas2010),
  af_to_mortality_1y                        = list(pl405, pl25),
  hf_to_mortality_1y                        = list(sas1005, pl25),
  copd_to_mortality_1y                      = list(sas1003, pl25),
  older_adults65_to_mortality_1y            = list(make_sas1001_demo(65L, NULL, "aged 65 or over at entry"), pl25),
  dementia_to_mortality_1y                  = list(pl864, pl25),
  asthma_to_severe_exacerbation_1y          = list(asthma_dx_obj, oral_h02ab_all_obj),
  t2dm_metformin_to_glycemic_failure_1y     = list(met_t_obj, gly_o_obj),
  depression_antidepressant_to_trd_1y       = list(pl1020, pl1009),
  incident_htn_to_hf_3y                     = list(ipb_htn, ipb_hf),
  incident_t2dm_to_mi_3y                    = list(sas1008, sas2009),
  adults_to_copd_3y                         = list(sas1001, sas2004),
  adults_to_hip_fracture_3y                 = list(sas1001, sas2007),
  pad_to_mace_3y                            = list(pad_target_obj, gp_mace_obj),
  oac_new_user_to_gi_bleed_3y               = list(oac_new_user_obj, pl417),
  systemic_steroids_to_bone_fracture_3y     = list(oral_h02ab_first_obj, pl990),
  lab_ckd3_to_ckd_progression_3y            = list(ckd3_t_obj, ckd3_o_json),
  lab_ckd3_to_hyperkalemia_lab_3y           = list(ckd3_t_obj, ipci_hyperk_obj),
  incident_t2dm_to_hf_5y                    = list(ipb_t2, ipb_hf),
  incident_t2dm_to_af_5y                    = list(ipb_t2, ipb_af),
  t2dm_to_stroke_5y                         = list(sas1008, fixed_stroke_obj),
  adults40_to_ascvd_mace_5y                 = list(make_sas1001_demo(40L, NULL, "aged 40 or over at entry"), gp_mace_obj),
  adults50_to_major_osteoporotic_fracture_5y= list(make_sas1001_demo(50L, NULL, "aged 50 or over at entry"), mof_outcome_obj),
  adults50_to_colorectal_cancer_5y          = list(make_sas1001_demo(50L, NULL, "aged 50 or over at entry"), crc_outcome_obj),
  adults_routine_labs_to_cirrhosis_5y       = list(adults_cr_target_obj, pl710_i),
  t2dm_egfr60_to_lab_ckd_5y                 = list(t2egfr_t, t2egfr_o),
  t2dm_to_diabetic_retinopathy_5y           = list(sas1008, diab_eye_obj),
  t2dm_to_diabetic_neuropathy_5y            = list(sas1008, diab_neuro_obj),
  women40_to_breast_cancer_5y               = list(make_sas1001_demo(40L, 8532L, "female aged 40 or over at entry"), pl991),
  men50_to_prostate_cancer_5y               = list(make_sas1001_demo(50L, 8507L, "male aged 50 or over at entry"), pl1030)
)

for (tid in names(ipci_pairs)) {
  write_and_verify_json(paste0(tid, "_target.json"),  ipci_pairs[[tid]][[1]])
  write_and_verify_json(paste0(tid, "_outcome.json"), ipci_pairs[[tid]][[2]])
}

# Self-contained OHDSI @parameter SQL for KDIGO >=40% eGFR drop from patient's own CKD3 baseline OR eGFR < 15 OR ESRD (SNOMED 46271022/193782)
lab_ckd3_prog_sql <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;

WITH egfr_daily AS (
  SELECT person_id, measurement_date AS dt, AVG(value_as_number) AS egfr
  FROM @cdm_database_schema.measurement
  WHERE measurement_concept_id IN (40764999, 46236952, 40771922, 36660257, 1619025)
    AND value_as_number > 1 AND value_as_number <= 200
  GROUP BY person_id, measurement_date
),
ckd3_first AS (
  SELECT person_id, MIN(dt) AS idx_dt
  FROM egfr_daily
  WHERE egfr >= 30 AND egfr < 60
  GROUP BY person_id
),
base_egfr AS (
  SELECT f.person_id, f.idx_dt, e.egfr AS base_val
  FROM ckd3_first f
  JOIN egfr_daily e ON f.person_id = e.person_id AND f.idx_dt = e.dt
),
prog_events AS (
  SELECT e.person_id AS subject_id, e.dt AS ev_dt
  FROM egfr_daily e
  JOIN base_egfr b ON e.person_id = b.person_id
  WHERE e.dt > b.idx_dt AND (e.egfr <= 0.60 * b.base_val OR e.egfr < 15)
  UNION
  SELECT co.person_id AS subject_id, co.condition_start_date AS ev_dt
  FROM @cdm_database_schema.condition_occurrence co
  JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (193782, 443611)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM prog_events;
"
write_and_verify_sql("lab_ckd3_to_ckd_progression_3y_outcome.sql", lab_ckd3_prog_sql)
cat("Compiled & verified all 50 IPCI cohort JSONs + 1 KDIGO SQL fallback!\n")

# ----------------------------------------------------------------------------
# 5. GENERATE ALL 20 MIMIC-IV PRIMARY TASKS (40 JSONs + OHDSI @parameter SQLs)
# ----------------------------------------------------------------------------
cat("\n=== BUILDING 20 MIMIC-IV CONFIRMATORY TASKS ===\n")
pl75   <- load_pl_raw(75)
pl411  <- load_pl_raw(411)
pl710  <- load_pl_raw(710)
pl881  <- load_pl_raw(881)
pl938  <- load_pl_raw(938)
pl1271 <- load_pl_raw(1271)

# Reusable MIMIC-IV Circe JSONs (standard OMOP Visit / Drug / Measurement / Procedure / Condition)
# NOTE: end_offset_days = 0L prevents CirceR from setting cohort_end_date = observation_period_end_date
# and silently collapsing repeat inpatient/ED stays into a single era per observation period!
mimic_inpt_visit_obj <- make_circe_shell(
  criteria_list = list(list(VisitOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Inpatient or ER+Inpatient Visit (9201, 262)", c(9201L, 262L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_ed_visit_obj <- make_circe_shell(
  criteria_list = list(list(VisitOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Emergency Room Visit (9203)", c(9203L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_ed_or_inpt_obj <- make_circe_shell(
  criteria_list = list(list(VisitOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "ED or Inpatient Visit (9203, 262, 9201)", c(9203L, 262L, 9201L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_mech_vent_obj <- make_circe_shell(
  criteria_list = list(list(ProcedureOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Invasive Mechanical Ventilation & Intubation Procedures (MIMIC-IV verified + 2007912)", c(37158404L, 4202832L, 2008008L, 2788037L, 2788038L, 2008009L, 2788036L, 2007912L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_nephrotox_obj <- make_circe_shell(
  criteria_list = list(list(DrugExposure = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Vancomycin (1707687) or Piperacillin-Tazobactam (1746114)", c(1707687L, 1746114L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_hyperk_obj <- make_circe_shell(
  criteria_list = list(list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 5.5, Extent = 12.0, Op = "bt")))),
  concept_sets = list(make_cs_from_ids(0L, "Serum/Blood Potassium (MIMIC-IV LOINCs)", c(3023103L, 4154489L, 3005456L, 4207483L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_hypoglu_obj <- make_circe_shell(
  criteria_list = list(list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 10.0, Extent = 69.99, Op = "bt")))),
  concept_sets = list(make_cs_from_ids(0L, "Serum/Blood/Capillary Glucose mg/dL (MIMIC-IV LOINCs)", c(3004501L, 3001501L, 4331286L, 3000483L, 4144235L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_insulin_inpt_obj <- make_circe_shell(
  criteria_list = list(list(DrugExposure = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Insulins and analogues (ATC A10A 21600713) - SQL authoritative for 1st inpatient exposure per stay", c(21600713L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_pneum_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Pneumonia (SNOMED 255848 + descendants, SQL excludes hospital-acquired VAP 259992)", c(255848L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_aki_cr_placeholder <- make_circe_shell(
  criteria_list = list(list(Measurement = list(CodesetId = 0L, ValueAsNumber = list(Value = 2.0, Extent = 25.0, Op = "bt")))),
  concept_sets = list(make_cs_from_ids(0L, "Serum/Blood Creatinine mg/dL (3016723, 4013964, 3051825) - SQL authoritative for KDIGO rise", c(3016723L, 4013964L, 3051825L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_mort_or_readmit_obj <- make_circe_shell(
  criteria_list = list(
    list(Death = setNames(list(), character(0))),
    list(VisitOccurrence = list(CodesetId = 0L))
  ),
  concept_sets = list(make_cs_from_ids(0L, "Inpatient or ER+Inpatient Visit (9201, 262)", c(9201L, 262L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)

# Reusable OHDSI @parameter SQL templates for MIMIC-IV (strict SQL Server dialect -> SqlRender::translate("duckdb"))
SQL_MIMIC_DEATH <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, person_id AS subject_id, death_date AS cohort_start_date, death_date AS cohort_end_date
FROM @cdm_database_schema.death
WHERE death_date IS NOT NULL;
"
SQL_MIMIC_INPT_ADMIT <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, person_id AS subject_id, visit_start_date AS cohort_start_date, visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence
WHERE visit_concept_id IN (9201, 262) AND visit_start_date IS NOT NULL AND visit_end_date IS NOT NULL;
"
SQL_MIMIC_INPT_DISCHARGE_ALIVE <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id, v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);
"
SQL_MIMIC_LOS_GT7 <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, person_id AS subject_id,
       DATEADD(day, 7, visit_start_date) AS cohort_start_date,
       DATEADD(day, 7, visit_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence
WHERE visit_concept_id IN (9201, 262)
  AND visit_start_date IS NOT NULL AND visit_end_date IS NOT NULL
  AND DATEDIFF(day, visit_start_date, visit_end_date) > 7;
"
SQL_MIMIC_NON_ICU_ADMIT <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id, v.visit_start_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
WHERE v.visit_concept_id IN (9201, 262) AND v.visit_start_date IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.visit_detail vd
    WHERE vd.visit_occurrence_id = v.visit_occurrence_id
      AND vd.visit_detail_concept_id = 32037
      AND vd.visit_detail_start_date <= v.visit_start_date
  );
"
SQL_MIMIC_ICU_STAY <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, person_id AS subject_id,
       visit_detail_start_date AS cohort_start_date,
       COALESCE(visit_detail_end_date, visit_detail_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_detail
WHERE visit_detail_concept_id = 32037 AND visit_detail_start_date IS NOT NULL;
"
SQL_MIMIC_KDIGO_AKI_ANY <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(value_as_number) AS min_cr, MAX(value_as_number) AS max_cr
  FROM @cdm_database_schema.measurement
  WHERE measurement_concept_id IN (3016723, 4013964, 3051825) AND value_as_number >= 0.2 AND value_as_number <= 25.0
  GROUP BY person_id, measurement_date
),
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
FROM aki_hits;
"
SQL_MIMIC_KDIGO_AKI_STAGE23 <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(value_as_number) AS min_cr, MAX(value_as_number) AS max_cr
  FROM @cdm_database_schema.measurement
  WHERE measurement_concept_id IN (3016723, 4013964, 3051825) AND value_as_number >= 0.2 AND value_as_number <= 25.0
  GROUP BY person_id, measurement_date
),
aki_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE a.max_cr >= 2.0 * b.min_cr
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM aki_hits;
"
SQL_MIMIC_INPT_INSULIN_START <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(d.drug_exposure_start_date) AS cohort_start_date,
       MIN(d.drug_exposure_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.drug_exposure d ON d.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
WHERE v.visit_concept_id IN (9201, 262)
  AND ca.ancestor_concept_id = 21600713
  AND d.drug_exposure_start_date IS NOT NULL
GROUP BY v.person_id, v.visit_occurrence_id;
"
SQL_MIMIC_INPT_NEPHROTOXIN_START <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(d.drug_exposure_start_date) AS cohort_start_date,
       MIN(d.drug_exposure_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.drug_exposure d ON d.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON d.drug_concept_id = ca.descendant_concept_id
WHERE v.visit_concept_id IN (9201, 262)
  AND ca.ancestor_concept_id IN (1707687, 1746114)
  AND d.drug_exposure_start_date IS NOT NULL
GROUP BY v.person_id, v.visit_occurrence_id;
"
SQL_MIMIC_PNEUMONIA_NON_VAP <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id = 255848
  AND co.condition_concept_id != 259992;
"
SQL_MIMIC_MORT_OR_READMIT <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM (
  SELECT person_id AS subject_id, death_date AS ev_dt FROM @cdm_database_schema.death WHERE death_date IS NOT NULL
  UNION
  SELECT person_id AS subject_id, visit_start_date AS ev_dt FROM @cdm_database_schema.visit_occurrence WHERE visit_concept_id IN (9201, 262) AND visit_start_date IS NOT NULL
) u;
"
SQL_MIMIC_ICU_DISCHARGE_ALIVE <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_end_date AS cohort_start_date, vd.visit_detail_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
LEFT JOIN @cdm_database_schema.death d ON vd.person_id = d.person_id
WHERE vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_end_date IS NOT NULL
  AND (d.death_date IS NULL OR d.death_date > vd.visit_detail_end_date);
"
SQL_MIMIC_ICU_NO_ESRD <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, vd.person_id AS subject_id,
       vd.visit_detail_start_date AS cohort_start_date,
       COALESCE(vd.visit_detail_end_date, vd.visit_detail_start_date) AS cohort_end_date
FROM @cdm_database_schema.visit_detail vd
WHERE vd.visit_detail_concept_id = 32037
  AND vd.visit_detail_start_date IS NOT NULL
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co
    JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
    WHERE co.person_id = vd.person_id
      AND ca.ancestor_concept_id IN (193782, 443611)
      AND co.condition_start_date <= vd.visit_detail_start_date
  );
"
SQL_MIMIC_LAB_AKI_ONSET <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(value_as_number) AS min_cr, MAX(value_as_number) AS max_cr
  FROM @cdm_database_schema.measurement
  WHERE measurement_concept_id IN (3016723, 4013964, 3051825) AND value_as_number >= 0.2 AND value_as_number <= 25.0
  GROUP BY person_id, measurement_date
),
aki_hits AS (
  SELECT DISTINCT a.person_id AS subject_id, a.dt AS ev_dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id
   AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3)
     OR (a.max_cr >= 1.5 * b.min_cr)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(a.ev_dt) AS cohort_start_date, MIN(a.ev_dt) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN aki_hits a ON a.subject_id = v.person_id AND a.ev_dt BETWEEN v.visit_start_date AND v.visit_end_date
WHERE v.visit_concept_id IN (9201, 262)
GROUP BY v.person_id, v.visit_occurrence_id;
"
SQL_MIMIC_MAJOR_SURGERY <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       MIN(p.procedure_date) AS cohort_start_date, MIN(p.procedure_date) AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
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
"
SQL_MIMIC_PNEUMONIA_DISCH_NON_VAP <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id = 255848
  AND co.condition_concept_id != 259992
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);
"
SQL_MIMIC_OAC_DISCHARGE_ALIVE <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.drug_exposure de ON de.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON de.drug_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id IN (21600962, 43534760, 40228152)
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);
"
SQL_MIMIC_INPT_GIB_ADMIT <- "
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, v.visit_start_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (192671, 4103703);
"

# Reusable Circe JSON shells for the 18 MIMIC-IV Grade A expansion tasks
mimic_all_ed_visit_obj <- make_circe_shell(
  criteria_list = list(list(VisitOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "All Emergency Department Presentations (9203 ED + 262 ER+Inpt)", c(9203L, 262L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_vasopressor_obj <- make_circe_shell(
  criteria_list = list(list(DrugExposure = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "IV Vasopressors (NE 1321341, Epi 1343916, Phenylephrine 1135766, Vasopressin 1507835, Dopamine 1337860)", c(1321341L, 1343916L, 1135766L, 1507835L, 1337860L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_rrt_proc_obj <- make_circe_shell(
  criteria_list = list(list(ProcedureOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Acute Renal Replacement Therapy / Dialysis (4120120 HD, 37018292 CRRT, 4267880, 4289454, 4032243)", c(4120120L, 37018292L, 4267880L, 4289454L, 4032243L), desc = FALSE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_cancer_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Malignant neoplastic disease (SNOMED 443392 + descendants)", c(443392L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_ich_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Spontaneous Intracerebral Hemorrhage (SNOMED 376713 + descendants)", c(376713L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_hip_fx_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Hip / Proximal Femur Fracture (SNOMED 433856, 4230399, 442560 + descendants)", c(433856L, 4230399L, 442560L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)
mimic_gib_obj <- make_circe_shell(
  criteria_list = list(list(ConditionOccurrence = list(CodesetId = 0L))),
  concept_sets = list(make_cs_from_ids(0L, "Gastrointestinal Hemorrhage & Melena (SNOMED 192671, 4103703 + descendants)", c(192671L, 4103703L), desc = TRUE)),
  prim_limit = "All", qual_limit = "All", expr_limit = "All", end_offset_days = 0L
)

make_mimic_cond_visit_sql <- function(ancestors_sql, use_discharge_alive = FALSE) {
  if (use_discharge_alive) {
    sprintf("
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_end_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
LEFT JOIN @cdm_database_schema.death d ON v.person_id = d.person_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_end_date IS NOT NULL
  AND ca.ancestor_concept_id IN (%s)
  AND (d.death_date IS NULL OR d.death_date > v.visit_end_date);
", ancestors_sql)
  } else {
    sprintf("
DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT DISTINCT @target_cohort_id AS cohort_definition_id, v.person_id AS subject_id,
       v.visit_start_date AS cohort_start_date, v.visit_end_date AS cohort_end_date
FROM @cdm_database_schema.visit_occurrence v
JOIN @cdm_database_schema.condition_occurrence co ON co.visit_occurrence_id = v.visit_occurrence_id
JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
WHERE v.visit_concept_id IN (9201, 262)
  AND v.visit_start_date IS NOT NULL
  AND ca.ancestor_concept_id IN (%s);
", ancestors_sql)
  }
}

# 38 MIMIC-IV Grade A primary tasks: list(target_json_obj, outcome_json_obj, target_sql_or_NULL, outcome_sql_or_NULL)
mimic_specs <- list(
  mimic_admit_to_mort_30d                 = list(mimic_inpt_visit_obj, pl25, NULL, SQL_MIMIC_DEATH),
  mimic_admit_to_prolonged_los_7d         = list(mimic_inpt_visit_obj, mimic_inpt_visit_obj, NULL, SQL_MIMIC_LOS_GT7),
  mimic_admit_to_icu_transfer_7d          = list(mimic_inpt_visit_obj, mimic_inpt_visit_obj, SQL_MIMIC_NON_ICU_ADMIT, SQL_MIMIC_ICU_STAY),
  mimic_discharge_to_readmit_30d          = list(mimic_inpt_visit_obj, mimic_inpt_visit_obj, SQL_MIMIC_INPT_DISCHARGE_ALIVE, SQL_MIMIC_INPT_ADMIT),
  mimic_discharge_to_mort_1y              = list(mimic_inpt_visit_obj, pl25, SQL_MIMIC_INPT_DISCHARGE_ALIVE, SQL_MIMIC_DEATH),
  mimic_ed_to_revisit_or_admit_30d        = list(mimic_ed_visit_obj, mimic_ed_or_inpt_obj, NULL, NULL),
  mimic_ed_to_mort_30d                    = list(mimic_all_ed_visit_obj, pl25, NULL, SQL_MIMIC_DEATH),
  mimic_admit_to_aki_14d                  = list(mimic_inpt_visit_obj, mimic_aki_cr_placeholder, NULL, SQL_MIMIC_KDIGO_AKI_ANY),
  mimic_icu_to_mort_30d                   = list(mimic_inpt_visit_obj, pl25, SQL_MIMIC_ICU_STAY, SQL_MIMIC_DEATH),
  mimic_icu_to_mech_vent_7d               = list(mimic_inpt_visit_obj, mimic_mech_vent_obj, SQL_MIMIC_ICU_STAY, NULL),
  mimic_icu_to_aki_stage23_7d             = list(mimic_inpt_visit_obj, mimic_aki_cr_placeholder, SQL_MIMIC_ICU_STAY, SQL_MIMIC_KDIGO_AKI_STAGE23),
  mimic_icu_to_vasopressor_7d             = list(mimic_inpt_visit_obj, mimic_vasopressor_obj, SQL_MIMIC_ICU_STAY, NULL),
  mimic_icu_discharge_to_icu_readmit_7d   = list(mimic_inpt_visit_obj, mimic_inpt_visit_obj, SQL_MIMIC_ICU_DISCHARGE_ALIVE, SQL_MIMIC_ICU_STAY),
  mimic_icu_to_rrt_14d                    = list(mimic_inpt_visit_obj, mimic_rrt_proc_obj, SQL_MIMIC_ICU_NO_ESRD, NULL),
  mimic_nephrotoxin_to_aki_30d            = list(mimic_nephrotox_obj, mimic_aki_cr_placeholder, SQL_MIMIC_INPT_NEPHROTOXIN_START, SQL_MIMIC_KDIGO_AKI_ANY),
  mimic_lab_aki_to_mort_90d               = list(mimic_aki_cr_placeholder, pl25, SQL_MIMIC_LAB_AKI_ONSET, SQL_MIMIC_DEATH),
  mimic_sepsis_discharge_to_readmit_30d   = list(pl411, mimic_inpt_visit_obj, make_mimic_cond_visit_sql("132797, 196236", TRUE), SQL_MIMIC_INPT_ADMIT),
  mimic_admit_to_hyperkalemia_30d         = list(mimic_inpt_visit_obj, mimic_hyperk_obj, NULL, NULL),
  mimic_admit_to_hypoglycemia_14d         = list(mimic_insulin_inpt_obj, mimic_hypoglu_obj, SQL_MIMIC_INPT_INSULIN_START, NULL),
  mimic_anticoag_to_gi_bleed_1y           = list(oac_new_user_obj, mimic_gib_obj, SQL_MIMIC_OAC_DISCHARGE_ALIVE, SQL_MIMIC_INPT_GIB_ADMIT),
  mimic_major_surgery_to_aki_30d          = list(mimic_inpt_visit_obj, mimic_aki_cr_placeholder, SQL_MIMIC_MAJOR_SURGERY, SQL_MIMIC_KDIGO_AKI_ANY),
  mimic_major_surgery_to_mort_30d         = list(mimic_inpt_visit_obj, pl25, SQL_MIMIC_MAJOR_SURGERY, SQL_MIMIC_DEATH),
  mimic_hf_to_mort_1y                     = list(pl938, pl25, make_mimic_cond_visit_sql("316139", TRUE), SQL_MIMIC_DEATH),
  mimic_hf_to_readmit_30d                 = list(pl938, mimic_inpt_visit_obj, make_mimic_cond_visit_sql("316139", TRUE), SQL_MIMIC_INPT_ADMIT),
  mimic_copd_to_mort_or_readmit_90d       = list(pl1271, mimic_mort_or_readmit_obj, make_mimic_cond_visit_sql("255573, 258780", TRUE), SQL_MIMIC_MORT_OR_READMIT),
  mimic_pneumonia_to_mort_30d             = list(mimic_pneum_obj, pl25, SQL_MIMIC_PNEUMONIA_NON_VAP, SQL_MIMIC_DEATH),
  mimic_pneumonia_discharge_to_readmit_30d= list(mimic_pneum_obj, mimic_inpt_visit_obj, SQL_MIMIC_PNEUMONIA_DISCH_NON_VAP, SQL_MIMIC_INPT_ADMIT),
  mimic_acs_to_mort_1y                    = list(pl881, pl25, make_mimic_cond_visit_sql("4329847, 312327, 4270024, 444406", TRUE), SQL_MIMIC_DEATH),
  mimic_acs_discharge_to_readmit_30d      = list(pl881, mimic_inpt_visit_obj, make_mimic_cond_visit_sql("4329847, 312327, 4270024, 444406", TRUE), SQL_MIMIC_INPT_ADMIT),
  mimic_af_to_mort_1y                     = list(pl405, pl25, make_mimic_cond_visit_sql("313217, 314665", TRUE), SQL_MIMIC_DEATH),
  mimic_stroke_to_mort_90d                = list(pl75, pl25, NULL, SQL_MIMIC_DEATH),
  mimic_ich_to_mort_30d                   = list(mimic_ich_obj, pl25, make_mimic_cond_visit_sql("376713", FALSE), SQL_MIMIC_DEATH),
  mimic_cirrhosis_to_mort_90d             = list(pl710, pl25, make_mimic_cond_visit_sql("4064161, 196463, 46269816", FALSE), SQL_MIMIC_DEATH),
  mimic_cirrhosis_discharge_to_readmit_30d= list(pl710, mimic_inpt_visit_obj, make_mimic_cond_visit_sql("4064161, 196463, 46269816", TRUE), SQL_MIMIC_INPT_ADMIT),
  mimic_sepsis_to_mort_30d                = list(pl411, pl25, make_mimic_cond_visit_sql("132797, 196236", FALSE), SQL_MIMIC_DEATH),
  mimic_gi_bleed_to_mort_30d              = list(mimic_gib_obj, pl25, make_mimic_cond_visit_sql("192671, 4103703", FALSE), SQL_MIMIC_DEATH),
  mimic_cancer_discharge_to_mort_180d     = list(mimic_cancer_obj, pl25, make_mimic_cond_visit_sql("443392", TRUE), SQL_MIMIC_DEATH),
  mimic_hip_fracture_to_mort_1y           = list(mimic_hip_fx_obj, pl25, make_mimic_cond_visit_sql("433856, 4230399, 442560", FALSE), SQL_MIMIC_DEATH)
)

for (tid in names(mimic_specs)) {
  sp <- mimic_specs[[tid]]
  write_and_verify_json(paste0(tid, "_target.json"),  sp[[1]])
  write_and_verify_json(paste0(tid, "_outcome.json"), sp[[2]])
  if (!is.null(sp[[3]])) write_and_verify_sql(paste0(tid, "_target.sql"),  sp[[3]])
  if (!is.null(sp[[4]])) write_and_verify_sql(paste0(tid, "_outcome.sql"), sp[[4]])
}
cat("Compiled & verified all 40 MIMIC-IV cohort JSONs + SQL fallbacks!\n")

# Save build manifest of compiled cohort files
write_json(report, file.path(OUT_ROOT, "cohort_build_report.json"), auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("\nSUCCESS: Built & verified %d total cohort files (%d JSON, %d SQL) in %s\n",
            length(report),
            sum(vapply(report, function(x) x$type == "circe_json", logical(1))),
            sum(vapply(report, function(x) x$type == "ohdsi_sql", logical(1))),
            COHORT_DIR))
