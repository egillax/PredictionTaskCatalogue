#!/usr/bin/env Rscript
# ==============================================================================
# build_wave2c_polish.R
# Builds the 4 surgical Wave-2C cohort repairs exposed by live 6-database US
# screening (M1 index-code purity, M7 drug-route audit, and ICD-10 confounding)
# + constructs the 8-task `wave2c` polish rerun wave (16 unique cohorts) and
# updates the canonical 53-task `wave2` registry in pkg/inst/.
#
# Wave-2C cohort additions (#93062-#93065):
#   1. 93062: Pure Primary Immune Thrombocytopenia age >= 18
#             (excludes SNOMED descendants of 4103532 that leaked into #93034:
#              432881 Pancytopenia, 137829 Aplastic anemia, 4000065 drug-induced
#              thrombocytopenia/HIT, 440982 Wiskott-Aldrich, 4133984 alloimmune,
#              4133983 secondary autoimmune, AIDS/neonatal/aHUS/TTP/PFIT/SFTS).
#   2. 93063: New Oral Benzodiazepine User age >= 18
#             (drops 708298 midazolam [37-57% IV colonoscopy sedation] + excludes
#              all 35 non-oral RxNorm / RxNorm Extension injectable, rectal,
#              nasal, topical, buccal, and syringe forms across the 11 oral BZDs).
#   3. 93064: Major Lower-Extremity Amputation (AKA / BKA / Through-Knee / Hip)
#             (4219032 + ICD-10-PCS 0Y62..0Y6J major detachments, excluding all
#              minor toe/foot/metatarsal/ankle amputations, scar revisions, and
#              the 6 HCPCS prosthetic codes nested under SNOMED disarticulation).
#   4. 93065: True Sickle Cell Disease in ICD-10 Era (>= 2016-01-01)
#             (4213628 Sickling disorder due to hemoglobin S + descendants;
#              drops 432868 generic Hemoglobinopathy [75% dilution in PL#768]
#              and restricts index date >= 2016-01-01 to match ICD-10-only ACS).
#
# Plus 4 TAR-only blanking refinements (no cohort rebuild needed):
#   - big6_np_tbi_to_pte_2y:                           15..730  -> 30..730
#   - big6_cv_ami_discharge_to_recurrent_mi_stroke_3y: 15..1095 -> 30..1095
#   - big6_np_schizophrenia_to_clozapine_trs_2y:        1..730  -> 30..730
#   - big6_onc_hematochezia_to_crc_1y:                 15..365  -> 30..365
# ==============================================================================

library(jsonlite)
library(CirceR)
library(SqlRender)

root <- "/home/egill/github/PredictionTaskCatalogue"
readPkgJson <- function(cid) {
  jsonlite::fromJSON(
    file.path(root, "pkg/inst/cohorts/json", paste0(cid, ".json")),
    simplifyVector = FALSE
  )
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
  repaired[[as.character(id)]] <<- list(
    cohortId = as.integer(id),
    cohortName = name,
    expr = expr
  )
}

# ------------------------------------------------------------------------------
# 1. #93062: Pure Primary Immune Thrombocytopenia age >= 18 (replaces #93034)
# ------------------------------------------------------------------------------
j93062 <- readPkgJson(93034)
itpExcl <- list(
  c(432881L,   "Pancytopenia"),
  c(137829L,   "Aplastic anemia"),
  c(440982L,   "Wiskott-Aldrich syndrome"),
  c(4133984L,  "Alloimmune thrombocytopenia"),
  c(4000065L,  "Drug-induced immune thrombocytopenia"),
  c(4133983L,  "Secondary autoimmune thrombocytopenia"),
  c(4226905L,  "Thrombocytopenia with AIDS (acquired immunodeficiency syndrome)"),
  c(4172999L,  "Autoimmune neonatal thrombocytopenia"),
  c(1244936L,  "Atypical hemolytic uremic syndrome with complement gene abnormality"),
  c(4325091L,  "Periodic fever, immunodeficiency, thrombocytopenia syndrome"),
  c(36716406L, "Severe fever with thrombocytopenia syndrome"),
  c(4230266L,  "Autoimmune thrombotic thrombocytopenic purpura")
)
itpItems <- c(
  list(mkItem(4103532L, "Immune thrombocytopenia", "Condition", "SNOMED", TRUE, FALSE)),
  lapply(itpExcl, function(x) mkItem(as.integer(x[1]), x[2], "Condition", "SNOMED", TRUE, TRUE))
)
j93062$ConceptSets[[1L]] <- mkConceptSet(
  0L, "Pure Primary Immune Thrombocytopenia (excl. Pancytopenia/Aplastic/HIT)", itpItems
)
addCoh(
  93062L,
  "[Wave2C] Pure Primary Immune Thrombocytopenia age >= 18 (excl. Pancytopenia/Aplastic)",
  j93062
)

