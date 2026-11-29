#!/usr/bin/env Rscript
# ==============================================================================
# build_wave2_cohorts.R
# Builds, CirceR-compiles, zero-lookahead-verifies, and 8-dialect-translates
# all 53 Wave-2 (ONE_IN_PL) Big-Six tasks (61 new/repaired cohorts in 93001-93061
# plus clean reused PhenotypeLibrary & Wave-1 cohorts).
#
# Incorporates every Wave-1 live-screening lesson upfront:
#   - 0 future look-ahead windows (+days, +Inf, or Circe End.Days=NULL)
#   - Proactive 15-30d TAR blanking on chronic-disease targets
#   - Discharge-alive DateAdjustment(END_DATE) + Death=0 + RestrictVisit=FALSE
#   - Systemic oral NSAIDs excluding all 66 topical/ophthalmic/patch forms
#   - All CPT4/SNOMED/ICD9/ICD10/RxNorm concepts live-verified Standard ('S')
# ==============================================================================

library(jsonlite)
library(CirceR)
library(SqlRender)
library(PhenotypeLibrary)

root <- "/home/egill/github/PredictionTaskCatalogue"
catList <- jsonlite::fromJSON(file.path(root, "data/us_big6_catalogue/us_big6_prediction_task_catalogue.json"), simplifyVector = FALSE)
catById <- stats::setNames(catList, vapply(catList, `[[`, character(1), "task_id"))

# Pull needed PL cohorts for cloning/reusing concept sets
plSourceIds <- c(23, 25, 71, 74, 75, 77, 208, 220, 274, 334, 405, 571, 710, 768, 775, 790, 791, 852, 864, 898, 938, 954, 965, 979, 990, 991, 992, 999, 1005, 1007, 1030, 1074, 1088, 1090, 1105, 1271, 1299)
plDefs <- PhenotypeLibrary::getPlCohortDefinitionSet(plSourceIds)
plJson <- stats::setNames(lapply(plDefs$json, function(s) jsonlite::fromJSON(s, simplifyVector = FALSE)),
                          as.character(plDefs$cohortId))

getCs <- function(plId, csId = NULL) {
  j <- plJson[[as.character(plId)]]
  if (is.null(csId)) return(j$ConceptSets[[1L]])
  for (cs in j$ConceptSets) if (as.integer(cs$id) == as.integer(csId)) return(cs)
  stop("ConceptSet ", csId, " not found in PL#", plId)
}

# ---- Circe JSON Builders -----------------------------------------------------
mkConcept <- function(id, name = "", domain = "Condition", vocab = "SNOMED") {
  list(
    CONCEPT_ID = as.integer(id), CONCEPT_NAME = name,
    STANDARD_CONCEPT = "S", STANDARD_CONCEPT_CAPTION = "Standard",
    INVALID_REASON = "V", INVALID_REASON_CAPTION = "Valid",
    CONCEPT_CODE = as.character(id), DOMAIN_ID = domain, VOCABULARY_ID = vocab, CONCEPT_CLASS_ID = ""
  )
}
mkItem <- function(id, name = "", domain = "Condition", vocab = "SNOMED", descendants = TRUE, excluded = FALSE) {
  list(concept = mkConcept(id, name, domain, vocab),
       isExcluded = isTRUE(excluded), includeDescendants = isTRUE(descendants), includeMapped = FALSE)
}
mkCs <- function(id, name, items) list(id = as.integer(id), name = name, expression = list(items = items))

visitItems <- function(includeEr = TRUE, erOnly = FALSE) {
  if (isTRUE(erOnly)) return(list(mkItem(9203L, "Emergency Room Visit", "Visit", "Visit", TRUE, FALSE)))
  its <- list(
    mkItem(9201L, "Inpatient Visit", "Visit", "Visit", TRUE, FALSE),
    mkItem(262L,  "Emergency Room and Inpatient Visit", "Visit", "Visit", TRUE, FALSE)
  )
  if (isTRUE(includeEr)) its[[3L]] <- mkItem(9203L, "Emergency Room Visit", "Visit", "Visit", TRUE, FALSE)
  its
}

demoRule <- function(ageMin = NULL, ageMax = NULL, genderId = NULL, name = "Demographics") {
  dc <- list()
  if (!is.null(ageMin) && !is.null(ageMax)) {
    dc$Age <- list(Value = as.integer(ageMin), Extent = as.integer(ageMax), Op = "bt")
  } else if (!is.null(ageMin)) {
    dc$Age <- list(Value = as.integer(ageMin), Op = "gte")
  } else if (!is.null(ageMax)) {
    dc$Age <- list(Value = as.integer(ageMax), Op = "lte")
  }
  if (!is.null(genderId)) {
    dc$Gender <- list(list(CONCEPT_ID = as.integer(genderId), CONCEPT_NAME = if (genderId == 8532L) "FEMALE" else "MALE"))
  }
  list(name = name, expression = list(Type = "ALL", CriteriaList = list(), DemographicCriteriaList = list(dc), Groups = list()))
}

visitOverlapRule <- function(visitCsId, excludeInstead = FALSE, name = "Visit filter") {
  list(
    name = name,
    expression = list(
      Type = "ALL",
      CriteriaList = list(list(
        Criteria = list(VisitOccurrence = list(CodesetId = as.integer(visitCsId), VisitTypeExclude = FALSE)),
        StartWindow = list(Start = list(Coeff = -1L), End = list(Days = 0L, Coeff = 1L), UseIndexEnd = FALSE, UseEventEnd = FALSE),
        EndWindow   = list(Start = list(Days = 0L, Coeff = -1L), End = list(Coeff = 1L), UseIndexEnd = FALSE, UseEventEnd = TRUE),
        RestrictVisit = FALSE, IgnoreObservationPeriod = FALSE,
        Occurrence = list(Type = if (excludeInstead) 0L else 2L, Count = if (excludeInstead) 0L else 1L, IsDistinct = FALSE)
      )),
      DemographicCriteriaList = list(), Groups = list()
    )
  )
}

priorCriterionRule <- function(domainKey, csId, startDays = NULL, endDays = 0L, excludeInstead = FALSE, name = "Prior criterion") {
  critObj <- list()
  critObj[[domainKey]] <- list(CodesetId = as.integer(csId))
  if (domainKey == "ConditionOccurrence") critObj[[domainKey]]$ConditionTypeExclude <- FALSE
  if (domainKey == "DrugExposure")        critObj[[domainKey]]$DrugTypeExclude <- FALSE
  if (domainKey == "ProcedureOccurrence") critObj[[domainKey]]$ProcedureTypeExclude <- FALSE
  swStart <- if (is.null(startDays)) list(Coeff = -1L) else list(Days = as.integer(startDays), Coeff = -1L)
  list(
    name = name,
    expression = list(
      Type = "ALL",
      CriteriaList = list(list(
        Criteria = critObj,
        StartWindow = list(Start = swStart, End = list(Days = as.integer(endDays), Coeff = 1L), UseIndexEnd = FALSE, UseEventEnd = FALSE),
        RestrictVisit = FALSE, IgnoreObservationPeriod = FALSE,
        Occurrence = list(Type = if (excludeInstead) 0L else 2L, Count = if (excludeInstead) 0L else 1L, IsDistinct = FALSE)
      )),
      DemographicCriteriaList = list(), Groups = list()
    )
  )
}

# Generic clean cohort builder (strictly causal t <= 0)
buildSimpleCohort <- function(conceptSets, criteriaList, limit = "First", eraOffset = 1L, eraPad = 0L,
                              ageMin = NULL, ageMax = NULL, genderId = NULL,
                              requireIpEr = FALSE, requireErOnly = FALSE, excludeIp = FALSE,
                              extraRules = list()) {
  cs <- conceptSets
  inc <- extraRules
  if (!is.null(ageMin) || !is.null(ageMax) || !is.null(genderId)) {
    inc[[length(inc) + 1L]] <- demoRule(ageMin, ageMax, genderId, "Age/Gender criteria")
  }
  nextId <- function() if (length(cs) == 0L) 0L else max(vapply(cs, function(x) as.integer(x$id), integer(1))) + 1L
  if (isTRUE(requireIpEr)) {
    vid <- nextId()
    cs[[length(cs) + 1L]] <- mkCs(vid, "Inpatient/ER Visit", visitItems(includeEr = TRUE))
    inc[[length(inc) + 1L]] <- visitOverlapRule(vid, FALSE, "Inpatient or ED visit overlapping index date")
  }
  if (isTRUE(requireErOnly)) {
    vid <- nextId()
    cs[[length(cs) + 1L]] <- mkCs(vid, "ER Visit", visitItems(erOnly = TRUE))
    inc[[length(inc) + 1L]] <- visitOverlapRule(vid, FALSE, "ED visit overlapping index date")
  }
  if (isTRUE(excludeIp)) {
    vid <- nextId()
    cs[[length(cs) + 1L]] <- mkCs(vid, "Inpatient Visit", visitItems(includeEr = FALSE))
    inc[[length(inc) + 1L]] <- visitOverlapRule(vid, TRUE, "Exclude overlapping inpatient stay")
  }
  list(
    ConceptSets = cs,
    PrimaryCriteria = list(
      CriteriaList = criteriaList,
      ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
      PrimaryCriteriaLimit = list(Type = limit)
    ),
    QualifiedLimit = list(Type = limit),
    ExpressionLimit = list(Type = limit),
    InclusionRules = inc,
    EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = as.integer(eraOffset))),
    CensoringCriteria = list(),
    CollapseSettings = list(CollapseType = "ERA", EraPad = as.integer(eraPad)),
    CensorWindow = structure(list(), names = character(0))
  )
}

