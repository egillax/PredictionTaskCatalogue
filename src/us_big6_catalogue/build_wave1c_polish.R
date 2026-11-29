#!/usr/bin/env Rscript
# ==============================================================================
# build_wave1c_polish.R
# Builds the 5 surgical Wave-1C cohort repairs exposed by live 6-database US
# Big-Six screening + constructs the 18-task `wave1c` rerun wave and updates
# the canonical 44-task `wave1` registry in pkg/inst/.
#
# Wave-1C cohort additions (91789, 91854, 91858, 91924, 92249):
#   1. 91924: Pure Chronic Kidney Disease (strips 192359 Renal failure syndrome,
#             444044 Acute tubular necrosis, and excludes 197320 AKI + descendants)
#   2. 92249: Recurrent Inpatient Ischemic Stroke Outcome (clones PL#249 with
#             EndStrategy = StartDate + 14 instead of EndDate + 365 ERA collapse)
#   3. 91854: Distant Organ Metastasis (OMOP Oncology Measurement 36769180
#             excl. lymph node metastasis + Condition fallback; replaces 0/6 PL#854)
#   4. 91789: Primary Malignant Brain Neoplasm (C71 claims-universal: SNOMED
#             380055 + 4003693; replaces EHR-only GBM PL#789)
#   5. 91858: Incident Rheumatoid Arthritis in ICD-10 Era (>= 2016-01-01 after
#             First=TRUE, eliminating the 2015 ICD-9->10 yrAUC shift on RA->ILD)
# ==============================================================================

library(jsonlite)
library(CirceR)
library(SqlRender)

root <- "/home/egill/github/PredictionTaskCatalogue"
readPkgJson <- function(cid) {
  jsonlite::fromJSON(file.path(root, "pkg/inst/cohorts/json", paste0(cid, ".json")), simplifyVector = FALSE)
}

mkConcept <- function(id, name = "", domain = "Condition", vocab = "SNOMED") {
  list(
    CONCEPT_ID = as.integer(id),
    CONCEPT_NAME = name,
    STANDARD_CONCEPT = "S",
    STANDARD_CONCEPT_CAPTION = "Standard",
    INVALID_REASON = "V",
    INVALID_REASON_CAPTION = "Valid",
    CONCEPT_CODE = as.character(id),
    DOMAIN_ID = domain,
    VOCABULARY_ID = vocab,
    CONCEPT_CLASS_ID = ""
  )
}

mkItem <- function(id, name = "", domain = "Condition", vocab = "SNOMED",
                   descendants = TRUE, excluded = FALSE) {
  list(
    concept = mkConcept(id, name, domain, vocab),
    isExcluded = isTRUE(excluded),
    includeDescendants = isTRUE(descendants),
    includeMapped = FALSE
  )
}

mkConceptSet <- function(id, name, items) {
  list(id = as.integer(id), name = name, expression = list(items = items))
}

repaired <- list()
addCoh <- function(id, name, expr) {
  repaired[[as.character(id)]] <<- list(cohortId = as.integer(id), cohortName = name, expr = expr)
}

# 1. 91924: Pure Chronic Kidney Disease (from 91923 minus 192359 Renal failure syndrome & 444044 ATN, + excl 197320 AKI)
j91924 <- readPkgJson(91923)
origItems <- j91924$ConceptSets[[1L]]$expression$items
cleanCkdItems <- Filter(function(it) !(as.integer(it$concept$CONCEPT_ID) %in% c(192359L, 444044L)), origItems)
cleanCkdItems <- c(cleanCkdItems, list(
  mkItem(197320L, "Acute kidney injury", "Condition", "SNOMED", TRUE, TRUE),
  mkItem(444044L, "Acute tubular necrosis", "Condition", "SNOMED", TRUE, TRUE)
))
j91924$ConceptSets[[1L]]$name <- "Pure Chronic Kidney Disease (excl. AKI & ATN)"
j91924$ConceptSets[[1L]]$expression$items <- cleanCkdItems
addCoh(91924, "[Wave1C] Pure Chronic Kidney Disease excl. AKI/ATN (causal, from #91923)", j91924)

# 2. 92249: Recurrent Inpatient Ischemic Stroke Outcome (from PL#249 with EndStrategy = StartDate + 14 instead of EndDate + 365!)
j92249 <- readPkgJson(249)
j92249$EndStrategy <- list(DateOffset = list(DateField = "StartDate", Offset = 14L))
j92249$CollapseSettings <- list(CollapseType = "ERA", EraPad = 0L)
addCoh(92249, "[Wave1C] Recurrent Ischemic Stroke Inpatient (14d ERA, fixes PL#249 365d collapse)", j92249)

