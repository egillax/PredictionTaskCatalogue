#!/usr/bin/env Rscript
# ==============================================================================
# build_self_contained_demographics.R
# Ensures EVERY target cohort across all 170 canonical tasks enforces its
# described Age (and Sex) eligibility directly inside its Circe JSON AND
# pre-compiled 8-dialect OHDSI SQL — zero hidden gotchas for Python or R users!
#
# Architecture:
#   - Stock OHDSI PhenotypeLibrary cohorts (< 90000) and dual-use cohorts (used
#     as both target and outcome) remain 100% untouched on disk for outcome use.
#   - Target roles needing an Age rule get clean derived `96xxx` cohorts
#     (byte-identical clinical logic + exact Age DemographicCriteriaList rule),
#     transparently recording provenance e.g. "Stock PhenotypeLibrary #405 (+ Age >= 18)".
#   - Pure target-only custom cohorts (#94xxx GP, #91xxx/#92xxx Wave 1, #95xxx
#     Hospital/ICU) receive the exact Age rule directly in their JSON + SQL.
#   - Zero changes to any cohort ID or TAR in the running `wave2c` polish wave!
#   - Adds machine-readable `minAge`, `maxAge`, `sex` columns to all task CSVs.
# ==============================================================================

library(jsonlite)
library(CirceR)
library(SqlRender)

root <- "/home/egill/github/PredictionTaskCatalogue"
jsonDir <- file.path(root, "pkg/inst/cohorts/json")
sqlDir  <- file.path(root, "pkg/inst/cohorts/sql")
taskDir <- file.path(root, "pkg/inst/tasks")

readJson <- function(cid) {
  jsonlite::fromJSON(file.path(jsonDir, paste0(cid, ".json")), simplifyVector = FALSE)
}

mkAgeDemo <- function(minAge = NULL, maxAge = NULL) {
  if (!is.null(minAge) && !is.null(maxAge)) {
    list(Age = list(Value = as.integer(minAge), Op = "bt", Extent = as.integer(maxAge)))
  } else if (!is.null(minAge)) {
    list(Age = list(Value = as.integer(minAge), Op = "gte"))
  } else if (!is.null(maxAge)) {
    list(Age = list(Value = as.integer(maxAge), Op = "lte"))
  } else {
    NULL
  }
}

ageLabel <- function(minAge = NULL, maxAge = NULL) {
  if (!is.null(minAge) && !is.null(maxAge)) sprintf("Age %d-%d", as.integer(minAge), as.integer(maxAge))
  else if (!is.null(minAge)) sprintf("Age >= %d", as.integer(minAge))
  else if (!is.null(maxAge)) sprintf("Age <= %d", as.integer(maxAge))
  else ""
}

