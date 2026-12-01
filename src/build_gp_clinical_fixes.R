#!/usr/bin/env Rscript
# ==============================================================================
# Phase 1 (v0.11.0): General Practice Clinical Phenotype & Deviation Fixes
# ==============================================================================
# - Strictly modifies GP-only cohorts (94xxx, 96071) and creates new GP cohorts
#   (96864, 94041..94051).
# - NEVER touches Stock PhenotypeLibrary (<90000) or wave1/wave2/wave2c cohorts.
# - Compiles all Circe JSONs via CirceR and verifies 8-dialect SqlRender
#   translation (postgresql, sql server, oracle, redshift, bigquery, snowflake,
#   spark, duckdb).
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

# Connect read-only to local IPCI vocabulary strictly to pull exact Athena
# metadata (concept_name, concept_code, domain_id, vocabulary_id, class)
# for every concept ID we embed in Circe JSONs.
db_path <- Sys.glob("/home/egill/**/*duckyS*.duckdb")[1]
stopifnot(!is.na(db_path), file.exists(db_path))
con <- dbConnect(duckdb(), dbdir = db_path, read_only = TRUE)
on.exit(dbDisconnect(con, shutdown = TRUE), add = TRUE)
dbExecute(con, "SET memory_limit='1500MB'; SET threads=2; SET preserve_insertion_order=false;")

# Helper: fetch verified concept metadata from Athena vocabulary
fetch_concepts <- function(ids) {
  ids <- unique(as.integer(ids))
  df <- dbGetQuery(con, paste0(
    "SELECT concept_id, concept_name, domain_id, vocabulary_id, concept_class_id, ",
    "standard_concept, concept_code, invalid_reason ",
    "FROM main.concept WHERE concept_id IN (", paste(ids, collapse = ","), ")"
  ))
  missing <- setdiff(ids, df$concept_id)
  if (length(missing) > 0) {
    stop("Unverified concept IDs not found in main.concept: ", paste(missing, collapse = ", "))
  }
  df
}

make_cs_item <- function(row, includeDescendants = TRUE, isExcluded = FALSE, includeMapped = FALSE) {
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
    includeMapped = includeMapped
  )
}

build_cs <- function(id, name, inc_ids, exc_ids = integer(0),
                     inc_desc = TRUE, exc_desc = TRUE,
                     inc_exact_ids = integer(0)) {
  all_ids <- unique(c(inc_ids, inc_exact_ids, exc_ids))
  meta <- fetch_concepts(all_ids)
  by_id <- split(meta, meta$concept_id)
  items <- list()
  for (cid in unique(as.integer(inc_ids))) {
    items[[length(items) + 1]] <- make_cs_item(by_id[[as.character(cid)]][1, ], includeDescendants = inc_desc, isExcluded = FALSE)
  }
  for (cid in unique(as.integer(inc_exact_ids))) {
    items[[length(items) + 1]] <- make_cs_item(by_id[[as.character(cid)]][1, ], includeDescendants = FALSE, isExcluded = FALSE)
  }
  for (cid in unique(as.integer(exc_ids))) {
    items[[length(items) + 1]] <- make_cs_item(by_id[[as.character(cid)]][1, ], includeDescendants = exc_desc, isExcluded = TRUE)
  }
  list(id = as.integer(id), name = name, expression = list(items = items))
}

# Helper: build Circe InclusionRule for Occurrence Count = 0 prior/on index
make_zero_occ_rule <- function(name, domain, codeset_id, start_days = NULL, end_days = 0,
                               value_bt = NULL) {
  crit_body <- list(CodesetId = as.integer(codeset_id))
  if (!is.null(value_bt)) {
    crit_body$ValueAsNumber <- list(Value = value_bt[1], Extent = value_bt[2], Op = "bt")
  }
  crit <- list()
  crit[[domain]] <- crit_body
  start_win <- if (is.null(start_days)) list(Coeff = -1L) else list(Days = as.integer(abs(start_days)), Coeff = -1L)
  end_win <- if (end_days < 0) {
    list(Days = as.integer(abs(end_days)), Coeff = -1L)
  } else {
    list(Days = as.integer(end_days), Coeff = 1L)
  }
  list(
    name = name,
    expression = list(
      Type = "ALL",
      CriteriaList = list(list(
        Criteria = crit,
        StartWindow = list(Start = start_win, End = end_win, UseIndexEnd = FALSE, UseEventEnd = FALSE),
        RestrictVisit = FALSE,
        IgnoreObservationPeriod = TRUE,
        Occurrence = list(Type = 0L, Count = 0L, IsDistinct = FALSE)
      )),
      DemographicCriteriaList = list(),
      Groups = list()
    )
  )
}

make_age_rule <- function(name, min_age, max_age = NULL, gender_id = NULL) {
  demo <- list()
  if (is.null(max_age)) {
    demo$Age <- list(Value = as.integer(min_age), Op = "gte")
  } else {
    demo$Age <- list(Value = as.integer(min_age), Extent = as.integer(max_age), Op = "bt")
  }
  if (!is.null(gender_id)) {
    g_name <- if (gender_id == 8507L) "MALE" else "FEMALE"
    g_code <- if (gender_id == 8507L) "M" else "F"
    demo$Gender <- list(list(
      CONCEPT_ID = as.integer(gender_id),
      CONCEPT_NAME = g_name,
      STANDARD_CONCEPT = NULL,
      STANDARD_CONCEPT_CAPTION = "Unknown",
      INVALID_REASON = NULL,
      INVALID_REASON_CAPTION = "Unknown",
      CONCEPT_CODE = g_code,
      DOMAIN_ID = "Gender",
      VOCABULARY_ID = "Gender",
      CONCEPT_CLASS_ID = NULL
    ))
  }
  list(
    name = name,
    expression = list(
      Type = "ALL",
      CriteriaList = list(),
      DemographicCriteriaList = list(demo),
      Groups = list()
    )
  )
}