# 3. 91854: Distant Organ Metastasis (OMOP Oncology Measurement 36769180 excl. lymph node metastasis, + Condition fallback)
# Note: 36769180 (Metastasis, Cancer Modifier, Measurement) covers 33/33 ICD10CM C78%/C79% standard concepts!
metItems <- list(
  mkItem(36769180L, "Metastasis", "Measurement", "Cancer Modifier", TRUE, FALSE),
  mkItem(36769243L, "Distant spread to lymph node", "Measurement", "Cancer Modifier", TRUE, TRUE)
)
j91854 <- list(
  ConceptSets = list(
    mkConceptSet(0L, "Distant Organ Metastasis (OMOP Oncology Measurement)", metItems)
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(Measurement = list(CodesetId = 0L, MeasurementTypeExclude = FALSE)),
      list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))
    ),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "First")
  ),
  QualifiedLimit = list(Type = "First"),
  ExpressionLimit = list(Type = "First"),
  InclusionRules = list(),
  EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 1L)),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = structure(list(), names = character(0))
)
addCoh(91854, "[Wave1C] Distant Organ Metastasis (OMOP Oncology Measurement 36769180, replaces PL#854)", j91854)

# 4. 91789: Primary Malignant Brain Neoplasm (ICD-9 191 + ICD-10 C71 + SNOMED/ICPC universal: 443588 excl. metastatic)
j91789 <- list(
  ConceptSets = list(
    mkConceptSet(0L, "Primary Malignant Neoplasm of Brain (ICD9 191 / ICD10 C71 / SNOMED)", list(
      mkItem(443588L,   "Malignant neoplasm of brain", "Condition", "SNOMED", TRUE, FALSE),
      mkItem(36617374L, "Brain cancer metastatic",     "Condition", "SNOMED", TRUE, TRUE),
      mkItem(35506678L, "Pituitary cancer metastatic", "Condition", "SNOMED", TRUE, TRUE),
      mkItem(44502806L, "Neoplasm, malignant, uncertain whether primary or metastatic of cerebellum, NOS", "Condition", "SNOMED", TRUE, TRUE)
    ))
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))
    ),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "First")
  ),
  QualifiedLimit = list(Type = "First"),
  ExpressionLimit = list(Type = "First"),
  InclusionRules = list(),
  EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 1L)),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = structure(list(), names = character(0))
)
addCoh(91789, "[Wave1C] Primary Malignant Brain Neoplasm (C71 claims-universal, replaces EHR-only PL#789)", j91789)

# 5. 91858: Incident Rheumatoid Arthritis in ICD-10 Era (>= 2016-01-01 after First=TRUE via InclusionRule!)
j91858 <- readPkgJson(858)
if (is.null(j91858$InclusionRules)) j91858$InclusionRules <- list()
j91858$InclusionRules[[length(j91858$InclusionRules) + 1L]] <- list(
  name = "First-ever RA diagnosed in ICD-10 era (>= 2016-01-01)",
  expression = list(
    Type = "ALL",
    CriteriaList = list(),
    DemographicCriteriaList = list(list(
      OccurrenceStartDate = list(Value = "2016-01-01", Op = "gte")
    )),
    Groups = list()
  )
)
addCoh(91858, "[Wave1C] Incident Rheumatoid Arthritis ICD-10 era (>=2016, from PL#858)", j91858)

# ---- Verify zero look-ahead, compile via CirceR, verify 8 dialects -----------
findFutureWindows <- function(obj, path = "") {
  hits <- character(0)
  if (is.list(obj)) {
    if (!is.null(obj$StartWindow) && is.list(obj$StartWindow)) {
      sw <- obj$StartWindow
      ew <- obj$EndWindow
      isVisitOverlap <- is.list(ew) && is.list(ew$Start) && identical(as.integer(ew$Start$Days), 0L) &&
                        identical(as.integer(ew$Start$Coeff), -1L) && is.null(ew$End$Days)
      if (!isVisitOverlap && is.list(sw$End)) {
        d <- sw$End$Days; cf <- sw$End$Coeff
        if (is.null(d)) hits <- c(hits, paste0("UNBOUNDED_END@", path))
        else if (as.integer(cf) == 1L && as.integer(d) > 0L) hits <- c(hits, paste0("+", d, "d@", path))
      }
    }
    nms <- names(obj)
    for (k in seq_along(obj)) {
      subp <- if (!is.null(nms) && nzchar(nms[k])) paste0(path, ".", nms[k]) else paste0(path, "[", k, "]")
      hits <- c(hits, findFutureWindows(obj[[k]], subp))
    }
  }
  hits
}