# ------------------------------------------------------------------------------
# 2. #93063: New Oral Benzodiazepine User age >= 18 (replaces #93043)
# ------------------------------------------------------------------------------
j93063 <- readPkgJson(93043)
oralBzdIngredients <- list(
  c(781039L, "alprazolam"),
  c(990678L, "chlordiazepoxide"),
  c(798874L, "clonazepam"),
  c(790253L, "clorazepate"),
  c(723013L, "diazepam"),
  c(748010L, "estazolam"),
  c(756349L, "flurazepam"),
  c(791967L, "lorazepam"),
  c(724816L, "oxazepam"),
  c(836715L, "temazepam"),
  c(704599L, "triazolam")
)
# Exclude all 32 non-oral Clinical Drug Forms + 3 RxNorm Extension diazepam syringe BDFs
nonOralBzdForms <- list(
  c(1236104L,  "temazepam Rectal Suppository", "RxNorm Extension"),
  c(1510860L,  "diazepam Prefilled Syringe", "RxNorm"),
  c(1734375L,  "diazepam Buccal Film", "RxNorm"),
  c(35865554L, "estazolam Injectable Solution", "RxNorm Extension"),
  c(36059068L, "clonazepam Buccal Film", "RxNorm Extension"),
  c(36259252L, "Clonazepam Topical Solution", "RxNorm Extension"),
  c(36272059L, "Alprazolam Topical Solution", "RxNorm Extension"),
  c(36881845L, "Diazepam Prefilled Syringe [Valium]", "RxNorm Extension"),
  c(36889544L, "clorazepate Injectable Solution", "RxNorm Extension"),
  c(36894439L, "Diazepam Injection", "RxNorm Extension"),
  c(37498511L, "diazepam Nasal Spray", "RxNorm"),
  c(40000858L, "lorazepam Injectable Solution", "RxNorm"),
  c(40023846L, "chlordiazepoxide Injectable Solution", "RxNorm"),
  c(40026125L, "clonazepam Injectable Solution", "RxNorm"),
  c(40035905L, "diazepam Enema", "RxNorm"),
  c(40035909L, "diazepam Injectable Solution", "RxNorm"),
  c(40035914L, "diazepam Injectable Suspension", "RxNorm"),
  c(40035932L, "diazepam Rectal Gel", "RxNorm"),
  c(40035938L, "diazepam Rectal Suppository", "RxNorm"),
  c(40148584L, "lorazepam Prefilled Syringe", "RxNorm"),
  c(40221325L, "diazepam Auto-Injector", "RxNorm"),
  c(40221328L, "diazepam Cartridge", "RxNorm"),
  c(40955085L, "Oxazepam Rectal Suppository", "RxNorm Extension"),
  c(40986287L, "butylscopolamine / Oxazepam Rectal Suppository", "RxNorm Extension"),
  c(41174432L, "Aminophylline / Chlordiazepoxide / Diphenhydramine Rectal Suppository", "RxNorm Extension"),
  c(42482168L, "Diazepam Prefilled Syringe [Diazemuls]", "RxNorm Extension"),
  c(42483269L, "Clonazepam Prefilled Syringe", "RxNorm Extension"),
  c(43144516L, "clorazepate Injectable Suspension", "RxNorm Extension"),
  c(43188936L, "Diazepam Prefilled Syringe [DIAZEPAM RENAUDIN]", "RxNorm Extension"),
  c(43515466L, "Clonazepam Injection", "RxNorm Extension"),
  c(43708095L, "Diazepam Rectal Solution", "RxNorm Extension"),
  c(44055947L, "Diazepam Intramuscular Solution", "RxNorm Extension"),
  c(44120442L, "Lorazepam Intramuscular Solution", "RxNorm Extension"),
  c(46287317L, "lorazepam Cartridge", "RxNorm"),
  c(46287371L, "lorazepam Injection", "RxNorm")
)
bzdItems <- c(
  lapply(oralBzdIngredients, function(x) mkItem(as.integer(x[1]), x[2], "Drug", "RxNorm", TRUE, FALSE)),
  lapply(nonOralBzdForms, function(x) mkItem(as.integer(x[1]), x[2], "Drug", x[3], TRUE, TRUE))
)
j93063$ConceptSets[[1L]] <- mkConceptSet(
  0L, "Oral Benzodiazepines (excl. midazolam & injectable/rectal/nasal forms)", bzdItems
)
addCoh(
  93063L,
  "[Wave2C] New Oral Benzodiazepine User age >= 18 (excl. IV midazolam sedation)",
  j93063
)

