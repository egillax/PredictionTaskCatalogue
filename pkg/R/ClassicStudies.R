# Internal helper: resolve classic study ID or alias
.resolveClassicStudyId <- function(studyId) {
  stopifnot(is.character(studyId), length(studyId) == 1L, nzchar(studyId))
  raw <- tolower(trimws(studyId))
  studiesDf <- listClassicStudies()
  if (raw %in% studiesDf$studyId) return(raw)
  aliasMap <- c(
    reps_2018 = "reps_2018_depression",
    depression_2018 = "reps_2018_depression",
    seek_cover = "seek_cover_2022",
    cover = "seek_cover_2022",
    williams_2022 = "seek_cover_2022",
    reps_2020 = "reps_2020_afib_stroke",
    afib_stroke_2020 = "reps_2020_afib_stroke",
    reps_2021 = "reps_2021_ltfu_nausea",
    ltfu_2021 = "reps_2021_ltfu_nausea",
    walters = "john_2022_walters_dementia",
    walters_dementia = "john_2022_walters_dementia",
    john_2022 = "john_2022_walters_dementia"
  )
  if (raw %in% names(aliasMap)) return(unname(aliasMap[[raw]]))
  stop(
    sprintf(
      "Unknown classic study '%s'. Available studies: %s",
      studyId,
      paste(studiesDf$studyId, collapse = ", ")
    ),
    call. = FALSE
  )
}

#' List Bundled Classic OHDSI PatientLevelPrediction Studies
#'
#' Returns metadata for landmark published OHDSI `PatientLevelPrediction`
#' studies bundled separately from the 170-task canonical zero-lookahead
#' catalogue (`inst/classic_studies/studies.csv`). Published studies preserve
#' verbatim upstream Circe JSON definitions — including documented post-index
#' look-ahead criteria where present (`hasLookahead == TRUE`).
#'
#' @return A `data.frame` with columns `studyId`, `shortTitle`, `title`,
#'   `year`, `pmid`, `pmcid`, `doi`, `pattern`, `fidelity`, `hasLookahead`,
#'   `nTargets`, `nOutcomes`, `nPredictors`, `nTasks`, `repoUrl`, `license`,
#'   and `lookaheadSummary`.
#' @export
listClassicStudies <- function() {
  studiesFile <- system.file("classic_studies", "studies.csv", package = "PredictionTaskCatalogue")
  if (!nzchar(studiesFile) || !file.exists(studiesFile)) {
    stop("Bundled classic studies registry inst/classic_studies/studies.csv not found.", call. = FALSE)
  }
  df <- utils::read.csv(studiesFile, stringsAsFactors = FALSE)
  df$hasLookahead <- as.logical(df$hasLookahead)
  df$year <- as.integer(df$year)
  df$nTargets <- as.integer(df$nTargets)
  df$nOutcomes <- as.integer(df$nOutcomes)
  df$nPredictors <- as.integer(df$nPredictors)
  df$nTasks <- as.integer(df$nTasks)
  df
}