# Inject Age demographic rule cleanly into a Circe JSON expression using the
# epidemiologically appropriate Circe placement:
#   - mode == "primary_criteria": puts Age directly on every PrimaryCriteria
#     criterion (e.g., ConditionOccurrence.Age) BEFORE PrimaryCriteriaLimit="First".
#     Required for episodic or prevalent/age-threshold cohorts (adult CAP #94001,
#     adult Asthma #94018, adult Zoster #94039, HTN >=40 #96771, established IBD
#     >=18 #96775) so adults with a childhood or pre-40 record are NOT dropped!
#   - mode == "auto":
#       * If AdditionalCriteria already has an Age rule (e.g., #1071 0..100),
#         update it in place (18..100).
#       * If PrimaryCriteriaLimit == "All" and not First-only (e.g., #96990
#         sentinel fracture >=50, #96405 AF, #94037 Women UTI), attach in
#         AdditionalCriteria so Age filters BEFORE QualifiedLimit = "First".
#       * Otherwise (true first-ever incident cohorts with First=TRUE or PC=First,
#         e.g., incident T2DM, CKD, MDD, PAD, Glioma), attach in InclusionRules so
#         first-ever onset is checked first (childhood-onset disease does not
#         masquerade as incident at age 18) and ATLAS gets clean attrition stats.
injectAgeCirce <- function(expr, minAge = NULL, maxAge = NULL, mode = "auto") {
  demo <- mkAgeDemo(minAge, maxAge)
  if (is.null(demo)) return(expr)
  lbl <- ageLabel(minAge, maxAge)

  if (identical(mode, "primary_criteria")) {
    # Remove any prior duplicate Age InclusionRule if re-running idempotently
    if (is.list(expr$InclusionRules) && length(expr$InclusionRules) > 0L) {
      expr$InclusionRules <- Filter(
        function(r) !grepl("^Demographic eligibility:", as.character(r$name %||% "")),
        expr$InclusionRules
      )
    }
    for (i in seq_along(expr$PrimaryCriteria$CriteriaList)) {
      critWrap <- expr$PrimaryCriteria$CriteriaList[[i]]
      domName <- names(critWrap)[1L]
      critWrap[[domName]]$Age <- demo$Age
      expr$PrimaryCriteria$CriteriaList[[i]] <- critWrap
    }
    return(expr)
  }

  # Special case: if AdditionalCriteria already has an Age rule (e.g. #1071 Age 0..100), update it in place!
  if (!is.null(expr$AdditionalCriteria) && is.list(expr$AdditionalCriteria$DemographicCriteriaList)) {
    for (i in seq_along(expr$AdditionalCriteria$DemographicCriteriaList)) {
      if (!is.null(expr$AdditionalCriteria$DemographicCriteriaList[[i]]$Age)) {
        expr$AdditionalCriteria$DemographicCriteriaList[[i]]$Age <- demo$Age
        return(expr)
      }
    }
  }

  pcType <- expr$PrimaryCriteria$PrimaryCriteriaLimit$Type
  isFirstCrit <- FALSE
  if (!is.null(expr$PrimaryCriteria$CriteriaList) && length(expr$PrimaryCriteria$CriteriaList) > 0L) {
    c0 <- expr$PrimaryCriteria$CriteriaList[[1L]][[1L]]
    if (is.list(c0) && isTRUE(c0$First)) isFirstCrit <- TRUE
  }

  if (identical(pcType, "All") && !isFirstCrit) {
    if (is.null(expr$AdditionalCriteria) || length(expr$AdditionalCriteria) == 0L) {
      expr$AdditionalCriteria <- list(
        Type = "ALL",
        CriteriaList = list(),
        DemographicCriteriaList = list(demo),
        Groups = list()
      )
    } else {
      if (is.null(expr$AdditionalCriteria$DemographicCriteriaList)) {
        expr$AdditionalCriteria$DemographicCriteriaList <- list()
      }
      # Never append Age directly to a Type == "ANY" AdditionalCriteria (that would turn AND into OR!).
      if (identical(expr$AdditionalCriteria$Type, "ANY")) {
        nCrit <- length(expr$AdditionalCriteria$CriteriaList %||% list())
        nGrp  <- length(expr$AdditionalCriteria$Groups %||% list())
        if (nCrit + nGrp <= 1L) {
          expr$AdditionalCriteria$Type <- "ALL"
        } else {
          origGroup <- expr$AdditionalCriteria
          expr$AdditionalCriteria <- list(
            Type = "ALL",
            CriteriaList = list(),
            DemographicCriteriaList = list(),
            Groups = list(origGroup)
          )
        }
      }
      # Avoid duplicate Age entry if re-run idempotently
      hasAge <- any(vapply(expr$AdditionalCriteria$DemographicCriteriaList, function(d) !is.null(d$Age), logical(1)))
      if (!hasAge) {
        expr$AdditionalCriteria$DemographicCriteriaList[[length(expr$AdditionalCriteria$DemographicCriteriaList) + 1L]] <- demo
      }
    }
  } else {
    if (is.null(expr$InclusionRules)) expr$InclusionRules <- list()
    hasRule <- any(vapply(expr$InclusionRules, function(r) grepl("^Demographic eligibility:", as.character(r$name %||% "")), logical(1)))
    if (!hasRule) {
      expr$InclusionRules[[length(expr$InclusionRules) + 1L]] <- list(
        name = paste0("Demographic eligibility: ", lbl),
        expression = list(
          Type = "ALL",
          CriteriaList = list(),
          DemographicCriteriaList = list(demo),
          Groups = list()
        )
      )
    }
  }
  expr
}
`%||%` <- function(a, b) if (is.null(a)) b else a