# Discharge-alive inpatient target (DateAdjustment END_DATE + RestrictVisit=FALSE [-30..0] + Death=0)
buildDischargeTarget <- function(eventCs, domainKey = "ConditionOccurrence", ageMin = 18L, eraPad = 0L) {
  cs <- list(
    mkCs(0L, "Inpatient Visit", visitItems(includeEr = FALSE)),
    list(id = 1L, name = eventCs$name, expression = eventCs$expression)
  )
  inc <- list(
    priorCriterionRule(domainKey, 1L, startDays = 30L, endDays = 0L, excludeInstead = FALSE,
                       name = paste(eventCs$name, "recorded within 30d prior to/at discharge")),
    list(
      name = "Discharged alive (no death on or before discharge)",
      expression = list(
        Type = "ALL",
        CriteriaList = list(list(
          Criteria = list(Death = list(DeathTypeExclude = FALSE)),
          StartWindow = list(Start = list(Coeff = -1L), End = list(Days = 0L, Coeff = 1L), UseIndexEnd = FALSE, UseEventEnd = FALSE),
          RestrictVisit = FALSE, IgnoreObservationPeriod = TRUE,
          Occurrence = list(Type = 0L, Count = 0L, IsDistinct = FALSE)
        )),
        DemographicCriteriaList = list(), Groups = list()
      )
    )
  )
  if (!is.null(ageMin)) inc[[length(inc) + 1L]] <- demoRule(ageMin = ageMin, name = paste0("Age >= ", ageMin))
  list(
    ConceptSets = cs,
    PrimaryCriteria = list(
      CriteriaList = list(list(
        VisitOccurrence = list(
          CodesetId = 0L, VisitTypeExclude = FALSE,
          DateAdjustment = list(StartWith = "END_DATE", StartOffset = 0L, EndWith = "END_DATE", EndOffset = 0L)
        )
      )),
      ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
      PrimaryCriteriaLimit = list(Type = "All")
    ),
    QualifiedLimit = list(Type = "All"),
    ExpressionLimit = list(Type = "All"),
    InclusionRules = inc,
    EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 1L)),
    CensoringCriteria = list(),
    CollapseSettings = list(CollapseType = "ERA", EraPad = as.integer(eraPad)),
    CensorWindow = structure(list(), names = character(0))
  )
}

# Drug-initiator target optionally nested in prior/same-day condition
buildDrugTarget <- function(drugCs, diseaseCs = NULL, ageMin = 18L, genderId = NULL, excludeIp = FALSE, extraRules = list()) {
  cs <- list(list(id = 0L, name = drugCs$name, expression = drugCs$expression))
  inc <- extraRules
  if (!is.null(diseaseCs)) {
    cs[[2L]] <- list(id = 1L, name = diseaseCs$name, expression = diseaseCs$expression)
    inc[[length(inc) + 1L]] <- priorCriterionRule("ConditionOccurrence", 1L, startDays = NULL, endDays = 0L,
                                                  name = paste("Nested in", diseaseCs$name, "<= day 0"))
  }
  buildSimpleCohort(
    conceptSets = cs,
    criteriaList = list(list(DrugExposure = list(CodesetId = 0L, First = TRUE, DrugTypeExclude = FALSE))),
    limit = "First", eraOffset = 1L, eraPad = 0L,
    ageMin = ageMin, genderId = genderId, excludeIp = excludeIp, extraRules = inc
  )
}

repaired <- list()
addCoh <- function(id, name, expr) {
  repaired[[as.character(id)]] <<- list(cohortId = as.integer(id), cohortName = name, expr = expr)
}

# ==============================================================================
# Build all 61 Wave-2 Custom / Repaired Cohorts (93001 - 93061)
# ==============================================================================

# 93001: AMI inpatient discharge alive (from PL#71 CS[3])
addCoh(93001, "[Wave2] AMI inpatient discharge alive (from PL#71)",
       buildDischargeTarget(getCs(71, 3), "ConditionOccurrence", ageMin = 18L))