#' Load a Classic OHDSI Prediction Study Bundle
#'
#' Loads study metadata, published task settings, predictor (covariate) window
#' groups, and a `CohortGenerator`-ready `cohortDefinitionSet` (`$cohorts`) for
#' a landmark published OHDSI study. Kept separate from [getCatalogueTasks()]
#' so the main 170-task catalogue retains its strict zero-lookahead guarantee.
#'
#' @param studyId Classic study identifier (or alias) from [listClassicStudies()],
#'   e.g. `"reps_2018_depression"`, `"seek_cover_2022"`,
#'   `"reps_2020_afib_stroke"`, `"reps_2021_ltfu_nausea"`, or
#'   `"john_2022_walters_dementia"`.
#'
#' @return A named `list` with elements `study`, `tasks`, `predictorGroups`,
#'   and `cohorts` (a `CohortGenerator`-compatible `data.frame` containing
#'   `cohortId`, `cohortName`, `json`, `sql`, plus `key`, `role`, `publishedId`,
#'   `predictorGroup`, `windowStart`, `windowEnd`, and `hasLookahead`).
#' @export
getClassicStudy <- function(studyId) {
  sid <- .resolveClassicStudyId(studyId)
  manifestPath <- system.file("classic_studies", sid, "manifest.json", package = "PredictionTaskCatalogue")
  if (!nzchar(manifestPath) || !file.exists(manifestPath)) {
    stop(sprintf("Classic study manifest not found for '%s'.", sid), call. = FALSE)
  }
  raw <- jsonlite::fromJSON(manifestPath, simplifyVector = FALSE)

  readFile <- function(subdir, key, ext) {
    p <- system.file(
      "classic_studies", sid, "cohorts", subdir, paste0(key, ".", ext),
      package = "PredictionTaskCatalogue"
    )
    if (!nzchar(p) || !file.exists(p)) {
      stop(
        sprintf("Missing bundled classic study file inst/classic_studies/%s/cohorts/%s/%s.%s",
                sid, subdir, key, ext),
        call. = FALSE
      )
    }
    paste(readLines(p, warn = FALSE, encoding = "UTF-8"), collapse = "\n")
  }

  nullToNaInt <- function(x) if (is.null(x)) NA_integer_ else as.integer(x)
  nullToNaChr <- function(x) if (is.null(x)) NA_character_ else as.character(x)

  cohortsList <- raw$cohorts
  nC <- length(cohortsList)
  keys <- vapply(cohortsList, function(x) as.character(x$key), character(1))
  cids <- vapply(cohortsList, function(x) as.integer(x$cohort_id), integer(1))
  idByKey <- cids
  names(idByKey) <- keys

  cohortsDf <- data.frame(
    cohortId = cids,
    cohortName = vapply(cohortsList, function(x) as.character(x$cohort_name), character(1)),
    json = vapply(keys, function(k) readFile("json", k, "json"), character(1)),
    sql = vapply(keys, function(k) readFile("sql", k, "sql"), character(1)),
    key = keys,
    role = vapply(cohortsList, function(x) as.character(x$role), character(1)),
    publishedId = vapply(cohortsList, function(x) nullToNaInt(x$published_id), integer(1)),
    predictorGroup = vapply(cohortsList, function(x) nullToNaChr(x$predictor_group), character(1)),
    windowStart = vapply(cohortsList, function(x) nullToNaInt(x$window_start), integer(1)),
    windowEnd = vapply(cohortsList, function(x) nullToNaInt(x$window_end), integer(1)),
    hasLookahead = vapply(cohortsList, function(x) isTRUE(x$has_lookahead), logical(1)),
    lookaheadNote = vapply(cohortsList, function(x) as.character(if (is.null(x$lookahead_note)) "" else x$lookahead_note), character(1)),
    relatedCanonicalCohorts = vapply(cohortsList, function(x) {
      rc <- unlist(x$related_canonical_cohorts)
      if (length(rc) == 0L) "" else paste(as.integer(rc), collapse = ";")
    }, character(1)),
    stringsAsFactors = FALSE
  )
  rownames(cohortsDf) <- NULL

  pgList <- raw$predictor_groups
  if (length(pgList) > 0L) {
    predictorGroupsDf <- data.frame(
      name = vapply(pgList, function(g) as.character(g$name), character(1)),
      windowStart = vapply(pgList, function(g) nullToNaInt(g$window_start), integer(1)),
      windowEnd = vapply(pgList, function(g) nullToNaInt(g$window_end), integer(1)),
      cohortKeys = vapply(pgList, function(g) paste(unlist(g$cohort_keys), collapse = ";"), character(1)),
      cohortIds = vapply(pgList, function(g) paste(unname(idByKey[unlist(g$cohort_keys)]), collapse = ";"), character(1)),
      stringsAsFactors = FALSE
    )
  } else {
    predictorGroupsDf <- data.frame(
      name = character(0),
      windowStart = integer(0),
      windowEnd = integer(0),
      cohortKeys = character(0),
      cohortIds = character(0),
      stringsAsFactors = FALSE
    )
  }

  tasksList <- raw$tasks
  if (length(tasksList) > 0L) {
    tKeys <- vapply(tasksList, function(t) as.character(t$target_key), character(1))
    oKeys <- vapply(tasksList, function(t) as.character(t$outcome_key), character(1))
    tasksDf <- data.frame(
      taskId = vapply(tasksList, function(t) as.character(t$task_id), character(1)),
      targetKey = tKeys,
      outcomeKey = oKeys,
      targetId = unname(idByKey[tKeys]),
      outcomeId = unname(idByKey[oKeys]),
      riskWindowStart = vapply(tasksList, function(t) as.integer(t$risk_window_start), integer(1)),
      riskWindowEnd = vapply(tasksList, function(t) as.integer(t$risk_window_end), integer(1)),
      washoutDays = vapply(tasksList, function(t) as.integer(t$washout_days), integer(1)),
      firstEntryOnly = vapply(tasksList, function(t) isTRUE(t$first_entry_only), logical(1)),
      removePriorOutcome = vapply(tasksList, function(t) isTRUE(t$remove_prior_outcome), logical(1)),
      incompleteFollowUp = vapply(tasksList, function(t) as.character(t$incomplete_follow_up), character(1)),
      startDate = vapply(tasksList, function(t) nullToNaChr(t$start_date), character(1)),
      endDate = vapply(tasksList, function(t) nullToNaChr(t$end_date), character(1)),
      notes = vapply(tasksList, function(t) as.character(if (is.null(t$notes)) "" else t$notes), character(1)),
      stringsAsFactors = FALSE
    )
  } else {
    tasksDf <- data.frame(
      taskId = character(0),
      targetKey = character(0),
      outcomeKey = character(0),
      targetId = integer(0),
      outcomeId = integer(0),
      riskWindowStart = integer(0),
      riskWindowEnd = integer(0),
      washoutDays = integer(0),
      firstEntryOnly = logical(0),
      removePriorOutcome = logical(0),
      incompleteFollowUp = character(0),
      startDate = character(0),
      endDate = character(0),
      notes = character(0),
      stringsAsFactors = FALSE
    )
  }

  studyDf <- data.frame(
    studyId = as.character(raw$study_id),
    shortTitle = as.character(raw$short_title),
    title = as.character(raw$title),
    citation = as.character(raw$citation),
    year = as.integer(raw$year),
    pmid = as.character(raw$pmid),
    pmcid = as.character(raw$pmcid),
    doi = as.character(raw$doi),
    repoUrl = as.character(raw$repo_url),
    repoSha = as.character(raw$repo_sha),
    license = as.character(raw$license),
    fidelity = as.character(raw$fidelity),
    fidelityNotes = as.character(raw$fidelity_notes),
    pattern = as.character(raw$pattern),
    hasLookahead = isTRUE(raw$has_lookahead),
    lookaheadSummary = as.character(raw$lookahead_summary),
    nCohorts = as.integer(nC),
    stringsAsFactors = FALSE
  )

  list(
    study = studyDf,
    tasks = tasksDf,
    predictorGroups = predictorGroupsDf,
    cohorts = cohortsDf
  )
}