# Inject Age check directly into custom Hospital/ICU SQL templates (#95xxx, #96512)
# Uses portable OHDSI T-SQL (YEAR(dt) - _per.year_of_birth >= minAge) translated by SqlRender across all 8 dialects.
# Splits strictly on "INSERT INTO " so DELETE FROM ... WHERE and leading WITH CTEs are NEVER touched.
injectAgeCustomSql <- function(sqlText, minAge = 18L) {
  if (grepl("_per\\.year_of_birth", sqlText)) return(sqlText)
  m <- regexpr("INSERT INTO ", sqlText, fixed = TRUE)
  if (m[1] < 1L) stop("Could not find INSERT INTO in custom SQL template")
  prefix <- substr(sqlText, 1L, m[1] - 1L)
  body   <- substr(sqlText, m[1], nchar(sqlText))

  if (grepl("FROM @cdm_database_schema\\.visit_occurrence v\\b", body)) {
    dtExpr <- if (grepl("v\\.visit_end_date AS cohort_start_date", body)) {
      "v.visit_end_date"
    } else if (grepl("MIN\\(p\\.procedure_date\\) AS cohort_start_date", body)) {
      "p.procedure_date"
    } else if (grepl("MIN\\(d\\.drug_exposure_start_date\\) AS cohort_start_date", body)) {
      "d.drug_exposure_start_date"
    } else if (grepl("MIN\\(a\\.ev_dt\\) AS cohort_start_date", body)) {
      "a.ev_dt"
    } else {
      "v.visit_start_date"
    }
    body <- sub(
      "FROM @cdm_database_schema\\.visit_occurrence v\\b",
      "FROM @cdm_database_schema.visit_occurrence v\nJOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id",
      body
    )
    body <- sub(
      "WHERE ",
      sprintf("WHERE YEAR(%s) - _per.year_of_birth >= %d AND ", dtExpr, as.integer(minAge)),
      body, fixed = TRUE
    )
  } else if (grepl("FROM @cdm_database_schema\\.visit_detail vd\\b", body)) {
    dtExpr <- if (grepl("vd\\.visit_detail_end_date AS cohort_start_date", body)) {
      "vd.visit_detail_end_date"
    } else {
      "vd.visit_detail_start_date"
    }
    body <- sub(
      "FROM @cdm_database_schema\\.visit_detail vd\\b",
      "FROM @cdm_database_schema.visit_detail vd\nJOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id",
      body
    )
    body <- sub(
      "WHERE ",
      sprintf("WHERE YEAR(%s) - _per.year_of_birth >= %d AND ", dtExpr, as.integer(minAge)),
      body, fixed = TRUE
    )
  } else if (grepl("FROM @cdm_database_schema\\.visit_detail\\s*\\n", body)) {
    body <- gsub("\\bperson_id AS subject_id", "vd.person_id AS subject_id", body)
    body <- gsub("\\bvisit_detail_start_date\\b", "vd.visit_detail_start_date", body)
    body <- gsub("\\bvisit_detail_end_date\\b", "vd.visit_detail_end_date", body)
    body <- gsub("\\bvisit_detail_concept_id\\b", "vd.visit_detail_concept_id", body)
    body <- sub(
      "FROM @cdm_database_schema\\.visit_detail\\s*\\n",
      "FROM @cdm_database_schema.visit_detail vd\nJOIN @cdm_database_schema.person _per ON _per.person_id = vd.person_id\n",
      body
    )
    body <- sub(
      "WHERE ",
      sprintf("WHERE YEAR(vd.visit_detail_start_date) - _per.year_of_birth >= %d AND ", as.integer(minAge)),
      body, fixed = TRUE
    )
  } else {
    stop("Unrecognized custom SQL structure:\n", substr(sqlText, 1, 400))
  }
  paste0(prefix, body)
}