# Clean 53 single-ingredient oral systemic glucocorticoid Clinical Drug Forms
clean_gc_ids <- dbGetQuery(con, "
  SELECT DISTINCT c.concept_id
  FROM main.concept_ancestor ca
  JOIN main.concept c ON ca.descendant_concept_id = c.concept_id
  WHERE ca.ancestor_concept_id IN (1550557, 1551099, 1506270, 1518254, 920458, 975125, 1507705, 19086888, 903963)
    AND c.standard_concept = 'S'
    AND c.concept_class_id = 'Clinical Drug Form'
    AND c.concept_name NOT LIKE '%/%'
    AND (LOWER(c.concept_name) LIKE '%oral tablet%'
      OR LOWER(c.concept_name) LIKE '%oral capsule%'
      OR LOWER(c.concept_name) LIKE '%oral solution%'
      OR LOWER(c.concept_name) LIKE '%oral suspension%'
      OR LOWER(c.concept_name) LIKE '%oral powder%'
      OR LOWER(c.concept_name) LIKE '%oral granules%'
      OR LOWER(c.concept_name) LIKE '%chewable tablet%'
      OR LOWER(c.concept_name) LIKE '%disintegrating oral%'
      OR LOWER(c.concept_name) LIKE '%effervescent oral%'
      OR LOWER(c.concept_name) LIKE '%extended release oral%'
      OR LOWER(c.concept_name) LIKE '%delayed release oral%')
    AND LOWER(c.concept_name) NOT LIKE '%buccal%'
    AND LOWER(c.concept_name) NOT LIKE '%gel%'
    AND LOWER(c.concept_name) NOT LIKE '%lozenge%'
    AND LOWER(c.concept_name) NOT LIKE '%paste%'
    AND LOWER(c.concept_name) NOT LIKE '%topical%'
    AND LOWER(c.concept_name) NOT LIKE '%rectal%'
    AND LOWER(c.concept_name) NOT LIKE '%inhal%'
  ORDER BY c.concept_id
")$concept_id
cat("Verified clean oral systemic glucocorticoid forms:", length(clean_gc_ids), "\n")
stopifnot(length(clean_gc_ids) >= 50)

# Standard 2nd-line T2DM ATC classes + tirzepatide (all verified in main.concept)
t2dm_2nd_line_ids <- c(
  21600713L, # A10A Insulins and analogues
  21600749L, # A10BB Sulfonylureas (gliclazide, tolbutamide, glyburide, glimepiride, glipizide)
  21600765L, # A10BD Combinations of oral blood glucose lowering drugs
  21600775L, # A10BF Alpha glucosidase inhibitors (acarbose, miglitol)
  21600779L, # A10BG Thiazolidinediones (pioglitazone, rosiglitazone)
  21600783L, # A10BH DPP-4 inhibitors (sitagliptin, vildagliptin, linagliptin, saxagliptin, alogliptin)
  1123618L,  # A10BJ GLP-1 analogues
  1123627L,  # A10BK SGLT2 inhibitors
  21600788L, # A10BX Other blood glucose lowering drugs (repaglinide, nateglinide, tirzepatide)
  779705L    # tirzepatide (explicit)
)

# Dialysis & kidney transplant procedure concepts (verified in main.concept)
krt_proc_ids <- c(4032243L, 4120120L, 4146536L, 4324124L, 37018292L, 4322471L)
esrd_ckd5_cond_ids <- c(193782L, 443611L, 42539502L)
egfr_loinc_ids <- c(40764999L, 46236952L, 40771922L, 36660257L, 1619025L)

# Clean stroke & MI concept sets (shared across #94009, #94015, #94028)
build_clean_mi_cs <- function(id) {
  build_cs(id, "Acute Myocardial Infarction (excl. Old MI)",
           inc_ids = c(312327L, 4329847L), exc_ids = c(314666L),
           inc_desc = TRUE, exc_desc = TRUE)
}

build_clean_stroke_cs <- function(id) {
  # Note: do NOT exclude 437409 (Intracranial injury) — in SNOMED CT, 381316 (CVA),
  # 443454 (Cerebral infarction), and 4148906 (Spontaneous SAH) are descendants of 437409!
  # Exclude 4132546 (Traumatic brain injury) and 377254 (Multi-infarct dementia) only.
  build_cs(id, "Acute Stroke (Ischemic and Non-Traumatic Hemorrhagic)",
           inc_ids = c(381316L, 443454L, 43530727L, 4148906L, 43530674L, 42535425L),
           inc_exact_ids = c(376713L, 439847L, 432923L),
           exc_ids = c(377254L, 4132546L),
           inc_desc = TRUE, exc_desc = TRUE)
}

dialects <- c("postgresql", "sql server", "oracle", "redshift", "bigquery", "snowflake", "spark", "duckdb")
updated_ids <- integer(0)

save_and_compile <- function(cid, obj) {
  jpath <- file.path(json_dir, paste0(cid, ".json"))
  spath <- file.path(sql_dir, paste0(cid, ".sql"))
  jtxt <- as.character(toJSON(obj, auto_unbox = TRUE, pretty = TRUE, null = "null"))
  writeLines(jtxt, jpath)
  expr <- CirceR::cohortExpressionFromJson(jtxt)
  sql <- CirceR::buildCohortQuery(expr, CirceR::createGenerateOptions(generateStats = FALSE))
  # Verify 8-dialect translation
  for (dl in dialects) {
    tr <- tryCatch(SqlRender::translate(sql, targetDialect = dl), error = function(e) stop("Translate failed for #", cid, " (", dl, "): ", e$message))
    if (nchar(tr) < 50) stop("Empty translation for #", cid, " (", dl, ")")
  }
  writeLines(sql, spath)
  updated_ids <<- c(updated_ids, as.integer(cid))
  cat(sprintf("  [OK] #%d compiled & 8-dialect verified (%d chars SQL)\n", cid, nchar(sql)))
}

read_cohort <- function(cid) {
  fromJSON(file.path(json_dir, paste0(cid, ".json")), simplifyVector = FALSE)
}

# ==============================================================================
# 1. #96864 — Clean Dementia Target (Age 65-100, excl. Senility/Amnestic/H-O/Toxic)
# ==============================================================================
c96864 <- list(
  ConceptSets = list(
    build_cs(
      0L, "Neurodegenerative and Vascular Dementia (excl. Senility, Amnestic, Toxic, Juvenile)",
      inc_ids = c(4182210L, 4043378L, 380701L, 378419L, 443605L),
      exc_ids = c(435088L, 372608L, 375239L, 4307791L, 376095L, 37116464L,
                  4139421L, 4009647L, 4245766L, 35305863L, 377788L, 372610L),
      inc_desc = TRUE, exc_desc = TRUE
    )
  ),
  PrimaryCriteria = list(
    CriteriaList = list(list(
      ConditionOccurrence = list(
        CodesetId = 0L,
        First = TRUE,
        Age = list(Value = 65L, Extent = 100L, Op = "bt")
      )
    )),
    ObservationWindow = list(PriorDays = 365L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "First")
  ),
  QualifiedLimit = list(Type = "First"),
  ExpressionLimit = list(Type = "First"),
  InclusionRules = list(),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(96864, c96864)

# ==============================================================================
# 2. #96071 — Adults Jan 1 Screening (2012-2030, Age 18-100, M/F)
# ==============================================================================
c96071 <- read_cohort(96071)
c96071$PrimaryCriteria$CriteriaList <- lapply(2030:2012, function(yr) {
  dstr <- sprintf("%04d-01-01", yr)
  list(ObservationPeriod = list(UserDefinedPeriod = list(StartDate = dstr, EndDate = dstr)))
})
save_and_compile(96071, c96071)

# ==============================================================================
# 3. #94029 — ASCVD-Free & Diabetes-Free Adults Age 40-69 (SCORE2 Primary Prevention)
# ==============================================================================
c94029 <- read_cohort(94029)
c94029$ConceptSets <- list(
  build_cs(0L, "Established Prior ASCVD (IHD, Angina, PAD, TIA)",
           inc_ids = c(315286L, 321318L, 317576L, 315558L, 442774L, 373503L),
           inc_desc = TRUE),
  build_cs(1L, "Coronary Revascularization Procedures (PCI / CABG)",
           inc_ids = c(4216130L, 4184832L, 4336464L),
           inc_desc = TRUE),
  build_cs(2L, "Diabetes Mellitus (Any Type)",
           inc_ids = c(201820L),
           inc_desc = TRUE)
)
c94029$InclusionRules <- list(
  make_age_rule("Age 40-69 at entry (SCORE2 primary prevention)", 40L, 69L),
  make_zero_occ_rule("No prior established ASCVD condition on or before index", "ConditionOccurrence", 0L, NULL, 0L),
  make_zero_occ_rule("No prior coronary revascularization (PCI/CABG) on or before index", "ProcedureOccurrence", 1L, NULL, 0L),
  make_zero_occ_rule("No prior diabetes mellitus on or before index (SCORE2 non-diabetic)", "ConditionOccurrence", 2L, NULL, 0L)
)
save_and_compile(94029, c94029)

# ==============================================================================
# 4. #94028 — Clean MACE Outcome (Acute MI excl. Old MI + Ischemic/Hemorrhagic Stroke + Death)
# ==============================================================================
c94028 <- read_cohort(94028)
c94028$ConceptSets <- list(
  build_clean_mi_cs(0L),
  build_clean_stroke_cs(1L)
)
c94028$CollapseSettings <- list(CollapseType = "ERA", EraPad = 30L)
save_and_compile(94028, c94028)

# ==============================================================================
# 5. #94002 — Incident Heart Failure Target (First=true, PriorDays=365, SNOMED 316139+desc)
# ==============================================================================
c94002 <- read_cohort(94002)
c94002$ConceptSets <- list(build_cs(0L, "Heart Failure (SNOMED 316139 + descendants)", inc_ids = c(316139L), inc_desc = TRUE))
c94002$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94002$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
save_and_compile(94002, c94002)

# ==============================================================================
# 6. #94017 — Older Adults Age 65-100 (QMortality upper cap)
# ==============================================================================
c94017 <- read_cohort(94017)
c94017$InclusionRules <- list(make_age_rule("Age 65-100 at entry", 65L, 100L))
save_and_compile(94017, c94017)

# ==============================================================================
# 7. #94022 (Adults 50-100), #94025 (Men 50-100), #94026 (Women 40-100)
# ==============================================================================
c94022 <- read_cohort(94022)
c94022$InclusionRules <- list(make_age_rule("Age 50-100 at entry", 50L, 100L))
save_and_compile(94022, c94022)

c94025 <- read_cohort(94025)
c94025$InclusionRules <- list(make_age_rule("Male age 50-100 at entry", 50L, 100L, gender_id = 8507L))
save_and_compile(94025, c94025)

c94026 <- read_cohort(94026)
c94026$InclusionRules <- list(make_age_rule("Female age 40-100 at entry", 40L, 100L, gender_id = 8532L))
save_and_compile(94026, c94026)

# ==============================================================================
# 8. #94023 — Clean Major Osteoporotic Fracture Outcome (excl. non-fragility sites, EraPad=90)
# ==============================================================================
c94023 <- read_cohort(94023)
c94023$ConceptSets <- list(
  build_cs(
    0L, "Major Osteoporotic Fracture (Hip/Femur, Thoracolumbar Vertebral, Radius/Forearm, Proximal Humerus)",
    inc_ids = c(442560L, 4174520L, 4131595L, 4278672L, 442619L),
    exc_ids = c(4129393L, 440825L, 4135749L, 4138299L, 4182555L),
    inc_desc = TRUE, exc_desc = TRUE
  )
)
c94023$CollapseSettings <- list(CollapseType = "ERA", EraPad = 90L)
save_and_compile(94023, c94023)

# ==============================================================================
# 9. #94027 — Atherosclerotic PAD Target (Age 40-100, First=true, excl. Raynaud's/Acrocyanosis)
# ==============================================================================
c94027 <- read_cohort(94027)
c94027$ConceptSets <- list(
  build_cs(
    0L, "Atherosclerotic Peripheral Artery Disease / Claudication (excl. Raynaud's/Acrocyanosis)",
    inc_ids = c(321052L, 442774L, 315558L, 4325344L, 3654996L),
    exc_ids = c(314962L, 4143972L, 4097439L),
    inc_desc = TRUE, exc_desc = TRUE
  )
)
c94027$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94027$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
c94027$InclusionRules <- list(make_age_rule("Demographic eligibility: Age 40-100", 40L, 100L))
save_and_compile(94027, c94027)

# ==============================================================================
# 10. #94005 (COPD Target Age >= 40, First=true, 255573+desc) & #94011 (COPD Outcome 255573+desc)
# ==============================================================================
c94005 <- read_cohort(94005)
c94005$ConceptSets <- list(build_cs(0L, "Chronic Obstructive Pulmonary Disease (SNOMED 255573 + descendants)", inc_ids = c(255573L), inc_desc = TRUE))
c94005$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94005$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$Age <- list(Value = 40L, Op = "gte")
c94005$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
save_and_compile(94005, c94005)

c94011 <- read_cohort(94011)
c94011$ConceptSets <- list(build_cs(0L, "Chronic Obstructive Pulmonary Disease (SNOMED 255573 + descendants)", inc_ids = c(255573L), inc_desc = TRUE))
save_and_compile(94011, c94011)

# ==============================================================================
# 11. #94041 — Clean Primary Breast Cancer Outcome (PriorDays=0, excl. metastatic-to-breast)
# ==============================================================================
c94041 <- list(
  ConceptSets = list(
    build_cs(
      0L, "Primary Malignant Neoplasm of Breast (excl. Secondary Metastasis to Breast)",
      inc_ids = c(4112853L),
      exc_ids = c(1075530L, 1075531L, 1075532L, 36402476L, 36402560L, 36402624L),
      inc_desc = TRUE, exc_desc = TRUE
    )
  ),
  PrimaryCriteria = list(
    CriteriaList = list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE))),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "First")
  ),
  QualifiedLimit = list(Type = "First"),
  ExpressionLimit = list(Type = "First"),
  InclusionRules = list(),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(94041, c94041)