#' Load Pre-Compiled Cohort Definitions for a Classic OHDSI Study
#'
#' Convenience wrapper around [getClassicStudy()] returning a
#' `CohortGenerator`-ready `cohortDefinitionSet` `data.frame` containing target,
#' outcome, and (where defined) predictor cohorts for the requested study.
#'
#' @param studyId Classic study identifier (or alias) from [listClassicStudies()].
#' @param role Optional character vector of cohort roles to retain: any subset
#'   of `c("target", "outcome", "predictor")`. `NULL` returns all roles.
#'
#' @return A `data.frame` with columns `cohortId`, `cohortName`, `json`, `sql`,
#'   `key`, `role`, `publishedId`, `predictorGroup`, `windowStart`, `windowEnd`,
#'   `hasLookahead`, `lookaheadNote`, and `relatedCanonicalCohorts`.
#' @export
getClassicStudyCohorts <- function(studyId, role = NULL) {
  cohorts <- getClassicStudy(studyId)$cohorts
  if (!is.null(role)) {
    allowed <- c("target", "outcome", "predictor")
    bad <- setdiff(role, allowed)
    if (length(bad) > 0L) {
      stop(sprintf("Unknown role(s): %s. Choose from: %s",
                   paste(bad, collapse = ", "), paste(allowed, collapse = ", ")),
           call. = FALSE)
    }
    cohorts <- cohorts[cohorts$role %in% role, , drop = FALSE]
    rownames(cohorts) <- NULL
  }
  cohorts
}