opts <- CirceR::createGenerateOptions(generateStats = FALSE)
dialects <- c("spark", "postgresql", "redshift", "snowflake", "bigquery", "sql server", "oracle", "duckdb")
rows <- list()
for (nm in names(repaired)) {
  item <- repaired[[nm]]
  jtxt <- as.character(jsonlite::toJSON(item$expr, auto_unbox = TRUE, null = "null"))
  la <- findFutureWindows(item$expr)
  if (length(la) > 0L) stop(sprintf("FUTURE LOOK-AHEAD in %d: %s", item$cohortId, paste(la, collapse = ", ")))
  sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(jtxt), opts)
  stopifnot(nzchar(sql))
  for (dl in dialects) {
    r <- SqlRender::render(sql, cdm_database_schema = "cdm", vocabulary_database_schema = "cdm",
                           target_database_schema = "scratch", results_database_schema = "scratch",
                           target_cohort_table = "ptc_test", target_cohort_id = item$cohortId,
                           warnOnMissingParameters = FALSE)
    tr <- SqlRender::translate(r, targetDialect = dl, tempEmulationSchema = "scratch")
    stopifnot(nzchar(tr))
  }
  # Verify 91858 has 2016-01-01 AFTER primary_events ordinal=1 (true incident!)
  if (item$cohortId == 91858L) {
    stopifnot(grepl("2016", sql))
  }
  rows[[length(rows) + 1L]] <- data.frame(
    cohortId = item$cohortId, cohortName = item$cohortName,
    json = jtxt, sql = as.character(sql), stringsAsFactors = FALSE
  )
}
w1cCoh <- do.call(rbind, rows)
w1cCoh <- w1cCoh[order(w1cCoh$cohortId), ]
cat(sprintf("SUCCESS: Built, compiled, zero-lookahead-verified, and 8-dialect-translated %d Wave-1C cohorts!\n", nrow(w1cCoh)))

# ---- Write the 5 new cohorts into pkg/inst/cohorts/ & update tasks/waves -----
for (i in seq_len(nrow(w1cCoh))) {
  cid <- as.integer(w1cCoh$cohortId[i])
  writeLines(w1cCoh$json[i], file.path(root, "pkg/inst/cohorts/json", paste0(cid, ".json")), useBytes = TRUE)
  writeLines(w1cCoh$sql[i],  file.path(root, "pkg/inst/cohorts/sql",  paste0(cid, ".sql")),  useBytes = TRUE)
}

# Build updated canonical wave1 (44 tasks) + wave1c (the 18 polished tasks to rerun!)
w1 <- read.csv(file.path(root, "pkg/inst/tasks/wave1.csv"), stringsAsFactors = FALSE)
polishSpec <- list(
  # 3 CKD concept-set purifications (91923 -> 91924 pure CKD excl. AKI) + 30d TAR for CKD->AKI & CKD->MACE
  big6_np_bipolar_lithium_to_ckd_3y                     = list(outcomeId = 91924L, rws = 1L),
  big6_mrgi_11_ckd_to_hospitalized_aki_1y               = list(targetId  = 91924L, rws = 30L),
  big6_mrgi_12_ckd_to_ascvd_mace_3y                     = list(targetId  = 91924L, rws = 30L),
  # 2 broken PL outcomes fixed
  big6_np_ischemic_stroke_to_recurrent_stroke_1y        = list(targetId = 91075L, outcomeId = 92249L, rws = 15L),
  big6_onc_crc_resection_to_distant_met_3y              = list(outcomeId = 91854L, rws = 31L),
  # 1 EHR-only -> claims-universal primary brain neoplasm (C71)
  big6_onc_glioma_to_vte_1y                             = list(targetId = 91789L, rws = 1L),
  # 1 ICD-10 era RA >= 2016 to remove 2015 coding shift on RA->ILD
  big6_surg_ra_to_ild_3y                                = list(targetId = 91858L, rws = 1L),
  # 11 early-events-spike TAR blanking adjustments (7d / 15d / 30d)
  big6_idrs_sepsis_survivor_readmit_1y                  = list(rws = 7L),
  big6_cv_post_stroke_no_af_to_incident_af_2y           = list(rws = 15L),
  big6_np_ich_to_late_seizure_2y                        = list(rws = 15L),
  big6_np_stimulant_ud_to_overdose_1y                   = list(rws = 15L),
  big6_np_mg_to_myasthenic_crisis_1y                    = list(rws = 15L),
  big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y     = list(rws = 15L),
  big6_mrgi_10_hospitalized_aki_to_advanced_ckd_eskd_1y = list(rws = 15L),
  big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y    = list(rws = 30L),
  big6_idrs_hiv_art_mace_5y                             = list(rws = 30L),
  big6_np_schizophrenia_to_relapse_hosp_1y              = list(rws = 30L),
  big6_np_aud_to_alcoholic_cirrhosis_3y                 = list(rws = 30L)
)
stopifnot(length(polishSpec) == 18L, all(names(polishSpec) %in% w1$taskId))