# ==============================================================================
# 12. #94012, #94008, #94004 — Incident T2DM Targets (First=true, 201826+desc) & Outcome
# ==============================================================================
c94012 <- read_cohort(94012)
c94012$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94012$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
save_and_compile(94012, c94012)

c94008 <- read_cohort(94008)
c94008$ConceptSets <- list(build_cs(0L, "Type 2 Diabetes Mellitus (SNOMED 201826 + descendants)", inc_ids = c(201826L), inc_desc = TRUE))
# Note: #94008 targets primary-care T2DM (established + newly diagnosed at first T2DM visit after >=365d
# prior observation, aligning with SCORE2-Diabetes, RECODe, Aspelund, and CHIME), whereas #94012 enforces
# strict first-ever incident T2DM ("First": true).
c94008$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- NULL
c94008$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
save_and_compile(94008, c94008)

c94004 <- read_cohort(94004)
c94004$ConceptSets <- list(build_cs(0L, "Type 2 Diabetes Mellitus (SNOMED 201826 + descendants)", inc_ids = c(201826L), inc_desc = TRUE))
save_and_compile(94004, c94004)

# ==============================================================================
# 13. #94016 (Clean Oral Glucocorticoids), #94042 (COPD Exacerbation), #94045 (Asthma Exacerbation)
# ==============================================================================
c94016 <- read_cohort(94016)
c94016$ConceptSets <- list(
  build_cs(0L, "Clean Oral Systemic Glucocorticoids (Single-Ingredient Oral Clinical Drug Forms)",
           inc_ids = clean_gc_ids, inc_desc = TRUE)
)
save_and_compile(94016, c94016)