# 93002: Recurrent AMI or Ischemic Stroke IP/ED (PL#71 CS[3] + PL#75 CS[0], 14d ERA)
csMiStr <- mkCs(0L, "AMI or Ischemic Stroke", c(getCs(71, 3)$expression$items, getCs(75, NULL)$expression$items))
addCoh(93002, "[Wave2] Recurrent AMI or Ischemic Stroke IP/ED (14d ERA)",
       buildSimpleCohort(list(csMiStr), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93003: Outpatient Carotid Artery Stenosis (age >= 40, excl. IP)
csCar <- mkCs(0L, "Carotid Artery Stenosis", list(
  mkItem(4153380L, "Disorder of carotid artery"),
  mkItem(4288310L, "Carotid artery obstruction")
))
addCoh(93003, "[Wave2] Outpatient Carotid Artery Stenosis age >= 40",
       buildSimpleCohort(list(csCar), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 40L, excludeIp = TRUE))

# 93004: Post-thrombotic syndrome / chronic venous insufficiency / venous ulcer
csPts <- mkCs(0L, "Post-thrombotic syndrome / CVI", list(
  mkItem(4070679L, "Postthrombotic syndrome"),
  mkItem(321596L,  "Peripheral venous insufficiency"),
  mkItem(193787L,  "Varicose veins of lower extremity with ulcer AND inflammation"),
  mkItem(4127117L, "Varicose ulcer of lower extremity")
))
addCoh(93004, "[Wave2] Post-thrombotic syndrome or chronic venous insufficiency",
       buildSimpleCohort(list(csPts), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First"))

# 93005: Outpatient Heart Failure (PL#938 CS[1], excl. IP, age >= 18)
csHf <- getCs(938, 1); csHf$id <- 0L
addCoh(93005, "[Wave2] Outpatient Heart Failure (from PL#938 CS, excl. IP)",
       buildSimpleCohort(list(csHf), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L, excludeIp = TRUE))

# 93006: Incident Heart Failure (all settings, age >= 18)
addCoh(93006, "[Wave2] Incident Heart Failure age >= 18 (from PL#938 CS)",
       buildSimpleCohort(list(csHf), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93007: ED Syncope discharged home (PL#954 CS[12], ED visit, excl. IP)
csSync <- getCs(954, 12); csSync$id <- 0L
addCoh(93007, "[Wave2] ED Syncope discharged home (from PL#954, ED excl. IP)",
       buildSimpleCohort(list(csSync), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, ageMin = 18L, requireErOnly = TRUE, excludeIp = TRUE))

# 93008: Serious Cardiac Arrhythmia / Arrest / Pacemaker-ICD Implantation (30d outcome for syncope)
csArr <- mkCs(0L, "Serious Cardiac Arrhythmia or Arrest", list(
  mkItem(321042L,  "Cardiac arrest"),
  mkItem(318448L,  "Second degree atrioventricular block"),
  mkItem(320744L,  "Complete atrioventricular block"),
  mkItem(437894L,  "Ventricular fibrillation"),
  mkItem(4103295L, "Ventricular tachycardia"),
  mkItem(4261842L, "Sick sinus syndrome")
))
csPmk <- mkCs(1L, "Permanent Pacemaker or ICD Implantation", list(
  mkItem(2106986L, "Insertion permanent pacemaker atrial",      "Procedure", "CPT4", TRUE),
  mkItem(2106987L, "Insertion permanent pacemaker ventricular", "Procedure", "CPT4", TRUE),
  mkItem(2106988L, "Insertion permanent pacemaker dual",        "Procedure", "CPT4", TRUE),
  mkItem(2107049L, "Insertion permanent ICD system",            "Procedure", "CPT4", TRUE)
))
addCoh(93008, "[Wave2] Serious Arrhythmia, Cardiac Arrest, or Pacemaker/ICD",
       buildSimpleCohort(list(csArr, csPmk),
                         list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE)),
                              list(ProcedureOccurrence = list(CodesetId = 1L, ProcedureTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93009: CABG inpatient discharge alive (PL#1299 CS[87] Procedure during IP stay, END_DATE, alive)
addCoh(93009, "[Wave2] CABG inpatient discharge alive (from PL#1299)",
       buildDischargeTarget(getCs(1299, 87), "ProcedureOccurrence", ageMin = 18L))

# 93010: PAD / CLTI lower-extremity revascularization (standard CPT4 + SNOMED bypass/endo, nested in PAD <= day 0)
csPadRev <- mkCs(0L, "Lower Extremity Revascularization", list(
  mkItem(2107910L,  "In-situ vein bypass fem-tibial",        "Procedure", "CPT4", TRUE),
  mkItem(2107965L,  "Bypass graft other than vein fem-pop",  "Procedure", "CPT4", TRUE),
  mkItem(2107969L,  "Bypass graft other than vein fem-tib",  "Procedure", "CPT4", TRUE),
  mkItem(40756934L, "Endovasc revasc fem-pop angioplasty",   "Procedure", "CPT4", TRUE),
  mkItem(40756872L, "Endovasc revasc fem-pop atherectomy",   "Procedure", "CPT4", TRUE),
  mkItem(40757050L, "Endovasc revasc fem-pop stent",         "Procedure", "CPT4", TRUE),
  mkItem(40757117L, "Endovasc revasc fem-pop stent+ath",     "Procedure", "CPT4", TRUE),
  mkItem(40756856L, "Endovasc revasc tib-per angioplasty",   "Procedure", "CPT4", TRUE),
  mkItem(40757057L, "Endovasc revasc tib-per atherectomy",   "Procedure", "CPT4", TRUE),
  mkItem(40757135L, "Endovasc revasc tib-per stent",         "Procedure", "CPT4", TRUE),
  mkItem(40756997L, "Endovasc revasc tib-per stent+ath",     "Procedure", "CPT4", TRUE),
  mkItem(4175600L,  "Femoral-popliteal artery bypass vein",  "Procedure", "SNOMED", TRUE),
  mkItem(4052256L,  "Femorodistal bypass",                   "Procedure", "SNOMED", TRUE),
  mkItem(4049680L,  "Popliteal-distal bypass",               "Procedure", "SNOMED", TRUE)
))
csPad <- mkCs(1L, "Peripheral Artery Disease / CLTI", list(
  mkItem(37110250L, "Atherosclerosis of artery of lower limb"),
  mkItem(315558L,   "Atherosclerosis of arteries of the extremities"),
  mkItem(4325344L,  "Peripheral vascular disease with rest pain")
))
addCoh(93010, "[Wave2] PAD/CLTI Lower-Extremity Revascularization",
       buildSimpleCohort(list(csPadRev, csPad),
                         list(list(ProcedureOccurrence = list(CodesetId = 0L, First = TRUE, ProcedureTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L,
                         extraRules = list(priorCriterionRule("ConditionOccurrence", 1L, NULL, 0L, FALSE, "PAD/CLTI <= day 0"))))

# 93011: Incident MASLD / NAFLD (K76.0, K75.81)
csMasld <- mkCs(0L, "MASLD / NAFLD", list(
  mkItem(4059290L,  "Steatosis of liver"),
  mkItem(40484532L, "Nonalcoholic steatohepatitis")
))
addCoh(93011, "[Wave2] Incident MASLD / NAFLD age >= 18",
       buildSimpleCohort(list(csMasld), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93012: IBD Flare IP/ED Hospitalization (PL#775 CS[3] + IP/ED, Limit=All, 14d ERA)
csIbd <- getCs(775, 3); csIbd$id <- 0L
addCoh(93012, "[Wave2] IBD Flare Hospitalization or ED Visit (14d ERA)",
       buildSimpleCohort(list(csIbd), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93013: New Systemic Oral NSAID User (15 ingredients MINUS all 66 topical/ophthalmic/patch Clinical Drug Forms!)
nsaidExclIds <- c(42482710L,783574L,42480368L,35137507L,36259242L,43820043L,41267402L,43135095L,21162089L,44164490L,
                  42481329L,42483105L,42478975L,35410398L,42483104L,35133774L,42924391L,36879855L,35155297L,35144359L,
                  42971887L,21101708L,35157461L,42480906L,45892941L,747099L,779960L,779567L,1734843L,40036617L,42629098L,
                  40032407L,40032408L,40032421L,40032422L,40032424L,40032425L,40032426L,40037719L,40053087L,40053089L,
                  40133936L,40054147L,40048577L,40048580L,40048583L,40048586L,40049851L,40050523L,40050524L,40050544L,
                  40050545L,40050546L,40050547L,44814337L,35869488L,40048793L,44785698L,45776668L,36250086L,40048833L,
                  35871066L,40241059L,40064744L,35871041L,40078258L,40078259L)
nsaidIngs <- c(1118084L,1124300L,1126128L,1195492L,1156378L,1177480L,1178663L,1185922L,1136980L,1150345L,1113648L,1115008L,1118045L,1146810L,1236607L)
csNsaid <- mkCs(0L, "Systemic Oral NSAIDs (excl. topical/ophthalmic)",
                c(lapply(nsaidIngs, function(id) mkItem(id, "NSAID", "Drug", "RxNorm", TRUE, FALSE)),
                  lapply(nsaidExclIds, function(id) mkItem(id, "Topical/Ophth NSAID", "Drug", "RxNorm", TRUE, TRUE))))
addCoh(93013, "[Wave2] New Systemic Oral NSAID User age >= 18 (excl. topical/ophth)",
       buildDrugTarget(csNsaid, ageMin = 18L, excludeIp = TRUE))

# 93014: New Outpatient Oral PPI User
ppiIngs <- c(19039926L, 904453L, 929887L, 923645L, 948078L, 911735L)
csPpi <- mkCs(0L, "Proton Pump Inhibitors", lapply(ppiIngs, function(id) mkItem(id, "PPI", "Drug", "RxNorm", TRUE, FALSE)))
addCoh(93014, "[Wave2] New Outpatient PPI User age >= 18",
       buildDrugTarget(csPpi, ageMin = 18L, excludeIp = TRUE))

# 93015: New Second-Generation Antipsychotic (SGA) User
sgaIngs <- c(757688L,40164052L,46275300L,35603277L,800878L,19017241L,37498659L,40230761L,785788L,703244L,766814L,735979L,712615L)
csSga <- mkCs(0L, "Second-Generation Antipsychotics", lapply(sgaIngs, function(id) mkItem(id, "SGA", "Drug", "RxNorm", TRUE, FALSE)))
addCoh(93015, "[Wave2] New Second-Generation Antipsychotic User age >= 18",
       buildDrugTarget(csSga, ageMin = 18L))

# 93016: New Oral ACE Inhibitor User
aceiIngs <- c(1335471L,1340128L,1341927L,1363749L,1308216L,1310756L,1373225L,1331235L,1334456L,1342439L)
csAcei <- mkCs(0L, "ACE Inhibitors", lapply(aceiIngs, function(id) mkItem(id, "ACEi", "Drug", "RxNorm", TRUE, FALSE)))
addCoh(93016, "[Wave2] New Oral ACE Inhibitor User age >= 18",
       buildDrugTarget(csAcei, ageMin = 18L, excludeIp = TRUE))

# 93017: Causal Angioedema IP/ED (from PL#220 CS[3], stripping +3d look-ahead + requiring IP/ED visit!)
csAng <- getCs(220, 3); csAng$id <- 0L
addCoh(93017, "[Wave2] Acute Angioedema ED or Inpatient (causal, from PL#220)",
       buildSimpleCohort(list(csAng), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93018: Vision-threatening DR / DME ophthalmic procedure OR Proliferative DR / DME
csDrProc <- mkCs(0L, "Ophthalmic DR/DME Procedures", list(
  mkItem(4334590L, "Injection of drug into vitreous",               "Procedure", "SNOMED", TRUE),
  mkItem(4314406L, "Mechanical vitrectomy by pars plana approach",  "Procedure", "SNOMED", TRUE),
  mkItem(2111031L, "Vitrectomy with endolaser PRP",                 "Procedure", "CPT4",   TRUE),
  mkItem(2111032L, "Vitrectomy with membrane removal",              "Procedure", "CPT4",   TRUE),
  mkItem(2111033L, "Vitrectomy with ILM removal",                   "Procedure", "CPT4",   TRUE),
  mkItem(2111048L, "Retinal laser photocoagulation localized",      "Procedure", "CPT4",   TRUE),
  mkItem(2111054L, "Retinal panretinal photocoagulation",           "Procedure", "CPT4",   TRUE)
))
csVtdr <- mkCs(1L, "Proliferative DR or Diabetic Macular Edema", list(
  mkItem(43530685L, "Proliferative retinopathy due to T2DM"),
  mkItem(380097L,   "Macular edema due to diabetes mellitus"),
  mkItem(4290822L,  "Severe NPDR with clinically significant macular edema")
))
addCoh(93018, "[Wave2] Vision-Threatening DR/DME Procedure or Proliferative DR",
       buildSimpleCohort(list(csDrProc, csVtdr),
                         list(list(ProcedureOccurrence = list(CodesetId = 0L, ProcedureTypeExclude = FALSE)),
                              list(ConditionOccurrence = list(CodesetId = 1L, ConditionTypeExclude = FALSE))),
                         limit = "First"))

# 93019: Incident Prediabetes (R73.01, R73.02, R73.03)
csPredm <- mkCs(0L, "Prediabetes / IFG / IGT", list(
  mkItem(37018196L, "Prediabetes"),
  mkItem(4308509L,  "Impaired fasting glycemia"),
  mkItem(4311629L,  "Impaired glucose tolerance")
))
addCoh(93019, "[Wave2] Incident Prediabetes age >= 18",
       buildSimpleCohort(list(csPredm), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93020: Primary Bariatric Surgery (RYGB + Sleeve Gastrectomy, standard CPT4 + Maps-to SNOMED!)
csBar <- mkCs(0L, "Bariatric Surgery (RYGB / Sleeve)", list(
  mkItem(2108974L,  "Laparoscopic RYGB <=150cm",          "Procedure", "CPT4",   TRUE),
  mkItem(2108975L,  "Laparoscopic RYGB malabsorptive",    "Procedure", "CPT4",   TRUE),
  mkItem(2109003L,  "Open RYGB malabsorptive",            "Procedure", "CPT4",   TRUE),
  mkItem(4122328L,  "Longitudinal gastroplasty (Sleeve)", "Procedure", "SNOMED", TRUE),
  mkItem(40483730L, "Bypass of stomach short limb RYGB",  "Procedure", "SNOMED", TRUE)
))
addCoh(93020, "[Wave2] Primary Bariatric Surgery (RYGB or Sleeve) age >= 18",
       buildSimpleCohort(list(csBar), list(list(ProcedureOccurrence = list(CodesetId = 0L, First = TRUE, ProcedureTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93021: Type 1 Diabetes Mellitus (T1DM dx + insulin exposure <= day 0, age >= 18)
csT1dm <- mkCs(0L, "Type 1 Diabetes Mellitus", list(mkItem(201254L, "Type 1 diabetes mellitus")))
csIns  <- mkCs(1L, "Insulins (ATC A10A)", list(mkItem(21600713L, "INSULINS AND ANALOGUES", "Drug", "ATC", TRUE)))
addCoh(93021, "[Wave2] Type 1 Diabetes Mellitus with Insulin age >= 18",
       buildSimpleCohort(list(csT1dm, csIns),
                         list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L,
                         extraRules = list(priorCriterionRule("DrugExposure", 1L, NULL, 0L, FALSE, "Insulin exposure <= day 0"))))

# 93022: Causal DKA IP/ED (from PL#992 CS[3], stripping +1d look-ahead, 14d ERA)
csDka <- getCs(992, 3); csDka$id <- 0L
addCoh(93022, "[Wave2] Diabetic Ketoacidosis ED or Inpatient (causal, from PL#992)",
       buildSimpleCohort(list(csDka), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93023: First Unprovoked Seizure (377091 excl. febrile 444413 & posttraumatic 4233724, age >= 18)
csSeiz <- mkCs(0L, "Unprovoked Seizure", list(
  mkItem(377091L,  "Seizure",              "Condition", "SNOMED", TRUE, FALSE),
  mkItem(444413L,  "Febrile convulsion",   "Condition", "SNOMED", TRUE, TRUE),
  mkItem(4233724L, "Posttraumatic seizure","Condition", "SNOMED", TRUE, TRUE)
))
addCoh(93023, "[Wave2] First Unprovoked Seizure age >= 18",
       buildSimpleCohort(list(csSeiz), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93024: Acute Traumatic Brain Injury (TBI) IP/ED
# Note: SNOMED 437409 (Intracranial injury) has non-traumatic descendants (381316 CVA, 443454 Cerebral infarction, 379778 Multi-infarct dementia),
# and 4132546 (TBI) has 4090535 (Sunstroke) as a descendant! So include 437409 exact-only (includeDescendants=FALSE),
# include the true traumatic S06* roots with descendants, and explicitly exclude CVA/infarction/dementia/sunstroke.
csTbi <- mkCs(0L, "Acute Traumatic Brain Injury (excl. CVA/infarction/sunstroke)", list(
  mkItem(437409L,   "Intracranial injury (exact only)",                                                                   "Condition", "SNOMED", FALSE, FALSE),
  mkItem(4132546L,  "Traumatic brain injury",                                                                             "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(4136546L,  "Traumatic subdural hematoma",                                                                        "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(4017107L,  "Traumatic subdural hemorrhage",                                                                      "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(42873157L, "Intracranial hemorrhage following injury",                                                           "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(437385L,   "Intracranial injury with loss of consciousness",                                                     "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(444198L,   "Intracranial hemorrhage following injury with loss of consciousness",                                "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(436526L,   "Intracranial hemorrhage following injury with prolonged LOC and return",                             "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(437106L,   "Intracranial hemorrhage following injury with prolonged LOC without return",                         "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(378165L,   "Concussion",                                                                                         "Condition", "SNOMED", TRUE,  FALSE),
  mkItem(4090535L,  "Sunstroke",                                                                                          "Condition", "SNOMED", TRUE,  TRUE),
  mkItem(381591L,   "Cerebrovascular disease",                                                                            "Condition", "SNOMED", TRUE,  TRUE),
  mkItem(381316L,   "Cerebrovascular accident",                                                                           "Condition", "SNOMED", TRUE,  TRUE),
  mkItem(443454L,   "Cerebral infarction",                                                                                "Condition", "SNOMED", TRUE,  TRUE),
  mkItem(379778L,   "Multi-infarct dementia",                                                                             "Condition", "SNOMED", TRUE,  TRUE)
))
addCoh(93024, "[Wave2] Acute Traumatic Brain Injury IP/ED excl. CVA age >= 18",
       buildSimpleCohort(list(csTbi), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L, requireIpEr = TRUE))

# 93025: New Aromatase Inhibitor User nested in Breast Cancer (PL#991, female >= 18)
csAi <- mkCs(0L, "Aromatase Inhibitors", lapply(c(1348265L, 1398399L, 1315946L), function(id) mkItem(id, "AI", "Drug", "RxNorm", TRUE)))
addCoh(93025, "[Wave2] New Aromatase Inhibitor User nested in Breast Cancer (PL#991)",
       buildDrugTarget(csAi, getCs(991, 0), ageMin = 18L, genderId = 8532L))

# 93026: Newly Recorded Hematochezia / Rectal Bleeding age >= 40
csHem <- mkCs(0L, "Hematochezia / Rectal Bleeding", list(mkItem(197925L, "Hemorrhage of rectum and anus")))
addCoh(93026, "[Wave2] Newly Recorded Hematochezia / Rectal Bleeding age >= 40",
       buildSimpleCohort(list(csHem), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 40L))

# 93027: New HER2/Trastuzumab User nested in Breast Cancer (PL#991, female >= 18)
csHer2 <- mkCs(0L, "HER2-Directed Therapy", lapply(c(1387104L, 902724L, 902726L, 42801287L), function(id) mkItem(id, "HER2", "Drug", "RxNorm", TRUE)))
addCoh(93027, "[Wave2] New HER2/Trastuzumab User nested in Breast Cancer (PL#991)",
       buildDrugTarget(csHer2, getCs(991, 0), ageMin = 18L, genderId = 8532L))

# 93028: DLBCL / Aggressive NHL initiating R-CHOP / Anthracycline Chemotherapy
csRchop <- mkCs(0L, "R-CHOP / Anthracycline Chemo", lapply(c(1314273L, 1338512L, 1310317L, 1308290L), function(id) mkItem(id, "R-CHOP", "Drug", "RxNorm", TRUE)))
csDlbcl <- mkCs(1L, "DLBCL / Aggressive NHL", list(
  mkItem(432574L,  "Diffuse large B-cell lymphoma"),
  mkItem(4300704L, "Diffuse large B-cell lymphoma (nodal/systemic)")
))
addCoh(93028, "[Wave2] DLBCL/NHL Initiating R-CHOP / Anthracycline Therapy",
       buildDrugTarget(csRchop, csDlbcl, ageMin = 18L))

# 93029: Causal Febrile Neutropenia IP/ED (from PL#208, stripping +1d look-ahead -> strictly <= 0!)
j208 <- plJson[["208"]]
# Strip any positive Days in StartWindow.End recursively -> 0
stripPosWin <- function(x) {
  if (is.list(x)) {
    if (!is.null(x$StartWindow) && is.list(x$StartWindow) && is.list(x$StartWindow$End)) {
      ew <- x$EndWindow
      isOv <- is.list(ew) && is.list(ew$End) && identical(as.integer(ew$End$Days), 0L) && isTRUE(ew$UseIndexEnd)
      if (!isOv && !is.null(x$StartWindow$End$Days) && as.integer(x$StartWindow$End$Coeff) == 1L && as.integer(x$StartWindow$End$Days) > 0L) {
        x$StartWindow$End$Days <- 0L
      }
    }
    x <- lapply(x, stripPosWin)
  }
  x
}
addCoh(93029, "[Wave2] Causal Febrile Neutropenia IP/ED (from PL#208, 0 look-ahead)", stripPosWin(j208))

# 93030: New ADT User nested in Prostate Cancer (PL#1030, male >= 18)
csAdt <- mkCs(0L, "Androgen Deprivation Therapy", lapply(c(19058410L,1366310L,1366773L,1351541L,739471L,1343039L), function(id) mkItem(id, "ADT", "Drug", "RxNorm", TRUE)))
addCoh(93030, "[Wave2] New ADT User nested in Prostate Cancer (PL#1030)",
       buildDrugTarget(csAdt, getCs(1030, 0), ageMin = 18L, genderId = 8507L))

# 93031: New Systemic Antimyeloma User nested in Multiple Myeloma (PL#791)
csMmDr <- mkCs(0L, "Systemic Antimyeloma Therapy", lapply(c(1336825L,42873638L,35605744L,35604032L,37498969L,35606214L,19026972L,1301267L,43014237L,19137042L), function(id) mkItem(id, "MM Drug", "Drug", "RxNorm", TRUE)))
addCoh(93031, "[Wave2] New Systemic Antimyeloma User nested in Multiple Myeloma (PL#791)",
       buildDrugTarget(csMmDr, getCs(791, 4), ageMin = 18L))

# 93032: New Immune Checkpoint Inhibitor (ICI) User nested in Malignancy (443392)
csIci <- mkCs(0L, "Immune Checkpoint Inhibitors", lapply(c(42629079L,1593273L,35200783L,1536789L,1594034L,40238188L,45892628L,45775965L,741851L), function(id) mkItem(id, "ICI", "Drug", "RxNorm", TRUE)))
csMal <- mkCs(1L, "Malignant Neoplastic Disease", list(mkItem(443392L, "Malignant neoplastic disease")))
addCoh(93032, "[Wave2] New Immune Checkpoint Inhibitor User nested in Malignancy",
       buildDrugTarget(csIci, csMal, ageMin = 18L))

# 93033: Causal Immune-Related Thyroid Dysfunction (Thyroiditis / Hypo / Hyper, First, 0 look-ahead — fixes PL#290 +365d!)
csThyr <- mkCs(0L, "Thyroid Dysfunction (Thyroiditis/Hypo/Hyper)", list(
  mkItem(133444L,  "Thyroiditis"),
  mkItem(140673L,  "Hypothyroidism"),
  mkItem(4142479L, "Hyperthyroidism")
))
addCoh(93033, "[Wave2] Causal Thyroid Dysfunction (replaces +365d PL#290)",
       buildSimpleCohort(list(csThyr), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First"))

# 93034: Causal Primary ITP (4103532, First, age >= 18 — replaces +7d PL#739!)
csItp <- mkCs(0L, "Immune Thrombocytopenia", list(mkItem(4103532L, "Immune thrombocytopenia")))
addCoh(93034, "[Wave2] Causal Primary Immune Thrombocytopenia age >= 18 (replaces +7d PL#739)",
       buildSimpleCohort(list(csItp), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93035: Severe Bleeding Hospitalization/ED (PL#74 ICH + PL#77 GI bleed, Limit=All, 14d ERA)
csBleed <- mkCs(0L, "Severe Bleeding (ICH or GI Bleed)", c(getCs(74, NULL)$expression$items, getCs(77, 5)$expression$items))
addCoh(93035, "[Wave2] Severe Bleeding Hospitalization or ED (ICH + GI Bleed, 14d ERA)",
       buildSimpleCohort(list(csBleed), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93036: Lumbar Spine Surgery (7 standard CPT4 codes, age >= 18)
csLumb <- mkCs(0L, "Lumbar Spine Decompression/Fusion", lapply(c(2103512L,2103518L,2103520L,42742494L,2110644L,2110647L,2110652L), function(id) mkItem(id, "Lumbar Spine Surgery", "Procedure", "CPT4", TRUE)))
addCoh(93036, "[Wave2] Lumbar Spine Surgery (Decompression/Fusion) age >= 18",
       buildSimpleCohort(list(csLumb), list(list(ProcedureOccurrence = list(CodesetId = 0L, First = TRUE, ProcedureTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93037: Postoperative Surgical Site Infection (PL#852 CS[1], Limit=All, 14d ERA)
csSsi <- getCs(852, 1); csSsi$id <- 0L
addCoh(93037, "[Wave2] Postoperative Surgical Site Infection (Limit=All, from PL#852)",
       buildSimpleCohort(list(csSsi), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L))

# 93038: Non-Clozapine Antipsychotic Initiator nested in Schizophrenia (PL#571, age >= 18)
nonClozIngs <- c(757688L,40164052L,46275300L,35603277L,19017241L,37498659L,40230761L,785788L,703244L,766814L,735979L,712615L,
                 794852L,756018L,766529L,792263L,733008L,745790L,700465L,704984L)
csNonCloz <- mkCs(0L, "Non-Clozapine Antipsychotics", lapply(nonClozIngs, function(id) mkItem(id, "Antipsychotic", "Drug", "RxNorm", TRUE)))
addCoh(93038, "[Wave2] Non-Clozapine Antipsychotic Initiator nested in Schizophrenia (PL#571)",
       buildDrugTarget(csNonCloz, getCs(571, NULL), ageMin = 18L))

# 93039: Clozapine Initiation (TRS proxy, First)
csCloz <- mkCs(0L, "Clozapine", list(mkItem(800878L, "clozapine", "Drug", "RxNorm", TRUE)))
addCoh(93039, "[Wave2] Clozapine Initiation (Treatment-Resistant Schizophrenia Proxy)",
       buildSimpleCohort(list(csCloz), list(list(DrugExposure = list(CodesetId = 0L, First = TRUE, DrugTypeExclude = FALSE))),
                         limit = "First"))

# 93040: Outpatient COPD age >= 40 (PL#1271 CS[0], excl. concurrent IP)
csCopd <- getCs(1271, 0); csCopd$id <- 0L
addCoh(93040, "[Wave2] Outpatient COPD age >= 40 (from PL#1271, excl. IP)",
       buildSimpleCohort(list(csCopd), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 40L, excludeIp = TRUE))

# 93041: Severe COPD Exacerbation IP/ED (PL#1271 CS[0] + IP/ED, Limit=All, 14d ERA)
addCoh(93041, "[Wave2] Severe COPD Exacerbation IP/ED (from PL#1271, 14d ERA)",
       buildSimpleCohort(list(csCopd), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93042: Incident Obstructive Sleep Apnea (G47.33 -> 442588, First, age >= 18)
csOsa <- mkCs(0L, "Obstructive Sleep Apnea", list(mkItem(442588L, "Obstructive sleep apnea syndrome")))
addCoh(93042, "[Wave2] Incident Obstructive Sleep Apnea age >= 18",
       buildSimpleCohort(list(csOsa), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93043: New Systemic Benzodiazepine User (12 RxNorm ingredients, age >= 18)
bzdIngs <- c(781039L,990678L,798874L,790253L,723013L,748010L,756349L,791967L,708298L,724816L,836715L,704599L)
csBzd <- mkCs(0L, "Systemic Benzodiazepines", lapply(bzdIngs, function(id) mkItem(id, "BZD", "Drug", "RxNorm", TRUE)))
addCoh(93043, "[Wave2] New Systemic Benzodiazepine User age >= 18",
       buildDrugTarget(csBzd, ageMin = 18L, excludeIp = TRUE))

# 93044: New MOUD User nested in Opioid Use Disorder (buprenorphine/methadone/naltrexone)
csMoud <- mkCs(0L, "MOUD (Buprenorphine/Methadone/Naltrexone)", lapply(c(1133201L,1103640L,1714319L), function(id) mkItem(id, "MOUD", "Drug", "RxNorm", TRUE)))
csOud <- mkCs(1L, "Opioid Use Disorder", list(mkItem(438120L, "Opioid dependence"), mkItem(438130L, "Opioid abuse")))
addCoh(93044, "[Wave2] New MOUD User nested in Opioid Use Disorder age >= 18",
       buildDrugTarget(csMoud, csOud, ageMin = 18L))

# 93045: Ventral / Incisional Hernia Repair (2023+ CPT4 49591-49618 + legacy CPT4 49560-49657 + SNOMED 4031970/4259286)
herniaCpt <- c(1552264L,1552265L,1552266L,1552267L,1552268L,1552269L,1552270L,1552271L,1552272L,1552273L,1552274L,1552275L,
               2109499L,2109500L,2109501L,2109502L,2109518L,2109519L,2109520L,2109521L,2109522L,2109523L)
csHern <- mkCs(0L, "Ventral or Incisional Hernia Repair",
               c(lapply(herniaCpt, function(id) mkItem(id, "Ventral/Incisional Hernia Repair", "Procedure", "CPT4", TRUE)),
                 list(mkItem(4031970L, "Repair of incisional hernia", "Procedure", "SNOMED", TRUE),
                      mkItem(4259286L, "Repair of umbilical hernia",  "Procedure", "SNOMED", TRUE))))
addCoh(93045, "[Wave2] Ventral or Incisional Hernia Repair age >= 18",
       buildSimpleCohort(list(csHern), list(list(ProcedureOccurrence = list(CodesetId = 0L, First = TRUE, ProcedureTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93046: Delivery with Gestational Diabetes Mellitus (GDM in [-280..0] prior to delivery, female age 18-50)
csDelCond <- mkCs(0L, "Delivery Conditions", list(mkItem(4038495L, "Delivery finding"), mkItem(4014295L, "Single live birth")))
csDelProc <- mkCs(1L, "Delivery Procedures", list(mkItem(4128030L, "Delivery procedure", "Procedure", "SNOMED", TRUE), mkItem(4015701L, "Cesarean section", "Procedure", "SNOMED", TRUE)))
csGdm <- mkCs(2L, "Gestational Diabetes Mellitus", list(
  mkItem(4024659L,  "Gestational diabetes mellitus"),
  mkItem(45757124L, "Gestational diabetes mellitus in childbirth"),
  mkItem(45757789L, "Postpartum gestational diabetes mellitus")
))
addCoh(93046, "[Wave2] Delivery with Gestational Diabetes Mellitus (female 18-50)",
       buildSimpleCohort(list(csDelCond, csDelProc, csGdm),
                         list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE)),
                              list(ProcedureOccurrence = list(CodesetId = 1L, ProcedureTypeExclude = FALSE))),
                         limit = "All", eraOffset = 1L, eraPad = 180L, ageMin = 18L, ageMax = 50L, genderId = 8532L,
                         extraRules = list(priorCriterionRule("ConditionOccurrence", 2L, startDays = 280L, endDays = 0L, FALSE, "GDM in [-280..0]"))))

# 93047: CDC Severe Maternal Morbidity (SMM) composite (Conditions + Procedures in IP/ED)
csSmmCond <- mkCs(0L, "SMM Conditions", list(
  mkItem(443700L,  "Eclampsia"),
  mkItem(443929L,  "Postpartum hemorrhage"),
  mkItem(436093L,  "Disseminated intravascular coagulation"),
  mkItem(435616L,  "Amniotic fluid embolism"),
  mkItem(261600L,  "Acute pulmonary edema"),
  mkItem(4078925L, "Pulmonary edema"),
  mkItem(197320L,  "Acute kidney injury")
))
csSmmProc <- mkCs(1L, "SMM Procedures (Hysterectomy / Transfusion)", list(
  mkItem(4127886L, "Hysterectomy",                 "Procedure", "SNOMED", TRUE),
  mkItem(4024656L, "Transfusion of blood product", "Procedure", "SNOMED", TRUE)
))
addCoh(93047, "[Wave2] Severe Maternal Morbidity Composite (CDC SMM, IP/ED)",
       buildSimpleCohort(list(csSmmCond, csSmmProc),
                         list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE)),
                              list(ProcedureOccurrence = list(CodesetId = 1L, ProcedureTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93048: Acute Chest Syndrome in Sickle Cell IP/ED (254062)
csAcs <- mkCs(0L, "Acute Chest Syndrome", list(mkItem(254062L, "Acute chest syndrome")))
addCoh(93048, "[Wave2] Acute Chest Syndrome IP/ED (14d ERA)",
       buildSimpleCohort(list(csAcs), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93049: Sickle Cell Vaso-Occlusive Crisis Inpatient Discharge Alive
csVoc <- mkCs(0L, "Sickle Cell Crisis", list(
  mkItem(443738L,   "Sickle cell-thalassemia disease with crisis"),
  mkItem(443721L,   "Sickle cell-hemoglobin C disease with crisis"),
  mkItem(4216915L,  "Hemoglobin S sickling disorder with crisis"),
  mkItem(26942L,    "Hemoglobin SS disease with crisis"),
  mkItem(40485018L, "Acute sickle cell splenic sequestration crisis")
))
addCoh(93049, "[Wave2] Sickle Cell VOC Inpatient Discharge Alive",
       buildDischargeTarget(csVoc, "ConditionOccurrence", ageMin = NULL))

# 93050: Pediatric Early-Life Wheeze / Bronchiolitis / Atopic Dermatitis (age 0-3)
csWhz <- mkCs(0L, "Wheeze / Bronchiolitis / Eczema", list(
  mkItem(260125L, "Acute bronchiolitis"),
  mkItem(254058L, "Acute bronchiolitis caused by RSV"),
  mkItem(314754L, "Wheezing"),
  mkItem(133834L, "Atopic dermatitis")
))
addCoh(93050, "[Wave2] Pediatric Wheeze / Bronchiolitis / Eczema age 0-3",
       buildSimpleCohort(list(csWhz), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 0L, ageMax = 3L))

# 93051: Pediatric Asthma age 5-17 (PL#334 CS[0], excl. concurrent IP)
csAsth <- getCs(334, 0); csAsth$id <- 0L
addCoh(93051, "[Wave2] Pediatric Asthma age 5-17 (from PL#334, excl. IP)",
       buildSimpleCohort(list(csAsth), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 5L, ageMax = 17L, excludeIp = TRUE))

# 93052: Severe Asthma Exacerbation IP/ED (PL#334 CS[0] + IP/ED, Limit=All, 14d ERA)
addCoh(93052, "[Wave2] Severe Asthma Exacerbation IP/ED (from PL#334, 14d ERA)",
       buildSimpleCohort(list(csAsth), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, requireIpEr = TRUE))

# 93053: Causal Youth ADHD age 12-35 (438409, First — replaces +365d PL#134!)
csAdhd <- mkCs(0L, "ADHD", list(mkItem(438409L, "Attention deficit hyperactivity disorder")))
addCoh(93053, "[Wave2] Causal Youth/Young Adult ADHD age 12-35 (replaces +365d PL#134)",
       buildSimpleCohort(list(csAdhd), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 12L, ageMax = 35L))

# 93054: Incident Substance Use Disorder (Alcohol/Opioid/Cannabis/Stimulant/Sedative, EXCL. Tobacco/Nicotine!)
csSud <- mkCs(0L, "Substance Use Disorders (excl. Tobacco/Nicotine)", list(
  mkItem(435243L,  "Alcohol dependence"),         mkItem(433753L,  "Alcohol abuse"),
  mkItem(438120L,  "Opioid dependence"),          mkItem(438130L,  "Opioid abuse"),
  mkItem(440387L,  "Cannabis dependence"),        mkItem(434327L,  "Cannabis abuse"),
  mkItem(436389L,  "Cocaine dependence"),         mkItem(443274L,  "Psychostimulant dependence"),
  mkItem(443534L,  "Sedative dependence"),        mkItem(442601L,  "Sedative abuse"),
  mkItem(437264L,  "Tobacco dependence syndrome", "Condition", "SNOMED", TRUE, TRUE),
  mkItem(4209423L, "Nicotine dependence",         "Condition", "SNOMED", TRUE, TRUE)
))
addCoh(93054, "[Wave2] Incident Substance Use Disorder (excl. Tobacco/Nicotine)",
       buildSimpleCohort(list(csSud), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First"))

# 93055: Bariatric Surgery Inpatient Discharge Alive
addCoh(93055, "[Wave2] Bariatric Surgery Inpatient Discharge Alive",
       buildDischargeTarget(csBar, "ProcedureOccurrence", ageMin = 18L))

# 93056: Parkinson's Disease age >= 65 (381270)
csPd <- mkCs(0L, "Parkinson's Disease", list(mkItem(381270L, "Parkinson's disease")))
addCoh(93056, "[Wave2] Parkinson's Disease age >= 65",
       buildSimpleCohort(list(csPd), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 65L))

# 93057: Mild Cognitive Impairment age >= 65 (G31.84 -> 439795)
csMci <- mkCs(0L, "Mild Cognitive Impairment", list(mkItem(439795L, "Minimal cognitive impairment")))
addCoh(93057, "[Wave2] Mild Cognitive Impairment age >= 65",
       buildSimpleCohort(list(csMci), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 65L))

# 93058: Heart Failure Inpatient Discharge Alive (PL#979 CS[1])
addCoh(93058, "[Wave2] Heart Failure Inpatient Discharge Alive (from PL#979)",
       buildDischargeTarget(getCs(979, 1), "ConditionOccurrence", ageMin = 18L))

# 93059: Acute Pulmonary Embolism IP/ED (PL#1090 CS[3] + IP/ED, age >= 18)
csPe <- getCs(1090, 3); csPe$id <- 0L
addCoh(93059, "[Wave2] Acute Pulmonary Embolism IP/ED age >= 18 (from PL#1090)",
       buildSimpleCohort(list(csPe), list(list(ConditionOccurrence = list(CodesetId = 0L, ConditionTypeExclude = FALSE))),
                         limit = "All", eraOffset = 14L, ageMin = 18L, requireIpEr = TRUE))

# 93060: Incident Acute Myeloid Leukemia (AML, First, age >= 18)
csAml <- mkCs(0L, "Acute Myeloid Leukemia", list(
  mkItem(140352L,   "Acute myeloid leukemia, disease"),
  mkItem(40483761L, "AML with myelodysplasia-related changes"),
  mkItem(4002497L,  "Acute promyelocytic leukemia FAB M3"),
  mkItem(40481524L, "AML with t(9;11)"),
  mkItem(608277L,   "AML with 11q23 abnormality")
))
addCoh(93060, "[Wave2] Incident Acute Myeloid Leukemia (AML) age >= 18",
       buildSimpleCohort(list(csAml), list(list(ConditionOccurrence = list(CodesetId = 0L, First = TRUE, ConditionTypeExclude = FALSE))),
                         limit = "First", ageMin = 18L))

# 93061: New Systemic Antineoplastic Therapy (ATC L01 EXCL. celecoxib 1118084 & topical creams/gels!) nested in Malignancy
l01Excl <- c(1118084L, 41017334L, 35145326L, 35151329L, 40955279L, 42478982L, 40092345L, 40221160L,
             40007494L, 40097227L, 45892941L, 40041592L, 40064047L, 40055972L, 42482174L)
csL01 <- mkCs(0L, "Systemic Antineoplastic Agents (ATC L01 excl. celecoxib & topicals)",
              c(list(mkItem(21601387L, "ANTINEOPLASTIC AGENTS", "Drug", "ATC", TRUE, FALSE)),
                lapply(l01Excl, function(id) mkItem(id, "Non-systemic/Non-chemo L01 excl", "Drug", "RxNorm", TRUE, TRUE))))
addCoh(93061, "[Wave2] New Systemic Antineoplastic User excl. celecoxib nested in Malignancy age >= 18",
       buildDrugTarget(csL01, csMal, ageMin = 18L))

# ==============================================================================
# Compile ALL 61 cohorts via CirceR + zero-lookahead + 8-dialect translation
# ==============================================================================
findFutureWindows <- function(obj, path = "") {
  hits <- character(0)
  if (is.list(obj)) {
    if (!is.null(obj$StartWindow) && is.list(obj$StartWindow)) {
      sw <- obj$StartWindow; ew <- obj$EndWindow
      isOv <- is.list(ew) && is.list(ew$Start) && identical(as.integer(ew$Start$Days), 0L) &&
              identical(as.integer(ew$Start$Coeff), -1L) && is.null(ew$End$Days)
      isOv2 <- is.list(ew) && is.list(ew$End) && identical(as.integer(ew$End$Days), 0L) && isTRUE(ew$UseIndexEnd)
      if (!isOv && !isOv2 && is.list(sw$End)) {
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
  if (length(la) > 0L) stop(sprintf("FUTURE LOOK-AHEAD in %d (%s): %s", item$cohortId, item$cohortName, paste(la, collapse = ", ")))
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
  rows[[length(rows) + 1L]] <- data.frame(
    cohortId = item$cohortId, cohortName = item$cohortName,
    json = jtxt, sql = as.character(sql), stringsAsFactors = FALSE
  )
}
w2NewCoh <- do.call(rbind, rows)
w2NewCoh <- w2NewCoh[order(w2NewCoh$cohortId), ]
cat(sprintf("SUCCESS: Built, compiled (CirceR), zero-lookahead-verified, and 8-dialect-translated %d new Wave-2 cohorts!\n", nrow(w2NewCoh)))

# ==============================================================================
# Assemble all 53 Wave-2 Tasks (proactive TAR blanking applied!)
# ==============================================================================
w2Spec <- list(
  big6_cv_ami_discharge_to_recurrent_mi_stroke_3y            = c(93001L, 93002L,  15L, 1095L, 0L),
  big6_cv_carotid_stenosis_to_ischemic_stroke_3y             = c(93003L,    75L,  30L, 1095L, 1L),
  big6_cv_dvt_to_post_thrombotic_syndrome_2y                 = c( 1088L, 93004L,  90L,  730L, 1L),
  big6_cv_hf_outpatient_to_hf_hosp_1y                        = c(93005L,   938L,  15L,  365L, 0L),
  big6_cv_hf_to_vt_vf_cardiac_arrest_3y                      = c(93006L,   274L,  30L, 1095L, 1L),
  big6_cv_syncope_ed_to_arrhythmia_pacemaker_30d             = c(93007L, 93008L,   1L,   30L, 0L),
  big6_cv_cabg_discharge_to_readmit_30d                      = c(93009L,    23L,   1L,   30L, 0L),
  big6_cv_clti_revasc_to_major_amputation_1y                 = c(93010L,   999L,   1L,  365L, 1L),
  big6_mrgi_15_masld_nafld_to_cirrhosis_decompensation_5y    = c(93011L,   710L,  90L, 1825L, 1L),
  big6_mrgi_19_ibd_to_ibd_hospitalization_flare_1y           = c(  775L, 93012L,  30L,  365L, 0L),
  big6_idrs_nsaid_aki_hosp_90d                               = c(93013L,   898L,   1L,   90L, 0L),
  big6_idrs_nsaid_upper_gi_bleed_180d                        = c(93013L,    77L,   1L,  180L, 0L),
  big6_idrs_ppi_cdi_180d                                     = c(93014L,  1105L,   1L,  180L, 1L),
  big6_idrs_sga_vte_1y                                       = c(93015L,  1005L,   1L,  365L, 1L),
  big6_idrs_acei_angioedema_1y                               = c(93016L, 93017L,   1L,  365L, 0L),
  big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y    = c(91957L, 93018L,  30L, 1095L, 1L),
  big6_mrgi_05_prediabetes_to_incident_t2dm_3y               = c(93019L, 91957L,  30L, 1095L, 1L),
  big6_mrgi_07_bariatric_surgery_to_vte_30d                  = c(93020L,  1005L,   1L,   30L, 0L),
  big6_mrgi_03_t1dm_to_dka_hospitalization_180d              = c(93021L, 93022L,  15L,  180L, 0L),
  big6_np_first_seizure_to_epilepsy_2y                       = c(93023L,  1007L,  30L,  730L, 1L),
  big6_np_tbi_to_pte_2y                                      = c(93024L,  1007L,  15L,  730L, 1L),
  big6_onc_breast_ai_to_fracture_3y                          = c(93025L,   990L,   1L, 1095L, 0L),
  big6_onc_hematochezia_to_crc_1y                            = c(93026L,   790L,  15L,  365L, 1L),
  big6_onc_breast_trastuzumab_to_hf_1y                       = c(93027L,   938L,   1L,  365L, 1L),
  big6_onc_dlbcl_rchop_to_fn_180d                            = c(93028L, 93029L,   1L,  180L, 0L),
  big6_onc_prostate_adt_to_fracture_3y                       = c(93030L,   990L,   1L, 1095L, 0L),
  big6_onc_prostate_adt_to_mace_3y                           = c(93030L,   965L,   1L, 1095L, 1L),
  big6_onc_myeloma_to_serious_infection_1y                   = c(93031L,  1074L,   1L,  365L, 0L),
  big6_onc_ici_to_thyroid_dysfunction_1y                     = c(93032L, 93033L,   1L,  365L, 1L),
  big6_onc_itp_to_severe_bleeding_1y                         = c(93034L, 93035L,  15L,  365L, 0L),
  big6_surg_lumbar_surg_to_ssi_90d                           = c(93036L, 93037L,   1L,   90L, 0L),
  big6_np_schizophrenia_to_clozapine_trs_2y                  = c(93038L, 93039L,   1L,  730L, 1L),
  big6_mrgi_13_hemodialysis_to_major_bleeding_3y             = c(91930L, 93035L,  30L, 1095L, 0L),
  big6_idrs_copd_severe_exac_1y                              = c(93040L, 93041L,  15L,  365L, 0L),
  big6_idrs_osa_incident_af_5y                               = c(93042L,   405L,  30L, 1825L, 1L),
  big6_np_bzd_new_user_to_injurious_fall_180d                = c(93043L, 91931L,   1L,  180L, 0L),
  big6_np_oud_moud_to_overdose_1y                            = c(93044L, 92330L,  15L,  365L, 0L),
  big6_surg_ventral_hernia_to_ssi_30d                        = c(93045L, 93037L,   1L,   30L, 0L),
  big6_mrgi_06_gdm_to_postpartum_t2dm_3y                     = c(93046L, 91957L,  43L, 1095L, 1L),
  big6_idrs_delivery_smm_42d                                 = c(92433L, 93047L,   0L,   42L, 0L),
  big6_onc_scd_to_acute_chest_syndrome_1y                    = c(  768L, 93048L,  15L,  365L, 0L),
  big6_onc_scd_voc_to_readmission_30d                        = c(93049L,    23L,   1L,   30L, 0L),
  big6_idrs_peds_wheeze_eczema_asthma_5y                     = c(93050L,   334L,  90L, 1825L, 1L),
  big6_idrs_peds_asthma_severe_exac_1y                       = c(93051L, 93052L,  15L,  365L, 0L),
  big6_np_adhd_youth_to_sud_3y                               = c(93053L, 93054L,  30L, 1095L, 1L),
  big6_surg_bariatric_to_readmit_30d                         = c(93055L,    23L,   1L,   30L, 0L),
  big6_np_pd_to_dementia_3y                                  = c(93056L,   864L,  30L, 1095L, 1L),
  big6_np_mci_to_dementia_3y                                 = c(93057L,   864L,  30L, 1095L, 1L),
  big6_np_pd_to_hip_fracture_2y                              = c(93056L,   990L,  15L,  730L, 0L),
  big6_cv_hf_discharge_to_mortality_1y                       = c(93058L,    25L,   1L,  365L, 1L),
  big6_cv_pe_acute_to_mortality_30d                          = c(93059L,    25L,   0L,   30L, 1L),
  big6_onc_aml_to_mortality_1y                               = c(93060L,    25L,   1L,  365L, 1L),
  big6_onc_cancer_systemic_to_mortality_180d                 = c(93061L,    25L,   1L,  180L, 1L)
)
stopifnot(length(w2Spec) == 53L, all(names(w2Spec) %in% names(catById)))

w2Rows <- lapply(names(w2Spec), function(tid) {
  sp <- w2Spec[[tid]]
  m  <- catById[[tid]]
  data.frame(
    taskId = tid,
    group = m$domain,
    big6Tier = m$big6_tier,
    wave1Bucket = "WAVE2_ONE_IN_PL_CAUSAL",
    targetId = as.integer(sp[1]),
    outcomeId = as.integer(sp[2]),
    riskWindowStart = as.integer(sp[3]),
    riskWindowEnd = as.integer(sp[4]),
    outcomeKind = m$outcome_kind,
    removePriorOutcome = as.logical(sp[5]),
    targetDesc = m$target_desc,
    outcomeDesc = m$outcome_desc,
    stringsAsFactors = FALSE
  )
})
w2Tasks <- do.call(rbind, w2Rows)
w2Tasks <- w2Tasks[order(w2Tasks$big6Tier, w2Tasks$group, w2Tasks$taskId), ]
rownames(w2Tasks) <- NULL

# Gather any additional clean PL cohorts needed for Wave-2 that aren't already in pkg/inst/cohorts/
existingMeta <- read.csv(file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), stringsAsFactors = FALSE)
neededW2 <- sort(unique(c(w2Tasks$targetId, w2Tasks$outcomeId)))
missingPl <- setdiff(neededW2, c(existingMeta$cohortId, w2NewCoh$cohortId))
cat("Additional clean verbatim PL cohorts to add to pkg/inst/cohorts/:", paste(missingPl, collapse = ", "), "\n")
extraPl <- if (length(missingPl) > 0L) {
  d <- PhenotypeLibrary::getPlCohortDefinitionSet(missingPl)[, c("cohortId","cohortName","json","sql")]
  # Verify 8-dialect translation on every added PL cohort too!
  for (i in seq_len(nrow(d))) {
    for (dl in dialects) {
      r <- SqlRender::render(d$sql[i], cdm_database_schema="cdm", vocabulary_database_schema="cdm",
                             target_database_schema="scratch", results_database_schema="scratch",
                             target_cohort_table="ptc_test", target_cohort_id=d$cohortId[i], warnOnMissingParameters=FALSE)
      stopifnot(nzchar(SqlRender::translate(r, targetDialect=dl, tempEmulationSchema="scratch")))
    }
  }
  d
} else NULL

allAdd <- rbind(extraPl, w2NewCoh)
for (i in seq_len(nrow(allAdd))) {
  cid <- as.integer(allAdd$cohortId[i])
  writeLines(allAdd$json[i], file.path(root, "pkg/inst/cohorts/json", paste0(cid, ".json")), useBytes = TRUE)
  writeLines(allAdd$sql[i],  file.path(root, "pkg/inst/cohorts/sql",  paste0(cid, ".sql")),  useBytes = TRUE)
}

# Update CohortsToCreate.csv, wave2.csv, and waves.csv in pkg/inst/
meta <- existingMeta[!(existingMeta$cohortId %in% allAdd$cohortId), , drop = FALSE]
addMeta <- data.frame(
  cohortId = as.integer(allAdd$cohortId),
  cohortName = allAdd$cohortName,
  source = ifelse(allAdd$cohortId >= 93000L, "Wave2_Causal_Custom", "PhenotypeLibrary_v3.37.0"),
  wave = "wave2",
  stringsAsFactors = FALSE
)
meta <- rbind(meta, addMeta)
meta <- meta[order(meta$cohortId), ]
rownames(meta) <- NULL

t1a <- read.csv(file.path(root, "pkg/inst/tasks/wave1a.csv"), stringsAsFactors = FALSE)
t1b <- read.csv(file.path(root, "pkg/inst/tasks/wave1b.csv"), stringsAsFactors = FALSE)
t1c <- read.csv(file.path(root, "pkg/inst/tasks/wave1c.csv"), stringsAsFactors = FALSE)
t1  <- read.csv(file.path(root, "pkg/inst/tasks/wave1.csv"),  stringsAsFactors = FALSE)
c1a <- unique(c(t1a$targetId, t1a$outcomeId))
c1b <- unique(c(t1b$targetId, t1b$outcomeId))
c1c <- unique(c(t1c$targetId, t1c$outcomeId))
c2  <- unique(c(w2Tasks$targetId, w2Tasks$outcomeId))
meta$wave <- vapply(meta$cohortId, function(id) {
  ws <- c(if (id %in% c1a) "wave1a", if (id %in% c1b) "wave1b", if (id %in% c1c) "wave1c", if (id %in% c2) "wave2")
  paste(ws, collapse = ";")
}, character(1))

write.csv(meta,    file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), row.names = FALSE)
write.csv(w2Tasks, file.path(root, "pkg/inst/tasks/wave2.csv"),             row.names = FALSE)

waves <- data.frame(
  wave = c("wave1", "wave1c", "wave2", "wave1a", "wave1b"),
  title = c(
    "Wave-1 Complete Polished Big-Six Battery (44 Tasks)",
    "Wave-1C Prod-Screening Polish Rerun (18 Polished Tasks)",
    "Wave-2 ONE_IN_PL Big-Six Battery (53 Causal Tasks)",
    "Wave-1A Verbatim PhenotypeLibrary Clean Core (17 Tasks)",
    "Wave-1B Initial Repaired Causal PhenotypeLibrary Tasks (27 Tasks)"
  ),
  description = c(
    "Canonical 44-task Big-Six Wave-1 battery incorporating all Wave-1C fixes (0 look-ahead targets).",
    "Fast 18-task rerun covering only the Wave-1C cohort and TAR-blanking updates.",
    "53 ONE_IN_PL Big-Six tasks (39 6/6, 7 5/6 young/maternal, 3 5/6 geriatric, 4 3/6 death) with 61 new Athena-verified causal cohorts, 0 look-ahead, systemic oral drug routes, and proactive TAR blanking.",
    "Original 17 verbatim PhenotypeLibrary v3.37.0 tasks (historical baseline).",
    "Original 27 Wave-1B repaired tasks (historical baseline)."
  ),
  nTasks = c(nrow(t1), nrow(t1c), nrow(w2Tasks), nrow(t1a), nrow(t1b)),
  nCohorts = c(length(unique(c(t1$targetId, t1$outcomeId))), length(c1c), length(c2), length(c1a), length(c1b)),
  status = rep("ready", 5L),
  stringsAsFactors = FALSE
)
write.csv(waves, file.path(root, "pkg/inst/tasks/waves.csv"), row.names = FALSE)

outDir <- file.path(root, "data/us_big6_catalogue/wave2_one_in_pl")
dir.create(outDir, recursive = TRUE, showWarnings = FALSE)
write.csv(w2Tasks, file.path(outDir, "tasks_wave2.csv"), row.names = FALSE)
cat(sprintf("DONE! Bundled wave2 (%d tasks, %d unique cohorts) into pkg/inst/ -> %d total cohorts across 97 unique tasks!\n",
            nrow(w2Tasks), length(c2), nrow(meta)))