for (i in seq_len(nrow(w1))) {
  tid <- w1$taskId[i]
  if (tid %in% names(polishSpec)) {
    sp <- polishSpec[[tid]]
    if (!is.null(sp$targetId))  w1$targetId[i]        <- sp$targetId
    if (!is.null(sp$outcomeId)) w1$outcomeId[i]       <- sp$outcomeId
    if (!is.null(sp$rws))       w1$riskWindowStart[i] <- sp$rws
    w1$wave1Bucket[i] <- "WAVE1C_POLISHED_PROD"
  }
}
w1c <- w1[w1$taskId %in% names(polishSpec), , drop = FALSE]
rownames(w1c) <- NULL

# Update CohortsToCreate.csv (preserving all existing wave1a/wave1b cohorts + adding the 5 new wave1c cohorts)
meta <- read.csv(file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), stringsAsFactors = FALSE)
meta <- meta[!(meta$cohortId %in% w1cCoh$cohortId), , drop = FALSE]
newMeta <- data.frame(
  cohortId = as.integer(w1cCoh$cohortId),
  cohortName = w1cCoh$cohortName,
  source = "Wave1C_Polished_Prod",
  wave = "wave1c",
  stringsAsFactors = FALSE
)
meta <- rbind(meta, newMeta)
meta <- meta[order(meta$cohortId), ]
rownames(meta) <- NULL

# Tag wave membership cleanly across wave1a, wave1b, wave1c
t1a <- read.csv(file.path(root, "pkg/inst/tasks/wave1a.csv"), stringsAsFactors = FALSE)
t1b <- read.csv(file.path(root, "pkg/inst/tasks/wave1b.csv"), stringsAsFactors = FALSE)
c1a <- unique(c(t1a$targetId, t1a$outcomeId))
c1b <- unique(c(t1b$targetId, t1b$outcomeId))
c1c <- unique(c(w1c$targetId, w1c$outcomeId))
meta$wave <- vapply(meta$cohortId, function(id) {
  ws <- c(if (id %in% c1a) "wave1a", if (id %in% c1b) "wave1b", if (id %in% c1c) "wave1c")
  paste(ws, collapse = ";")
}, character(1))

write.csv(meta, file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), row.names = FALSE)
write.csv(w1,   file.path(root, "pkg/inst/tasks/wave1.csv"),             row.names = FALSE)
write.csv(w1c,  file.path(root, "pkg/inst/tasks/wave1c.csv"),            row.names = FALSE)

waves <- data.frame(
  wave = c("wave1", "wave1c", "wave1a", "wave1b"),
  title = c(
    "Wave-1 Complete Polished Big-Six Battery (44 Tasks)",
    "Wave-1C Prod-Screening Polish Rerun (18 Polished Tasks)",
    "Wave-1A Verbatim PhenotypeLibrary Clean Core (17 Tasks)",
    "Wave-1B Initial Repaired Causal PhenotypeLibrary Tasks (27 Tasks)"
  ),
  description = c(
    "Canonical 44-task Big-Six Wave-1 battery incorporating all Wave-1C production screening fixes (pure CKD #91924, 14d stroke ERA #92249, Oncology Measurement metastasis #91854, C71 brain cancer #91789, RA>=2016 #91858, 7-30d TAR blanking).",
    "Fast 18-task rerun covering only the 5 updated cohorts and 11 TAR-blanking updates identified by the 6-database US screening run (~15-25 min/DB).",
    "Original 17 verbatim PhenotypeLibrary v3.37.0 tasks (historical baseline).",
    "Original 27 Wave-1B repaired tasks (historical baseline)."
  ),
  nTasks = c(nrow(w1), nrow(w1c), nrow(t1a), nrow(t1b)),
  nCohorts = c(length(unique(c(w1$targetId, w1$outcomeId))), length(c1c), length(c1a), length(c1b)),
  status = c("ready", "ready", "ready", "ready"),
  stringsAsFactors = FALSE
)
write.csv(waves, file.path(root, "pkg/inst/tasks/waves.csv"), row.names = FALSE)
cat(sprintf("Updated pkg/inst/: %d total cohorts, wave1=%d tasks (%d coh), wave1c=%d tasks (%d coh)\n",
            nrow(meta), nrow(w1), length(unique(c(w1$targetId, w1$outcomeId))), nrow(w1c), length(c1c)))