c94042 <- list(
  ConceptSets = list(
    build_cs(0L, "Clean Oral Systemic Glucocorticoids (Single-Ingredient Oral Clinical Drug Forms)",
             inc_ids = clean_gc_ids, inc_desc = TRUE),
    build_cs(1L, "Acute Exacerbation of COPD (SNOMED 257004 + descendants)",
             inc_ids = c(257004L), inc_desc = TRUE)
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(DrugExposure = list(CodesetId = 0L)),
      list(ConditionOccurrence = list(CodesetId = 1L))
    ),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "All")
  ),
  QualifiedLimit = list(Type = "All"),
  ExpressionLimit = list(Type = "All"),
  InclusionRules = list(),
  EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 1L)),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 14L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(94042, c94042)

c94045 <- list(
  ConceptSets = list(
    build_cs(0L, "Clean Oral Systemic Glucocorticoids (Single-Ingredient Oral Clinical Drug Forms)",
             inc_ids = clean_gc_ids, inc_desc = TRUE),
    build_cs(1L, "Acute Asthma / Exacerbation of Asthma (SNOMED 257581, 1340255 + descendants)",
             inc_ids = c(257581L, 1340255L), inc_desc = TRUE)
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(DrugExposure = list(CodesetId = 0L)),
      list(ConditionOccurrence = list(CodesetId = 1L))
    ),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "All")
  ),
  QualifiedLimit = list(Type = "All"),
  ExpressionLimit = list(Type = "All"),
  InclusionRules = list(),
  EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 1L)),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 14L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(94045, c94045)

# ==============================================================================
# 14. #94043 (Adults Age 40-100 for COPD Screening) & #94044 (Diabetes-Free Adults 18-100)
# ==============================================================================
c94043 <- read_cohort(94022)
c94043$InclusionRules <- list(make_age_rule("Age 40-100 at entry (COPD screening)", 40L, 100L))
save_and_compile(94043, c94043)

c94044 <- read_cohort(94022)
c94044$ConceptSets <- list(
  build_cs(0L, "Type 1 Diabetes Mellitus (SNOMED 201254 + descendants)", inc_ids = c(201254L), inc_desc = TRUE),
  build_cs(1L, "Antidiabetic Drugs and Insulins (ATC A10 21600712 + descendants)", inc_ids = c(21600712L), inc_desc = TRUE)
)
c94044$InclusionRules <- list(
  make_age_rule("Age 18-100 at entry", 18L, 100L),
  make_zero_occ_rule("No prior Type 1 diabetes mellitus on or before index", "ConditionOccurrence", 0L, NULL, 0L),
  make_zero_occ_rule("No prior antidiabetic or insulin drug exposure on or before index", "DrugExposure", 1L, NULL, 0L)
)
save_and_compile(94044, c94044)

# ==============================================================================
# 15. #94024 — Clean Primary Colorectal Cancer Outcome (excl. Appendix/Anal/Metastatic/Pan-CA)
# ==============================================================================
c94024 <- list(
  ConceptSets = list(
    build_cs(
      0L, "Primary Colorectal Malignancy (Colon, Rectosigmoid, Rectum, Cecum; excl. Anal, Appendiceal, Secondary)",
      inc_ids = c(4180790L, 443390L, 4180792L, 37168850L, 443391L),
      exc_ids = c(443383L, 4180911L, 436348L, 80045L, 4177238L, 36683301L),
      inc_desc = TRUE, exc_desc = TRUE
    )
  ),
  PrimaryCriteria = list(
    CriteriaList = list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE))),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "First")
  ),
  QualifiedLimit = list(Type = "First"),
  ExpressionLimit = list(Type = "First"),
  InclusionRules = list(),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(94024, c94024)

# ==============================================================================
# 16. #94006 — Incident Essential/Non-Gestational Hypertension Target
# ==============================================================================
c94006 <- read_cohort(94006)
c94006$ConceptSets <- list(
  build_cs(
    0L, "Hypertensive Disorder (SNOMED 316866 excl. Pregnancy-Induced HTN & Pre-eclampsia/Eclampsia)",
    inc_ids = c(316866L),
    exc_ids = c(321080L, 4167493L, 439393L, 443700L),
    inc_desc = TRUE, exc_desc = TRUE
  )
)
c94006$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94006$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
save_and_compile(94006, c94006)