# Zero-lookahead verifier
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

verifyAndWrite <- function(cid, expr, customSql = NULL) {
  la <- findFutureWindows(expr)
  if (length(la) > 0L) stop(sprintf("FUTURE LOOK-AHEAD in #%d: %s", cid, paste(la, collapse = ", ")))
  jtxt <- as.character(jsonlite::toJSON(expr, auto_unbox = TRUE, null = "null"))
  sql <- if (!is.null(customSql)) {
    customSql
  } else {
    as.character(CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(jtxt), opts))
  }
  stopifnot(nzchar(sql))
  stopifnot(grepl("year_of_birth", sql, ignore.case = TRUE))
  for (dl in dialects) {
    r <- SqlRender::render(
      sql,
      cdm_database_schema = "cdm",
      vocabulary_database_schema = "cdm",
      target_database_schema = "scratch",
      results_database_schema = "scratch",
      target_cohort_table = "ptc_test",
      target_cohort_id = cid,
      warnOnMissingParameters = FALSE
    )
    tr <- SqlRender::translate(r, targetDialect = dl, tempEmulationSchema = "scratch")
    stopifnot(nzchar(tr))
  }
  writeLines(jtxt, file.path(jsonDir, paste0(cid, ".json")), useBytes = TRUE)
  writeLines(sql,  file.path(sqlDir,  paste0(cid, ".sql")),  useBytes = TRUE)
}