#' Export Bundled Classic Study Cohort JSON/SQL Files and Manifests
#'
#' Writes pre-compiled OHDSI Circe JSON and SQL files for a classic OHDSI study
#' into `outDir` alongside `CohortsToCreate.csv`, `tasks_<studyId>.csv`, and
#' `manifest.json`.
#'
#' @param studyId Classic study identifier (or alias) from [listClassicStudies()].
#' @param outDir Destination directory (created if it does not exist).
#' @param role Optional character vector filtering cohort roles (`"target"`,
#'   `"outcome"`, `"predictor"`).
#' @param overwrite Logical; overwrite existing files in `outDir` (default `TRUE`).
#'
#' @return Invisibly returns a list with `outDir`, `manifestFile`, `tasksFile`,
#'   `cohortsFile`, `jsonFiles`, and `sqlFiles`.
#' @export
exportClassicStudyCohorts <- function(studyId, outDir, role = NULL, overwrite = TRUE) {
  stopifnot(is.character(outDir), length(outDir) == 1L, nzchar(outDir))
  sid <- .resolveClassicStudyId(studyId)
  st <- getClassicStudy(sid)
  cohorts <- getClassicStudyCohorts(sid, role = role)

  jsonDir <- file.path(outDir, "json")
  sqlDir  <- file.path(outDir, "sql")
  dir.create(jsonDir, recursive = TRUE, showWarnings = FALSE)
  dir.create(sqlDir,  recursive = TRUE, showWarnings = FALSE)

  jsonFiles <- character(nrow(cohorts))
  sqlFiles  <- character(nrow(cohorts))
  for (i in seq_len(nrow(cohorts))) {
    k <- cohorts$key[i]
    jf <- file.path(jsonDir, paste0(k, ".json"))
    sf <- file.path(sqlDir,  paste0(k, ".sql"))
    if (isTRUE(overwrite) || !file.exists(jf)) writeLines(cohorts$json[i], jf, useBytes = TRUE)
    if (isTRUE(overwrite) || !file.exists(sf)) writeLines(cohorts$sql[i],  sf, useBytes = TRUE)
    jsonFiles[i] <- jf
    sqlFiles[i]  <- sf
  }

  cohortsFile <- file.path(outDir, "CohortsToCreate.csv")
  utils::write.csv(
    data.frame(
      cohortId = cohorts$cohortId,
      publishedId = cohorts$publishedId,
      key = cohorts$key,
      role = cohorts$role,
      cohortName = cohorts$cohortName,
      predictorGroup = cohorts$predictorGroup,
      windowStart = cohorts$windowStart,
      windowEnd = cohorts$windowEnd,
      hasLookahead = cohorts$hasLookahead,
      jsonFile = file.path("json", paste0(cohorts$key, ".json")),
      sqlFile  = file.path("sql",  paste0(cohorts$key, ".sql")),
      stringsAsFactors = FALSE
    ),
    cohortsFile,
    row.names = FALSE
  )

  tasksFile <- NULL
  if (is.null(role) && nrow(st$tasks) > 0L) {
    tasksFile <- file.path(outDir, paste0("tasks_", sid, ".csv"))
    utils::write.csv(st$tasks, tasksFile, row.names = FALSE)
  }

  srcManifest <- system.file("classic_studies", sid, "manifest.json", package = "PredictionTaskCatalogue")
  manifestFile <- file.path(outDir, "manifest.json")
  if (isTRUE(overwrite) || !file.exists(manifestFile)) {
    file.copy(srcManifest, manifestFile, overwrite = TRUE)
  }

  invisible(list(
    outDir = normalizePath(outDir, mustWork = FALSE),
    manifestFile = manifestFile,
    tasksFile = tasksFile,
    cohortsFile = cohortsFile,
    jsonFiles = jsonFiles,
    sqlFiles = sqlFiles
  ))
}