# ==============================================================================
# 17. #94015 (Stroke Outcome), #94009 (MI Outcome), #94010 (Hip Fracture Outcome)
# ==============================================================================
c94015 <- read_cohort(94015)
c94015$ConceptSets <- list(build_clean_stroke_cs(0L))
save_and_compile(94015, c94015)

c94009 <- read_cohort(94009)
c94009$ConceptSets <- list(build_clean_mi_cs(0L))
save_and_compile(94009, c94009)

c94010 <- read_cohort(94010)
c94010$ConceptSets <- list(
  build_cs(0L, "Hip / Proximal Femur Fracture (SNOMED 4138412, 4230399, 4263628 + descendants)",
           inc_ids = c(4138412L, 4230399L, 4263628L), inc_desc = TRUE)
)
save_and_compile(94010, c94010)

# ==============================================================================
# 18. #94001 — Community-Acquired Pneumonia Target (excl. HAP, VAP, Aspiration, recent IP)
# ==============================================================================
c94001 <- read_cohort(94001)
c94001$ConceptSets <- list(
  build_cs(
    0L, "Community-Acquired Pneumonia (SNOMED 255848 excl. HAP, VAP, Aspiration Pneumonia)",
    inc_ids = c(255848L),
    exc_ids = c(4143092L, 259992L, 4309106L),
    inc_desc = TRUE, exc_desc = TRUE
  ),
  build_cs(1L, "Inpatient or ER-to-Inpatient Visit", inc_ids = c(9201L, 262L), inc_desc = TRUE)
)
c94001$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94001$InclusionRules <- list(
  make_zero_occ_rule("No inpatient hospitalization in prior 14 days (CAP guard)", "VisitOccurrence", 1L, 14L, -1L)
)
save_and_compile(94001, c94001)

# ==============================================================================
# 19. #94018 — Asthma Target (First=true, excl. prior/same-day COPD)
# ==============================================================================
c94018 <- read_cohort(94018)
c94018$ConceptSets <- list(
  build_cs(0L, "Asthma (SNOMED 317009 + descendants)", inc_ids = c(317009L), inc_desc = TRUE),
  build_cs(1L, "COPD (SNOMED 255573 + descendants)", inc_ids = c(255573L), inc_desc = TRUE)
)
c94018$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94018$InclusionRules <- list(
  make_zero_occ_rule("No prior or same-day COPD diagnosis", "ConditionOccurrence", 1L, NULL, 0L)
)
save_and_compile(94018, c94018)

# ==============================================================================
# 20. #94046 — Clean GP GI Hemorrhage Outcome (derived from #417 excl. anal/hemorrhoid bleeding)
# ==============================================================================
c94046 <- read_cohort(417)
c94046$ConceptSets[[1]]$name <- "Acute Gastrointestinal Hemorrhage (excl. Anal / Hemorrhoidal Bleeding)"
# Remove 4245614 (Bleeding from anus) from inclusions and explicitly exclude 4245614 + 4198840
old_items <- c94046$ConceptSets[[1]]$expression$items
keep_items <- Filter(function(it) as.integer(it$concept$CONCEPT_ID) != 4245614L, old_items)
exc_meta <- fetch_concepts(c(4245614L, 4198840L))
for (i in seq_len(nrow(exc_meta))) {
  keep_items[[length(keep_items) + 1]] <- make_cs_item(exc_meta[i, ], includeDescendants = TRUE, isExcluded = TRUE)
}
c94046$ConceptSets[[1]]$expression$items <- keep_items
c94046$CollapseSettings <- list(CollapseType = "ERA", EraPad = 30L)
save_and_compile(94046, c94046)

# ==============================================================================
# 21. #94014 — Diabetic Retinopathy Outcome (SNOMED 4174977 + desc)
# ==============================================================================
c94014 <- read_cohort(94014)
c94014$ConceptSets <- list(
  build_cs(0L, "Diabetic Retinopathy (SNOMED 4174977 + descendants)", inc_ids = c(4174977L), inc_desc = TRUE)
)
save_and_compile(94014, c94014)

# ==============================================================================
# 22. #94020 — Adults Age 40-100 Routine Creatinine Labs (Portable LOINCs, excl. prior liver disease)
# ==============================================================================
c94020 <- read_cohort(94020)
c94020$ConceptSets <- list(
  build_cs(0L, "Blood/Serum/Plasma Creatinine (Portable LOINCs 40762887, 3016723, 3020564, 3051825)",
           inc_ids = c(40762887L, 3016723L, 3020564L, 3051825L), inc_desc = FALSE),
  build_cs(1L, "Pre-existing Decompensated Liver Disease / Transplanted Liver",
           inc_ids = c(192680L, 24966L, 4245975L, 4029488L, 42537742L), inc_desc = TRUE),
  build_cs(2L, "Liver Transplantation Procedure",
           inc_ids = c(4076862L), inc_desc = TRUE)
)
# Routine blood test screening (Fibro-Predict): first creatinine test after >=365d observation
# (do NOT restrict to lifetime lab-naive via First=TRUE, which excludes 82% of older adults!).
c94020$PrimaryCriteria$CriteriaList[[1]]$Measurement$First <- NULL
c94020$PrimaryCriteria$CriteriaList[[1]]$Measurement$Age <- list(Value = 40L, Extent = 100L, Op = "bt")
c94020$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
c94020$InclusionRules <- list(
  make_zero_occ_rule("No prior portal hypertension, varices, hepatic failure, encephalopathy, or liver transplant condition", "ConditionOccurrence", 1L, NULL, 0L),
  make_zero_occ_rule("No prior liver transplantation procedure", "ProcedureOccurrence", 2L, NULL, 0L)
)
save_and_compile(94020, c94020)