# ------------------------------------------------------------------------------
# 3. #93064: Major Lower-Extremity Amputation (AKA/BKA/Through-Knee/Hip)
#    Replaces PL#999 (which was 44% minor toe/metatarsal amputations)
# ------------------------------------------------------------------------------
majorAmpInc <- list(
  c(4219032L, "Amputation of lower limb", "SNOMED"),
  c(2871784L, "Detachment @ Hindquarter, Right", "ICD10PCS"),
  c(2815479L, "Detachment @ Hindquarter, Left", "ICD10PCS"),
  c(2845039L, "Detachment @ Hindquarter, Bilateral", "ICD10PCS"),
  c(2898474L, "Detachment @ Femoral Region, Right", "ICD10PCS"),
  c(2858313L, "Detachment @ Femoral Region, Left", "ICD10PCS"),
  c(2884898L, "Detachment @ Upper Leg, Right", "ICD10PCS"),
  c(2799833L, "Detachment @ Upper Leg, Left", "ICD10PCS"),
  c(2879557L, "Detachment @ Knee Region, Right", "ICD10PCS"),
  c(2815481L, "Detachment @ Knee Region, Left", "ICD10PCS"),
  c(2858314L, "Detachment @ Lower Leg, Right", "ICD10PCS"),
  c(2840511L, "Detachment @ Lower Leg, Left", "ICD10PCS")
)
majorAmpExcl <- list(
  # Minor foot / toe / metatarsal / ankle amputations
  c(4108565L,  "Amputation of the foot", "SNOMED"),
  c(4159766L,  "Amputation of toe", "SNOMED"),
  c(4054983L,  "Amputation through foot", "SNOMED"),
  c(4143797L,  "Amputation through metatarsal bones", "SNOMED"),
  c(4018719L,  "Midtarsal amputation of foot", "SNOMED"),
  c(4264289L,  "Amputation of ankle", "SNOMED"),
  c(2105451L,  "Amputation, ankle, through malleoli (Syme/Pirogoff)", "CPT4"),
  c(2006242L,  "Amputation of ankle through malleoli", "ICD9Proc"),
  c(2006229L,  "Amputation of toe", "ICD9Proc"),
  c(2006230L,  "Amputation through foot", "ICD9Proc"),
  c(2006231L,  "Disarticulation of ankle", "ICD9Proc"),
  c(2105804L,  "Amputation, foot; midtarsal", "CPT4"),
  c(2105805L,  "Amputation, foot; transmetatarsal", "CPT4"),
  c(2105806L,  "Amputation, metatarsal, with toe, single", "CPT4"),
  c(2105807L,  "Amputation, toe; metatarsophalangeal joint", "CPT4"),
  c(2105808L,  "Amputation, toe; interphalangeal joint", "CPT4"),
  # Secondary closure / scar revision
  c(2105449L,  "Amputation, leg, through tibia and fibula; secondary closure or scar revision", "CPT4"),
  c(2105222L,  "Amputation, thigh, through femur, any level; secondary closure or scar revision", "CPT4"),
  # HCPCS prosthetic device codes nested under SNOMED hip/knee disarticulation
  c(2719994L,  "Hip disarticulation prosthesis (HCPCS)", "HCPCS"),
  c(40217613L, "Hip disarticulation prosthesis (HCPCS deprecated)", "HCPCS"),
  c(2719984L,  "Hip disarticulation prosthesis canadian type (HCPCS)", "HCPCS"),
  c(2719985L,  "Hip disarticulation prosthesis tilt table (HCPCS)", "HCPCS"),
  c(2719990L,  "Knee disarticulation prosthesis (HCPCS deprecated)", "HCPCS"),
  c(40217611L, "Knee disarticulation prosthesis endoskeletal (HCPCS deprecated)", "HCPCS")
)
ampItems <- c(
  lapply(majorAmpInc,  function(x) mkItem(as.integer(x[1]), x[2], "Procedure", x[3], TRUE, FALSE)),
  lapply(majorAmpExcl, function(x) mkItem(as.integer(x[1]), x[2], "Procedure", x[3], TRUE, TRUE))
)
j93064 <- list(
  ConceptSets = list(
    mkConceptSet(0L, "Major Lower-Extremity Amputation (AKA/BKA/Knee/Hip; excl. toe/foot/prosthetics)", ampItems)
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(ProcedureOccurrence = list(CodesetId = 0L, ProcedureTypeExclude = FALSE))
    ),
    ObservationWindow = list(PriorDays = 0L, PostDays = 0L),
    PrimaryCriteriaLimit = list(Type = "All")
  ),
  QualifiedLimit = list(Type = "All"),
  ExpressionLimit = list(Type = "All"),
  InclusionRules = list(),
  EndStrategy = list(DateOffset = list(DateField = "StartDate", Offset = 14L)),
  CensoringCriteria = list(),
  CollapseSettings = list(CollapseType = "ERA", EraPad = 0L),
  CensorWindow = structure(list(), names = character(0))
)
addCoh(
  93064L,
  "[Wave2C] Major Lower-Extremity Amputation (AKA/BKA/Knee/Hip, excl. minor toe/foot)",
  j93064
)