# ==============================================================================
# PART 1: Build 20 clean 96xxx Target Wrappers (keeps Stock PL & dual-use untouched!)
# ==============================================================================
wrappers <- list(
  list(newId = 96405L, baseId = 405L,   minAge = 18L, maxAge = NULL, name = "Atrial Fibrillation or Flutter (Stock PL #405, Age >= 18)",                    src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96071L, baseId = 1071L,  minAge = 18L, maxAge = 100L, name = "Adults at risk at start of year 2012-2022 (Stock PL #1071, Age 18-100)",       src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96020L, baseId = 1020L,  minAge = 18L, maxAge = NULL, name = "Major Depressive Disorder (Stock PL #1020, Age >= 18)",                        src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96986L, baseId = 986L,   minAge = 18L, maxAge = NULL, name = "Acute Pancreatitis Inpatient (Stock PL #986, Age >= 18)",                      src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96367L, baseId = 1367L,  minAge = 15L, maxAge = 64L,  name = "Stimulant Use Disorder (Stock PL #1367, Age 15-64)",                           src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96031L, baseId = 1031L,  minAge = 18L, maxAge = NULL, name = "Coronary Artery Disease (Stock PL #1031, Age >= 18)",                           src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96770L, baseId = 770L,   minAge = 18L, maxAge = NULL, name = "Essential Hypertension (Stock PL #770, Age >= 18)",                            src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96771L, baseId = 770L,   minAge = 40L, maxAge = NULL, name = "Essential Hypertension (Stock PL #770, Age >= 40)",                            src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96066L, baseId = 1066L,  minAge = 18L, maxAge = NULL, name = "Rheumatoid Arthritis on bDMARD (Stock PL #1066, Age >= 18)",                   src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96990L, baseId = 990L,   minAge = 50L, maxAge = NULL, name = "Sentinel Fragility Bone Fracture (Stock PL #990, Age >= 50)",                  src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96074L, baseId = 74L,    minAge = 18L, maxAge = NULL, name = "Intracerebral Hemorrhage (Stock PL #74, Age >= 18)",                           src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96571L, baseId = 571L,   minAge = 18L, maxAge = NULL, name = "Schizophrenia (Stock PL #571, Age >= 18)",                                     src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96333L, baseId = 333L,   minAge = 18L, maxAge = NULL, name = "Alcohol Use Disorder (Stock PL #333, Age >= 18)",                              src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96088L, baseId = 1088L,  minAge = 18L, maxAge = NULL, name = "Deep Vein Thrombosis (Stock PL #1088, Age >= 18)",                             src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  list(newId = 96775L, baseId = 775L,   minAge = 18L, maxAge = NULL, name = "Inflammatory Bowel Disease (Stock PL #775, Age >= 18)",                        src = "PhenotypeLibrary_v3.37.0_AgeFiltered"),
  # 4 dual-use custom causal cohorts (kept untouched as outcomes; target-only age clones here)
  list(newId = 96054L, baseId = 91054L, minAge = 0L,  maxAge = 5L,   name = "Pediatric First Febrile Seizure (Age 0-5, causal from PL #1054)",              src = "Wave1B_Repaired_Causal"),
  list(newId = 96924L, baseId = 91924L, minAge = 18L, maxAge = NULL, name = "Pure Chronic Kidney Disease excl. AKI/ATN (Age >= 18, from #91924)",           src = "Wave1C_Polished_Prod"),
  list(newId = 96930L, baseId = 91930L, minAge = 18L, maxAge = NULL, name = "Chronic Maintenance Hemodialysis (Age >= 18, causal from PL #930)",            src = "Wave1B_Repaired_Causal"),
  list(newId = 96957L, baseId = 91957L, minAge = 18L, maxAge = NULL, name = "Type 2 Diabetes Mellitus (Age >= 18, causal from PL #957)",                      src = "Wave1B_Repaired_Causal"),
  # 1 dual-use Hospital/ICU cohort (#95012 ICU admission used as both target & outcome)
  list(newId = 96512L, baseId = 95012L, minAge = 18L, maxAge = NULL, name = "Adult ICU Admission (Age >= 18, Visit-Anchored OHDSI SQL)",                    src = "Hospital_ICU_Visit_Anchored_SQL")
)

primaryCriteriaAgeIds <- c(96771L, 96775L, 94001L, 94018L, 94039L)

for (w in wrappers) {
  mode <- if (w$newId %in% primaryCriteriaAgeIds) "primary_criteria" else "auto"
  j <- injectAgeCirce(readJson(w$baseId), w$minAge, w$maxAge, mode = mode)
  if (w$newId == 96512L) {
    baseSql <- paste(readLines(file.path(sqlDir, "95012.sql"), warn = FALSE), collapse = "\n")
    csql <- injectAgeCustomSql(baseSql, w$minAge)
    verifyAndWrite(w$newId, j, customSql = csql)
  } else {
    verifyAndWrite(w$newId, j)
  }
}
cat(sprintf("PART 1 OK: Built & 8-dialect verified %d clean 96xxx target wrappers!\n", length(wrappers)))

# ==============================================================================
# PART 2: Update pure target-only custom Circe cohorts in place (GP + Wave1 + 4 ICU)
# ==============================================================================
circeTargetUpdates <- c(
  # 12 General Practice pure-target cohorts (all Age >= 18; #94037 keeps existing Female rule)
  94001L, 94006L, 94012L, 94018L, 94019L, 94027L, 94030L, 94032L, 94035L, 94037L, 94038L, 94039L,
  # 19 Wave-1 pure-target cohorts (all Age >= 18)
  91036L, 91072L, 91075L, 91350L, 91351L, 91362L, 91411L, 91576L, 91730L,
  91748L, 91789L, 91805L, 91813L, 91858L, 92007L, 92020L, 92026L, 92261L, 92301L,
  # 4 Hospital/ICU CirceR pure-target cohorts (all Age >= 18)
  95004L, 95006L, 95009L, 95027L
)
for (cid in circeTargetUpdates) {
  mode <- if (cid %in% primaryCriteriaAgeIds) "primary_criteria" else "auto"
  j <- injectAgeCirce(readJson(cid), 18L, NULL, mode = mode)
  verifyAndWrite(cid, j)
}
cat(sprintf("PART 2 OK: Updated & 8-dialect verified %d pure-target Circe cohorts!\n", length(circeTargetUpdates)))

# ==============================================================================
# PART 3: Update 23 pure target-only Hospital/ICU Custom SQL cohorts (#95xxx)
# ==============================================================================
icuCustomIds <- c(
  95001L, 95003L, 95007L, 95008L, 95010L, 95011L, 95013L, 95014L, 95015L, 95016L,
  95017L, 95019L, 95020L, 95021L, 95022L, 95023L, 95025L, 95026L, 95029L, 95032L,
  95036L, 95038L, 95041L
)
for (cid in icuCustomIds) {
  minA <- if (cid == 95029L) 40L else 18L
  j <- injectAgeCirce(readJson(cid), minA, NULL)
  origSql <- paste(readLines(file.path(sqlDir, paste0(cid, ".sql")), warn = FALSE), collapse = "\n")
  newSql <- injectAgeCustomSql(origSql, minA)
  verifyAndWrite(cid, j, customSql = newSql)
}
cat(sprintf("PART 3 OK: Updated & 8-dialect verified %d Hospital/ICU custom SQL targets!\n", length(icuCustomIds)))

# ==============================================================================
# PART 4: Update task CSVs with new 96xxx targetIds + explicit minAge/maxAge/sex
# ==============================================================================
# Helper: extract exact (minAge, maxAge, sex) from a target cohort's Circe JSON
extractDemo <- function(cid) {
  j <- readJson(cid)
  ages <- list()
  sexes <- character(0)
  walk <- function(x) {
    if (is.list(x)) {
      if (!is.null(x$Age) && is.list(x$Age)) ages[[length(ages) + 1L]] <<- x$Age
      if (!is.null(x$Gender) && is.list(x$Gender) && length(x$Gender) > 0L) {
        for (g in x$Gender) {
          nm <- toupper(as.character(g$CONCEPT_NAME %||% ""))
          if (nzchar(nm)) sexes <<- unique(c(sexes, nm))
        }
      }
      for (v in x) walk(v)
    }
  }
  `%||%` <- function(a, b) if (is.null(a)) b else a
  walk(j)
  minA <- NA_integer_; maxA <- NA_integer_
  if (length(ages) > 0L) {
    a <- ages[[1L]]
    op <- tolower(as.character(a$Op))
    if (op == "gte") minA <- as.integer(a$Value)
    else if (op == "gt") minA <- as.integer(a$Value) + 1L
    else if (op == "lte") maxA <- as.integer(a$Value)
    else if (op == "lt") maxA <- as.integer(a$Value) - 1L
    else if (op == "bt") { minA <- as.integer(a$Value); maxA <- as.integer(a$Extent) }
  }
  sexVal <- ""
  if (identical(sort(sexes), "FEMALE")) sexVal <- "female"
  else if (identical(sort(sexes), "MALE")) sexVal <- "male"
  list(minAge = minA, maxAge = maxA, sex = sexVal)
}

# Task-specific targetId remapping map (ONLY for tasks switching to a 96xxx wrapper)
taskRemap <- list(
  # General Practice
  af_to_mortality_1y                                      = list(tid = 96405L, prov = "Stock PhenotypeLibrary #405 (+ Age >= 18)"),
  adults_to_incident_af_6m                                = list(tid = 96071L, prov = "Stock PhenotypeLibrary #1071 (+ Age 18-100)"),
  depression_antidepressant_to_trd_1y                     = list(tid = 96020L, prov = "Stock PhenotypeLibrary #1020 (+ Age >= 18)"),
  # Hospital / ICU (only #95012 dual-use tasks remap to #96512)
  mimic_icu_to_mort_30d                                   = list(tid = 96512L),
  mimic_icu_to_vasopressor_7d                             = list(tid = 96512L),
  mimic_icu_to_mech_vent_7d                               = list(tid = 96512L),
  mimic_icu_to_aki_stage23_7d                             = list(tid = 96512L),
  # Wave 1
  big6_mrgi_17_acute_pancreatitis_to_mortality_30d        = list(tid = 96986L),
  big6_mrgi_14_incident_hemodialysis_to_mortality_1y      = list(tid = 96930L),
  big6_idrs_peds_febrile_seizure_recur_2y                 = list(tid = 96054L),
  big6_np_stimulant_ud_to_overdose_1y                     = list(tid = 96367L),
  big6_cv_af_no_hf_to_incident_hf_hosp_3y                 = list(tid = 96405L),
  big6_cv_cad_no_hf_to_incident_hf_hosp_3y                = list(tid = 96031L),
  big6_cv_htn_to_ischemic_stroke_3y                       = list(tid = 96770L),
  big6_mrgi_01_t2dm_to_lower_extremity_amputation_3y      = list(tid = 96957L),
  big6_mrgi_02_t2dm_to_severe_hypoglycemia_ed_ip_1y       = list(tid = 96957L),
  big6_surg_htn_adults_to_injurious_fall_1y               = list(tid = 96771L),
  big6_surg_ra_bdmard_to_serious_inf_1y                   = list(tid = 96066L),
  big6_surg_sentinel_fx_to_imminent_mof_2y                = list(tid = 96990L),
  big6_np_ich_to_late_seizure_2y                          = list(tid = 96074L),
  big6_np_schizophrenia_to_relapse_hosp_1y                = list(tid = 96571L),
  big6_mrgi_11_ckd_to_hospitalized_aki_1y                 = list(tid = 96924L),
  big6_mrgi_12_ckd_to_ascvd_mace_3y                       = list(tid = 96924L),
  big6_np_aud_to_alcoholic_cirrhosis_3y                   = list(tid = 96333L),
  # Wave 2 (ONLY 4 non-wave2c tasks; wave2c untouched!)
  big6_cv_dvt_to_post_thrombotic_syndrome_2y              = list(tid = 96088L),
  big6_mrgi_19_ibd_to_ibd_hospitalization_flare_1y        = list(tid = 96775L),
  big6_mrgi_04_t2dm_to_vision_threatening_dr_procedure_3y = list(tid = 96957L),
  big6_mrgi_13_hemodialysis_to_major_bleeding_3y          = list(tid = 96930L)
)

updateTaskFile <- function(waveName, applyRemap = TRUE) {
  p <- file.path(taskDir, paste0(waveName, ".csv"))
  df <- read.csv(p, stringsAsFactors = FALSE)
  if (applyRemap) {
    for (i in seq_len(nrow(df))) {
      tid <- df$taskId[i]
      if (tid %in% names(taskRemap)) {
        rm <- taskRemap[[tid]]
        df$targetId[i] <- rm$tid
        if (!is.null(rm$prov) && "targetProvenance" %in% names(df)) {
          df$targetProvenance[i] <- rm$prov
        }
      }
    }
  }
  demos <- lapply(df$targetId, extractDemo)
  df$minAge <- vapply(demos, function(x) x$minAge, integer(1))
  df$maxAge <- vapply(demos, function(x) x$maxAge, integer(1))
  df$sex    <- vapply(demos, function(x) x$sex,    character(1))
  write.csv(df, p, row.names = FALSE)
  df
}

df_gp  <- updateTaskFile("general_practice", TRUE)
df_icu <- updateTaskFile("hospital_icu",     TRUE)
df_w1  <- updateTaskFile("wave1",            TRUE)
df_w1c <- updateTaskFile("wave1c",           TRUE)
df_w2  <- updateTaskFile("wave2",            TRUE)
df_w2c <- updateTaskFile("wave2c",           FALSE) # untouched targetIds, just adds minAge/maxAge/sex!

# Verify wave2c targetIds did NOT change at all
stopifnot(all(df_w2c$targetId < 96000L))

# ==============================================================================
# PART 5: Update CohortsToCreate.csv, waves.csv, settings.csv
# ==============================================================================
meta <- read.csv(file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), stringsAsFactors = FALSE)
newIds <- vapply(wrappers, function(w) w$newId, integer(1))
meta <- meta[!(meta$cohortId %in% newIds), , drop = FALSE]
newMeta <- do.call(rbind, lapply(wrappers, function(w) {
  data.frame(cohortId = w$newId, cohortName = w$name, source = w$src, wave = "", stringsAsFactors = FALSE)
}))
meta <- rbind(meta, newMeta)
meta <- meta[order(meta$cohortId), ]
rownames(meta) <- NULL