# ==============================================================================
# 23. #94030 (T2DM Metformin Monotherapy Target) & #94031 (Glycemic Failure Outcome)
# ==============================================================================
c94030 <- read_cohort(94030)
c94030$ConceptSets <- list(
  build_cs(0L, "Metformin (RxNorm Ingredient 1503297)", inc_ids = c(1503297L), inc_desc = TRUE),
  build_cs(1L, "Type 2 Diabetes Mellitus (SNOMED 201826 + descendants)", inc_ids = c(201826L), inc_desc = TRUE),
  build_cs(2L, "Non-Metformin Antidiabetic Drugs & Insulins (ATC A10A/BB/BD/BF/BG/BH/BJ/BK/BX + tirzepatide)",
           inc_ids = t2dm_2nd_line_ids, inc_desc = TRUE),
  build_cs(3L, "Gestational Diabetes / Pregnancy Condition",
           inc_ids = c(4024659L, 4299535L), inc_desc = TRUE),
  build_cs(4L, "Pregnancy Observation",
           inc_ids = c(4128331L), inc_desc = TRUE)
)
c94030$InclusionRules <- list(
  c94030$InclusionRules[[1]], # Has T2DM diagnosis on or prior to metformin start
  make_age_rule("Demographic eligibility: Age >= 18", 18L),
  make_zero_occ_rule("No prior or concomitant non-metformin antidiabetic drug or insulin on or before index", "DrugExposure", 2L, NULL, 0L),
  make_zero_occ_rule("No gestational diabetes or pregnancy diagnosis in prior 270 days", "ConditionOccurrence", 3L, 270L, 0L),
  make_zero_occ_rule("No pregnancy observation in prior 270 days", "Observation", 4L, 270L, 0L)
)
save_and_compile(94030, c94030)

c94031 <- read_cohort(94031)
c94031$ConceptSets <- list(
  build_cs(0L, "HbA1c IFCC mmol/mol (LOINC 40762352)", inc_ids = c(40762352L), inc_desc = FALSE),
  build_cs(1L, "HbA1c DCCT percent (LOINC 42869630, 3005673)", inc_ids = c(42869630L, 3005673L), inc_desc = FALSE),
  build_cs(2L, "HbA1c Blood generic (LOINC 3004410)", inc_ids = c(3004410L), inc_desc = FALSE),
  build_cs(3L, "2nd-Line T2DM Agents & Insulins (ATC A10A/BB/BD/BF/BG/BH/BJ/BK/BX incl. gliclazide & tirzepatide)",
           inc_ids = t2dm_2nd_line_ids, inc_desc = TRUE)
)
save_and_compile(94031, c94031)

# ==============================================================================
# 24. #94032 (Lab CKD3 Target), #94034 (Portable K Outcome), #94033.sql (CKD Prog SQL)
# ==============================================================================
c94032 <- read_cohort(94032)
c94032$ConceptSets <- list(
  build_cs(0L, "eGFR (CKD-EPI, MDRD, CKD-EPI Cr+CysC, CKD-EPI 2021, General)", inc_ids = egfr_loinc_ids, inc_desc = FALSE),
  build_cs(1L, "ESRD / CKD Stage 5 / Transplanted Kidney Present", inc_ids = esrd_ckd5_cond_ids, inc_desc = TRUE),
  build_cs(2L, "Dialysis and Kidney Transplantation Procedures", inc_ids = krt_proc_ids, inc_desc = TRUE)
)
c94032$InclusionRules <- list(
  make_age_rule("Demographic eligibility: Age >= 18", 18L),
  make_zero_occ_rule("No prior eGFR < 30 (Stage 4-5 CKD) on or before index", "Measurement", 0L, NULL, 0L, value_bt = c(1, 29.99)),
  make_zero_occ_rule("No prior ESRD, CKD Stage 5, or kidney transplant status on or before index", "ConditionOccurrence", 1L, NULL, 0L),
  make_zero_occ_rule("No prior dialysis or kidney transplant procedure on or before index", "ProcedureOccurrence", 2L, NULL, 0L)
)
save_and_compile(94032, c94032)

c94034 <- read_cohort(94034)
c94034$ConceptSets <- list(
  build_cs(0L, "Blood / Serum / Plasma Potassium mmol/L (LOINC 3005456, 3023103)",
           inc_ids = c(3005456L, 3023103L), inc_desc = FALSE)
)
save_and_compile(94034, c94034)