# ------------------------------------------------------------------------------
# 4. #93065: True Sickle Cell Disease in ICD-10 Era (>= 2016-01-01)
#    Replaces PL#768 (which was 75% generic Hemoglobinopathy + pre-ICD-10)
# ------------------------------------------------------------------------------
j93065 <- list(
  ConceptSets = list(
    mkConceptSet(0L, "True Sickle Cell Disease (excl. generic Hemoglobinopathy & Sickle Cell Trait)", list(
      mkItem(4213628L, "Sickling disorder due to hemoglobin S", "Condition", "SNOMED", TRUE, FALSE),
      mkItem(25518L,   "Sickle cell trait", "Condition", "SNOMED", TRUE, TRUE)
    ))
  ),
  PrimaryCriteria = list(
    CriteriaList = list(
      list(ConditionOccurrence = list(
        CodesetId = 0L,
        OccurrenceStartDate = list(Value = "2016-01-01", Op = "gte"),
        ConditionTypeExclude = FALSE
      ))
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
addCoh(
  93065L,
  "[Wave2C] True Sickle Cell Disease ICD-10 Era (>=2016, excl. Hemoglobinopathy/Trait)",
  j93065
)

# ---- Verify zero look-ahead, compile via CirceR, verify all 8 dialects -------
findFutureWindows <- function(obj, path = "") {
  hits <- character(0)
  if (is.list(obj)) {
    if (!is.null(obj$StartWindow) && is.list(obj$StartWindow)) {
      sw <- obj$StartWindow
      ew <- obj$EndWindow
      isVisitOverlap <- is.list(ew) && is.list(ew$Start) &&
        identical(as.integer(ew$Start$Days), 0L) &&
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
    r <- SqlRender::render(
      sql,
      cdm_database_schema = "cdm",
      vocabulary_database_schema = "cdm",
      target_database_schema = "scratch",
      results_database_schema = "scratch",
      target_cohort_table = "ptc_test",
      target_cohort_id = item$cohortId,
      warnOnMissingParameters = FALSE
    )
    tr <- SqlRender::translate(r, targetDialect = dl, tempEmulationSchema = "scratch")
    stopifnot(nzchar(tr))
  }
  if (item$cohortId == 93065L) {
    stopifnot(grepl("2016", sql))
  }
  rows[[length(rows) + 1L]] <- data.frame(
    cohortId = item$cohortId,
    cohortName = item$cohortName,
    json = jtxt,
    sql = as.character(sql),
    stringsAsFactors = FALSE
  )
}
w2cCoh <- do.call(rbind, rows)
w2cCoh <- w2cCoh[order(w2cCoh$cohortId), ]
cat(sprintf("SUCCESS: Built, compiled, zero-lookahead-verified, and 8-dialect-translated %d Wave-2C cohorts!\n", nrow(w2cCoh)))

# ---- Write the 4 new cohorts into pkg/inst/cohorts/ --------------------------
for (i in seq_len(nrow(w2cCoh))) {
  cid <- as.integer(w2cCoh$cohortId[i])
  writeLines(w2cCoh$json[i], file.path(root, "pkg/inst/cohorts/json", paste0(cid, ".json")), useBytes = TRUE)
  writeLines(w2cCoh$sql[i],  file.path(root, "pkg/inst/cohorts/sql",  paste0(cid, ".sql")),  useBytes = TRUE)
}

# ---- Update canonical wave2.csv + create wave2c.csv (8 polish tasks) ---------
w2 <- read.csv(file.path(root, "pkg/inst/tasks/wave2.csv"), stringsAsFactors = FALSE)
polishSpec <- list(
  # 4 cohort rebuilds (+ TAR 1->15d for CLTI major amputation)
  big6_onc_itp_to_severe_bleeding_1y             = list(targetId  = 93062L, rws = 15L),
  big6_np_bzd_new_user_to_injurious_fall_180d    = list(targetId  = 93063L, rws = 1L),
  big6_cv_clti_revasc_to_major_amputation_1y     = list(outcomeId = 93064L, rws = 15L),
  big6_onc_scd_to_acute_chest_syndrome_1y        = list(targetId  = 93065L, rws = 15L),
  # 4 TAR-only blanking refinements
  big6_np_tbi_to_pte_2y                          = list(rws = 30L),
  big6_cv_ami_discharge_to_recurrent_mi_stroke_3y = list(rws = 30L),
  big6_np_schizophrenia_to_clozapine_trs_2y      = list(rws = 30L),
  big6_onc_hematochezia_to_crc_1y                = list(rws = 30L)
)
stopifnot(length(polishSpec) == 8L, all(names(polishSpec) %in% w2$taskId))

for (i in seq_len(nrow(w2))) {
  tid <- w2$taskId[i]
  if (tid %in% names(polishSpec)) {
    sp <- polishSpec[[tid]]
    if (!is.null(sp$targetId))  w2$targetId[i]        <- sp$targetId
    if (!is.null(sp$outcomeId)) w2$outcomeId[i]       <- sp$outcomeId
    if (!is.null(sp$rws))       w2$riskWindowStart[i] <- sp$rws
    w2$wave1Bucket[i] <- "WAVE2C_POLISH_RERUN"
    # Clear validatedDatabases until Wave-2C screening confirms updated cohort/TAR
    w2$validatedDatabases[i] <- ""
  }
}
w2c <- w2[w2$taskId %in% names(polishSpec), , drop = FALSE]
rownames(w2c) <- NULL

# Update CohortsToCreate.csv (preserving all existing cohorts + adding 93062-93065)
meta <- read.csv(file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), stringsAsFactors = FALSE)
meta <- meta[!(meta$cohortId %in% w2cCoh$cohortId), , drop = FALSE]
newMeta <- data.frame(
  cohortId = as.integer(w2cCoh$cohortId),
  cohortName = w2cCoh$cohortName,
  source = "Wave2C_Polish_Prod",
  wave = "wave2;wave2c",
  stringsAsFactors = FALSE
)
meta <- rbind(meta, newMeta)
meta <- meta[order(meta$cohortId), ]
rownames(meta) <- NULL

# Ensure wave2c membership tag is accurately appended on all 16 cohorts used by wave2c
c2c <- unique(c(w2c$targetId, w2c$outcomeId))
c2  <- unique(c(w2$targetId,  w2$outcomeId))
for (i in seq_len(nrow(meta))) {
  cid <- meta$cohortId[i]
  ws <- strsplit(meta$wave[i], ";", fixed = TRUE)[[1]]
  ws <- ws[nzchar(ws)]
  if (cid %in% c2  && !("wave2"  %in% ws)) ws <- c(ws, "wave2")
  if (cid %in% c2c && !("wave2c" %in% ws)) ws <- c(ws, "wave2c")
  meta$wave[i] <- paste(ws, collapse = ";")
}

write.csv(meta, file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), row.names = FALSE)
write.csv(w2,   file.path(root, "pkg/inst/tasks/wave2.csv"),             row.names = FALSE)
write.csv(w2c,  file.path(root, "pkg/inst/tasks/wave2c.csv"),            row.names = FALSE)

# Update waves.csv (insert/update wave2c cleanly alongside wave1c)
waves <- read.csv(file.path(root, "pkg/inst/tasks/waves.csv"), stringsAsFactors = FALSE)
waves <- waves[waves$wave != "wave2c", , drop = FALSE]
# Update wave2 cohort count
waves$nCohorts[waves$wave == "wave2"] <- length(c2)
w2cRow <- data.frame(
  wave = "wave2c",
  title = "Claims & Hospital EHR — Wave 2 Polish Rerun (8 Tasks)",
  description = "Fast 8-task rerun covering 4 refined cohorts (pure primary ITP #93062, oral benzodiazepines #93063, major AKA/BKA amputation #93064, ICD-10 true SCD #93065) and 4 TAR-start updates (~10-15 min/DB).",
  nTasks = nrow(w2c),
  nCohorts = length(c2c),
  status = "ready",
  stringsAsFactors = FALSE
)
# Place wave2c right after wave1c
idx1c <- which(waves$wave == "wave1c")
if (length(idx1c) == 1L) {
  waves <- rbind(waves[seq_len(idx1c), , drop = FALSE], w2cRow, waves[(idx1c + 1L):nrow(waves), , drop = FALSE])
} else {
  waves <- rbind(waves, w2cRow)
}
rownames(waves) <- NULL
write.csv(waves, file.path(root, "pkg/inst/tasks/waves.csv"), row.names = FALSE)

# Update settings.csv cohort counts for claims and hospital_ehr
t_w1 <- read.csv(file.path(root, "pkg/inst/tasks/wave1.csv"), stringsAsFactors = FALSE)
settings <- read.csv(file.path(root, "pkg/inst/tasks/settings.csv"), stringsAsFactors = FALSE)
claims_cohs <- unique(c(t_w1$targetId, t_w1$outcomeId, w2$targetId, w2$outcomeId))
ehr_w1 <- t_w1[grepl("hospital_ehr", t_w1$settings), , drop = FALSE]
ehr_w2 <- w2[grepl("hospital_ehr", w2$settings), , drop = FALSE]
ehr_cohs <- unique(c(ehr_w1$targetId, ehr_w1$outcomeId, ehr_w2$targetId, ehr_w2$outcomeId))
settings$nCohorts[settings$setting == "claims"] <- length(claims_cohs)
settings$nCohorts[settings$setting == "hospital_ehr"] <- length(ehr_cohs)
write.csv(settings, file.path(root, "pkg/inst/tasks/settings.csv"), row.names = FALSE)

cat(sprintf(
  "Updated pkg/inst/: %d total cohorts | wave2=%d tasks (%d coh) | wave2c=%d tasks (%d coh) | claims=%d coh | hospital_ehr=%d coh\n",
  nrow(meta), nrow(w2), length(c2), nrow(w2c), length(c2c), length(claims_cohs), length(ehr_cohs)
))