# Recompute exact wave tags across all wave CSVs
waveMap <- list(
  general_practice = unique(c(df_gp$targetId,  df_gp$outcomeId)),
  hospital_icu     = unique(c(df_icu$targetId, df_icu$outcomeId)),
  wave1            = unique(c(df_w1$targetId,  df_w1$outcomeId)),
  wave1c           = unique(c(df_w1c$targetId, df_w1c$outcomeId)),
  wave2            = unique(c(df_w2$targetId,  df_w2$outcomeId)),
  wave2c           = unique(c(df_w2c$targetId, df_w2c$outcomeId)),
  wave1a           = unique(c(read.csv(file.path(taskDir, "wave1a.csv"))$targetId, read.csv(file.path(taskDir, "wave1a.csv"))$outcomeId)),
  wave1b           = unique(c(read.csv(file.path(taskDir, "wave1b.csv"))$targetId, read.csv(file.path(taskDir, "wave1b.csv"))$outcomeId))
)
meta$wave <- vapply(meta$cohortId, function(id) {
  ws <- names(waveMap)[vapply(waveMap, function(ids) id %in% ids, logical(1))]
  paste(ws, collapse = ";")
}, character(1))
write.csv(meta, file.path(root, "pkg/inst/cohorts/CohortsToCreate.csv"), row.names = FALSE)