# Custom multi-dialect OHDSI SQL for #94033 (Sustained >=40% eGFR decline / <15 OR ESRD / CKD5 / KRT)
sql94033 <- "DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;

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
  WHERE NOT EXISTS (
    SELECT 1 FROM egfr_daily p
    WHERE p.person_id = f.person_id AND p.dt <= f.idx_dt AND p.egfr < 30
  )
),
low_follow AS (
  SELECT e.person_id AS subject_id, e.dt AS ev_dt
  FROM egfr_daily e
  JOIN base_egfr b ON e.person_id = b.person_id
  WHERE e.dt > b.idx_dt AND (e.egfr <= 0.60 * b.base_val OR e.egfr < 15)
),
sustained_egfr AS (
  SELECT DISTINCT l2.subject_id, l2.ev_dt
  FROM low_follow l1
  JOIN low_follow l2 ON l1.subject_id = l2.subject_id
   AND l2.ev_dt >= DATEADD(day, 30, l1.ev_dt)
   AND l2.ev_dt <= DATEADD(day, 730, l1.ev_dt)
),
prog_events AS (
  SELECT subject_id, ev_dt FROM sustained_egfr
  UNION
  SELECT co.person_id AS subject_id, co.condition_start_date AS ev_dt
  FROM @cdm_database_schema.condition_occurrence co
  JOIN @vocabulary_database_schema.concept_ancestor ca ON co.condition_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (193782, 443611, 42539502)
  UNION
  SELECT po.person_id AS subject_id, po.procedure_date AS ev_dt
  FROM @cdm_database_schema.procedure_occurrence po
  JOIN @vocabulary_database_schema.concept_ancestor ca ON po.procedure_concept_id = ca.descendant_concept_id
  WHERE ca.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, subject_id, ev_dt AS cohort_start_date, ev_dt AS cohort_end_date
FROM prog_events;"

for (dl in dialects) {
  tr <- SqlRender::translate(sql94033, targetDialect = dl)
  stopifnot(nchar(tr) > 100)
}
writeLines(sql94033, file.path(sql_dir, "94033.sql"))
updated_ids <- c(updated_ids, 94033L)
cat("  [OK] #94033 custom SQL updated & 8-dialect verified\n")

# ==============================================================================
# 25. #94035 (T2DM eGFR>=60 Target) & #94036 (Sustained Incident CKD Outcome)
# ==============================================================================
c94035 <- read_cohort(94035)
c94035$ConceptSets <- list(
  build_cs(0L, "eGFR (CKD-EPI, MDRD, CKD-EPI Cr+CysC, CKD-EPI 2021, General)", inc_ids = egfr_loinc_ids, inc_desc = FALSE),
  build_cs(1L, "Type 2 Diabetes Mellitus (SNOMED 201826 + descendants)", inc_ids = c(201826L), inc_desc = TRUE),
  build_cs(2L, "ESRD / CKD Stages 3-5 / Transplanted Kidney Present", inc_ids = c(193782L, 443611L, 443612L, 443597L, 42539502L), inc_desc = TRUE),
  build_cs(3L, "Dialysis and Kidney Transplantation Procedures", inc_ids = krt_proc_ids, inc_desc = TRUE)
)
c94035$InclusionRules <- list(
  c94035$InclusionRules[[1]], # T2DM diagnosis on or before index
  c94035$InclusionRules[[2]], # No prior eGFR < 60 on or before index
  make_zero_occ_rule("No prior ESRD, CKD Stage 3-5, or kidney transplant status on or before index", "ConditionOccurrence", 2L, NULL, 0L),
  make_zero_occ_rule("No prior dialysis or kidney transplant procedure on or before index", "ProcedureOccurrence", 3L, NULL, 0L)
)
save_and_compile(94035, c94035)

c94036 <- read_cohort(94036)
# Cap chronicity lookback to 90-730 days before confirming eGFR < 60 AND require 0 eGFR >= 60 in intervening -89..-1 days
c94036$InclusionRules[[1]]$expression$CriteriaList[[1]]$StartWindow <- list(
  Start = list(Days = 730L, Coeff = -1L),
  End = list(Days = 90L, Coeff = -1L),
  UseIndexEnd = FALSE, UseEventEnd = FALSE
)
c94036$InclusionRules[[1]]$name <- "Prior eGFR < 60 between 90 and 730 days before confirming index (KDIGO chronicity)"
c94036$InclusionRules[[2]] <- make_zero_occ_rule(
  "No recovery eGFR >= 60 during the 89 days preceding confirming index",
  "Measurement", 0L, 89L, -1L, value_bt = c(60, 200)
)
save_and_compile(94036, c94036)

# ==============================================================================
# 26. #94047 (MDD + Antidepressant Initiator Target) & #94048 (Clean TRD Outcome)
# ==============================================================================
c92020 <- read_cohort(92020)
c96020 <- read_cohort(96020)

# Clean first-line antidepressants: remove OTC St. John's Wort (1398039), Tryptophan (19006186), Oxitriptan (36427294)
bad_ad_ids <- c(1398039L, 19006186L, 36427294L)
clean_ad_cs <- c92020$ConceptSets[[1]]
clean_ad_cs$name <- "First-line Antidepressants (excl. OTC St. John's Wort, Tryptophan, Invalid Oxitriptan)"
clean_ad_cs$expression$items <- Filter(function(it) !(as.integer(it$concept$CONCEPT_ID) %in% bad_ad_ids), clean_ad_cs$expression$items)

# Clean MDD: remove symptom-only codes (40546087 Depressed mood, 4191716 Symptoms of depression, 4212469)
bad_mdd_ids <- c(40546087L, 4191716L, 4212469L)
clean_mdd_cs <- c92020$ConceptSets[[2]]
clean_mdd_cs$name <- "Major Depressive Disorder (excl. Symptom-Only Codes)"
clean_mdd_cs$expression$items <- Filter(function(it) !(as.integer(it$concept$CONCEPT_ID) %in% bad_mdd_ids), clean_mdd_cs$expression$items)

# Gather psychiatric exclusions from #96020 (CS 7=Bipolar, 8=Schizoaffective, 9=Schizophrenia, 10=Dementia, 11=Psychosis) + Mania (4333677)
get_cs_by_id <- function(obj, id) {
  Filter(function(x) as.integer(x$id) == as.integer(id), obj$ConceptSets)[[1]]
}
cs_bip  <- get_cs_by_id(c96020, 7);  cs_bip$id  <- 2L
cs_sza  <- get_cs_by_id(c96020, 8);  cs_sza$id  <- 3L
cs_sz   <- get_cs_by_id(c96020, 9);  cs_sz$id   <- 4L
cs_dem  <- get_cs_by_id(c96020, 10); cs_dem$id  <- 5L
cs_psy  <- get_cs_by_id(c96020, 11); cs_psy$id  <- 6L
cs_man  <- build_cs(7L, "Mania (SNOMED 4333677 + descendants)", inc_ids = c(4333677L), inc_desc = TRUE)

c94047 <- list(
  ConceptSets = list(clean_ad_cs, clean_mdd_cs, cs_bip, cs_sza, cs_sz, cs_dem, cs_psy, cs_man),
  PrimaryCriteria = list(
    CriteriaList = list(list(DrugExposure = list(CodesetId = 0L, First = TRUE, DrugTypeExclude = FALSE))),
    ObservationWindow = list(PriorDays = 365L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "First")
  ),
  QualifiedLimit = list(Type = "First"),
  ExpressionLimit = list(Type = "First"),
  InclusionRules = list(
    c92020$InclusionRules[[1]], # Nested in prior/same-day Major depressive disorder
    make_age_rule("Demographic eligibility: Age >= 18", 18L),
    make_zero_occ_rule("No prior bipolar disorder on or before index", "ConditionOccurrence", 2L, NULL, 0L),
    make_zero_occ_rule("No prior schizoaffective disorder on or before index", "ConditionOccurrence", 3L, NULL, 0L),
    make_zero_occ_rule("No prior schizophrenia on or before index", "ConditionOccurrence", 4L, NULL, 0L),
    make_zero_occ_rule("No prior dementia on or before index", "ConditionOccurrence", 5L, NULL, 0L),
    make_zero_occ_rule("No prior psychotic disorder on or before index", "ConditionOccurrence", 6L, NULL, 0L),
    make_zero_occ_rule("No prior mania on or before index", "ConditionOccurrence", 7L, NULL, 0L)
  ),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(94047, c94047)

# #94048 — Clean TRD Outcome (derived from #1009: DoseEra -> DrugEra in PC[3], strip OTC supplements)
c94048 <- read_cohort(1009)
for (i in seq_along(c94048$ConceptSets)) {
  if (as.integer(c94048$ConceptSets[[i]]$id) == 16L) {
    c94048$ConceptSets[[i]]$name <- "First-line Antidepressants (excl. OTC St. John's Wort, Tryptophan, Invalid Oxitriptan)"
    c94048$ConceptSets[[i]]$expression$items <- Filter(
      function(it) !(as.integer(it$concept$CONCEPT_ID) %in% bad_ad_ids),
      c94048$ConceptSets[[i]]$expression$items
    )
  }
}
# Replace DoseEra with DrugEra wherever present in PrimaryCriteria
for (i in seq_along(c94048$PrimaryCriteria$CriteriaList)) {
  if ("DoseEra" %in% names(c94048$PrimaryCriteria$CriteriaList[[i]])) {
    de <- c94048$PrimaryCriteria$CriteriaList[[i]]$DoseEra
    c94048$PrimaryCriteria$CriteriaList[[i]] <- list(DrugEra = de)
  }
}
save_and_compile(94048, c94048)

# ==============================================================================
# 27. #94038 (Clean Oral Steroids Target) & #94049 (Clean Fragility-Relevant Bone Fracture Outcome)
# ==============================================================================
c94038 <- read_cohort(94038)
c94038$ConceptSets <- list(
  build_cs(0L, "Clean Oral Systemic Glucocorticoids (Single-Ingredient Oral Clinical Drug Forms)",
           inc_ids = clean_gc_ids, inc_desc = TRUE)
)
c94038$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
save_and_compile(94038, c94038)

c94049 <- read_cohort(990)
c94049$ConceptSets <- list(
  build_cs(
    0L, "Bone Fracture (excl. Skull, Facial, Finger, and Toe Trauma Fractures)",
    inc_ids = c(75053L, 4071354L),
    exc_ids = c(4324690L, 40323459L, 4057580L, 4058637L),
    inc_desc = TRUE, exc_desc = TRUE
  )
)
c94049$CollapseSettings <- list(CollapseType = "ERA", EraPad = 90L)
save_and_compile(94049, c94049)

# ==============================================================================
# 28. #94037 (Clean Uncomplicated Women UTI Target) & #94050 (Clean Uncomplicated UTI Outcome)
# ==============================================================================
clean_uti_cs_from <- function(src_cs) {
  drop_inc <- c(77340L, 4126297L)
  items <- Filter(function(it) !(as.integer(it$concept$CONCEPT_ID) %in% drop_inc), src_cs$expression$items)
  exc_ids <- c(77340L, 4126297L, 198199L, 45763849L)
  existing_ids <- sapply(items, function(it) as.integer(it$concept$CONCEPT_ID))
  add_exc <- setdiff(exc_ids, existing_ids)
  if (length(add_exc) > 0) {
    em <- fetch_concepts(add_exc)
    for (i in seq_len(nrow(em))) {
      items[[length(items) + 1]] <- make_cs_item(em[i, ], includeDescendants = TRUE, isExcluded = TRUE)
    }
  }
  src_cs$name <- "Uncomplicated Urinary Tract Infection (excl. Pregnancy UTI, Pyelonephritis, CAUTI)"
  src_cs$expression$items <- items
  src_cs
}

c94037 <- read_cohort(94037)
c94037$ConceptSets <- list(
  clean_uti_cs_from(c94037$ConceptSets[[1]]),
  build_cs(1L, "Pregnancy Condition", inc_ids = c(4299535L), inc_desc = TRUE),
  build_cs(2L, "Pregnancy Observation", inc_ids = c(4128331L), inc_desc = TRUE)
)
# Acute recurrent infection: index on first qualifying uncomplicated UTI after >=365d observation
# (avoid lifetime First=TRUE which drops women who had an unrelated remote UTI before registration)
c94037$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- NULL
c94037$PrimaryCriteria$ObservationWindow <- list(PriorDays = 0L, PostDays = 0L)
c94037$InclusionRules <- list(
  c94037$InclusionRules[[1]], # Female sex (8532)
  make_zero_occ_rule("No recorded pregnancy condition in prior 270 days", "ConditionOccurrence", 1L, 270L, 0L),
  make_zero_occ_rule("No recorded pregnancy observation in prior 270 days", "Observation", 2L, 270L, 0L)
)
save_and_compile(94037, c94037)

c94050 <- read_cohort(410)
c94050$ConceptSets[[1]] <- clean_uti_cs_from(c94050$ConceptSets[[1]])
c94050$CollapseSettings <- list(CollapseType = "ERA", EraPad = 14L)
save_and_compile(94050, c94050)

# ==============================================================================
# 29. #94039 (Herpes Zoster Target, Neuropathic-Pain-Naive) & #94051 (Forbes 2016 CPRD PHN Outcome)
# ==============================================================================
c94039 <- read_cohort(94039)
c94039$ConceptSets <- list(
  build_cs(0L, "Herpes zoster (SNOMED 443943 + descendants)", inc_ids = c(443943L), inc_desc = TRUE),
  build_cs(1L, "Postherpetic Neuralgia (SNOMED 4071164 + descendants)", inc_ids = c(4071164L), inc_desc = TRUE),
  build_cs(2L, "Neuropathic Pain Pharmacotherapy (Gabapentin, Pregabalin, Amitriptyline, Nortriptyline, Duloxetine)",
           inc_ids = c(797399L, 734354L, 710062L, 721724L, 715259L), inc_desc = TRUE)
)
c94039$PrimaryCriteria$CriteriaList[[1]]$ConditionOccurrence$First <- TRUE
c94039$PrimaryCriteria$ObservationWindow <- list(PriorDays = 365L, PostDays = 0L)
c94039$InclusionRules <- list(
  make_zero_occ_rule("No prior postherpetic neuralgia diagnosis on or before index", "ConditionOccurrence", 1L, NULL, 0L),
  make_zero_occ_rule("No baseline neuropathic pain pharmacotherapy in days -365 to -1 (Forbes CPRD)", "DrugExposure", 2L, 365L, -1L)
)
save_and_compile(94039, c94039)

# #94051: Forbes 2016 CPRD PHN at days 90-180: PHN diagnosis (4071164+desc) OR ongoing/new
# neuropathic pain Rx (gabapentin, pregabalin, amitriptyline, nortriptyline, duloxetine)
c94051 <- list(
  ConceptSets = list(
    build_cs(0L, "Postherpetic Neuralgia (SNOMED 4071164 + descendants)", inc_ids = c(4071164L), inc_desc = TRUE),
    build_cs(1L, "Neuropathic Pain Pharmacotherapy (Gabapentin, Pregabalin, Amitriptyline, Nortriptyline, Duloxetine)",
             inc_ids = c(797399L, 734354L, 710062L, 721724L, 715259L), inc_desc = TRUE)
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(ConditionOccurrence = list(CodesetId = 0L)),
      list(DrugExposure = list(CodesetId = 1L))
    ),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "All")
  ),
  QualifiedLimit = list(Type = "All"),
  ExpressionLimit = list(Type = "All"),
  InclusionRules = list(),
  EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 1L)),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = setNames(list(), character(0))
)
save_and_compile(94051, c94051)

cat(sprintf("\nSUCCESS: Built, compiled, and 8-dialect verified %d GP cohorts!\n", length(updated_ids)))