# Update waves.csv nCohorts
waves <- read.csv(file.path(taskDir, "waves.csv"), stringsAsFactors = FALSE)
for (i in seq_len(nrow(waves))) {
  wn <- waves$wave[i]
  if (wn %in% names(waveMap)) waves$nCohorts[i] <- length(waveMap[[wn]])
}
write.csv(waves, file.path(taskDir, "waves.csv"), row.names = FALSE)

# Update settings.csv nCohorts
settings <- read.csv(file.path(taskDir, "settings.csv"), stringsAsFactors = FALSE)
gp_cross_ids <- unique(c(
  df_gp$targetId, df_gp$outcomeId,
  df_w1$targetId[grepl("general_practice", df_w1$settings)], df_w1$outcomeId[grepl("general_practice", df_w1$settings)],
  df_w2$targetId[grepl("general_practice", df_w2$settings)], df_w2$outcomeId[grepl("general_practice", df_w2$settings)]
))
claims_ids <- unique(c(df_w1$targetId, df_w1$outcomeId, df_w2$targetId, df_w2$outcomeId))
ehr_ids <- unique(c(
  df_w1$targetId[grepl("hospital_ehr", df_w1$settings)], df_w1$outcomeId[grepl("hospital_ehr", df_w1$settings)],
  df_w2$targetId[grepl("hospital_ehr", df_w2$settings)], df_w2$outcomeId[grepl("hospital_ehr", df_w2$settings)]
))
settings$nCohorts[settings$setting == "general_practice"] <- length(gp_cross_ids)
settings$nCohorts[settings$setting == "hospital_icu"]     <- length(waveMap$hospital_icu)
settings$nCohorts[settings$setting == "claims"]           <- length(claims_ids)
settings$nCohorts[settings$setting == "hospital_ehr"]     <- length(ehr_ids)
write.csv(settings, file.path(taskDir, "settings.csv"), row.names = FALSE)

cat(sprintf(
  "DONE: %d total cohorts | GP=%d coh (%d cross) | ICU=%d coh | W1=%d coh | W2=%d coh | W2C=%d coh | Claims=%d coh | EHR=%d coh\n",
  nrow(meta), length(waveMap$general_practice), length(gp_cross_ids),
  length(waveMap$hospital_icu), length(waveMap$wave1), length(waveMap$wave2),
  length(waveMap$wave2c), length(claims_ids), length(ehr_ids)
))
