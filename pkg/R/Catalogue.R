#' List Available Catalogue Screening Waves
#'
#' Returns the registry of versioned prediction-task waves bundled in the
#' `PredictionTaskCatalogue` package.
#'
#' @return A `data.frame` with columns `wave`, `title`, `description`,
#'   `nTasks`, `nCohorts`, and `status`.
#' @export
listCatalogueWaves <- function() {
  wavesFile <- system.file("tasks", "waves.csv", package = "PredictionTaskCatalogue")
  if (!nzchar(wavesFile) || !file.exists(wavesFile)) {
    stop("Bundled wave registry inst/tasks/waves.csv not found.", call. = FALSE)
  }
  utils::read.csv(wavesFile, stringsAsFactors = FALSE)
}

#' Load Prediction Tasks for a Catalogue Wave
#'
#' Loads the task specification table for a bundled screening wave (for example
#' `"wave1a"`, the 17 strictly causal verbatim PhenotypeLibrary tasks).
#'
#' @param wave Character scalar naming a wave returned by [listCatalogueWaves()]
#'   (default `"wave1"`, all 44 audited Wave-1A + Wave-1B tasks).
#' @param onlyTasks Optional character vector of `taskId` values to subset to.
#'
#' @return A `data.frame` of task definitions ready for [runCatalogueScreening()]
#'   and [runTaskDiagnosticsV3()].
#' @export
getCatalogueTasks <- function(wave = "wave1", onlyTasks = NULL) {
  stopifnot(is.character(wave), length(wave) == 1L, nzchar(wave))
  taskFile <- system.file("tasks", paste0(wave, ".csv"), package = "PredictionTaskCatalogue")
  if (!nzchar(taskFile) || !file.exists(taskFile)) {
    avail <- paste(listCatalogueWaves()$wave, collapse = ", ")
    stop(sprintf("Unknown wave '%s'. Available waves: %s", wave, avail), call. = FALSE)
  }
  tasks <- utils::read.csv(taskFile, stringsAsFactors = FALSE)
  reqCols <- c("taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "removePriorOutcome")
  missing <- setdiff(reqCols, names(tasks))
  if (length(missing) > 0L) {
    stop(sprintf("Wave '%s' task table is missing columns: %s", wave, paste(missing, collapse = ", ")),
         call. = FALSE)
  }
  tasks$targetId <- as.integer(tasks$targetId)
  tasks$outcomeId <- as.integer(tasks$outcomeId)
  tasks$riskWindowStart <- as.integer(tasks$riskWindowStart)
  tasks$riskWindowEnd <- as.integer(tasks$riskWindowEnd)
  tasks$removePriorOutcome <- as.logical(tasks$removePriorOutcome)

  if (!is.null(onlyTasks) && length(onlyTasks) > 0L) {
    unknown <- setdiff(onlyTasks, tasks$taskId)
    if (length(unknown) > 0L) {
      stop(sprintf("Unknown taskId(s) in wave '%s': %s", wave, paste(unknown, collapse = ", ")),
           call. = FALSE)
    }
    tasks <- tasks[tasks$taskId %in% onlyTasks, , drop = FALSE]
    rownames(tasks) <- NULL
  }
  tasks
}

#' Load Pre-Compiled Cohort Definitions for a Catalogue Wave
#'
#' Builds a `CohortGenerator`-compatible `cohortDefinitionSet` from the
#' pre-compiled OHDSI Circe SQL and JSON shipped under `inst/cohorts/`.
#' Requires neither `PhenotypeLibrary` nor `CirceR` at runtime.
#'
#' @param wave Character scalar naming a wave returned by [listCatalogueWaves()]
#'   (default `"wave1"`).
#' @param cohortIds Optional integer vector of cohort IDs to load; if `NULL`,
#'   loads all target and outcome cohorts referenced by `wave`.
#' @param onlyTasks Optional character vector of `taskId` values; when supplied
#'   and `cohortIds` is `NULL`, loads only cohorts required by those tasks.
#'
#' @return A `data.frame` with columns `cohortId`, `cohortName`, `json`, `sql`.
#' @export
getCatalogueCohorts <- function(wave = "wave1", cohortIds = NULL, onlyTasks = NULL) {
  metaFile <- system.file("cohorts", "CohortsToCreate.csv", package = "PredictionTaskCatalogue")
  if (!nzchar(metaFile) || !file.exists(metaFile)) {
    stop("Bundled cohort registry inst/cohorts/CohortsToCreate.csv not found.", call. = FALSE)
  }
  meta <- utils::read.csv(metaFile, stringsAsFactors = FALSE)
  meta$cohortId <- as.integer(meta$cohortId)

  if (is.null(cohortIds)) {
    tasks <- getCatalogueTasks(wave = wave, onlyTasks = onlyTasks)
    cohortIds <- sort(unique(c(tasks$targetId, tasks$outcomeId)))
  } else {
    cohortIds <- sort(unique(as.integer(cohortIds)))
  }

  missingIds <- setdiff(cohortIds, meta$cohortId)
  if (length(missingIds) > 0L) {
    stop(sprintf("Cohort ID(s) missing from inst/cohorts/: %s", paste(missingIds, collapse = ", ")),
         call. = FALSE)
  }

  subMeta <- meta[match(cohortIds, meta$cohortId), , drop = FALSE]
  readOne <- function(subdir, cid, ext) {
    p <- system.file("cohorts", subdir, paste0(cid, ".", ext), package = "PredictionTaskCatalogue")
    if (!nzchar(p) || !file.exists(p)) {
      stop(sprintf("Missing bundled cohort file inst/cohorts/%s/%d.%s", subdir, cid, ext), call. = FALSE)
    }
    paste(readLines(p, warn = FALSE, encoding = "UTF-8"), collapse = "\n")
  }

  data.frame(
    cohortId = subMeta$cohortId,
    cohortName = subMeta$cohortName,
    json = vapply(subMeta$cohortId, function(id) readOne("json", id, "json"), character(1)),
    sql = vapply(subMeta$cohortId, function(id) readOne("sql", id, "sql"), character(1)),
    stringsAsFactors = FALSE
  )
}

#' Assert Zero Small-Cell Privacy Violations Across Exported CSVs
#'
#' Scans one or more aggregate CSV files prior to zipping and aborts if any
#' count column contains an uncensored integer strictly between `0` and
#' `minCellCount`.
#'
#' @param files Character vector of CSV file paths to audit.
#' @param minCellCount Minimum permitted non-zero cell count (default `5L`).
#'
#' @return Invisibly returns `TRUE` when all files pass; otherwise throws an
#'   error listing offending files and columns.
#' @export
assertNoSmallCells <- function(files, minCellCount = 5L) {
  minCellCount <- as.integer(minCellCount)
  if (minCellCount <= 1L || length(files) == 0L) return(invisible(TRUE))

  skipPat <- "^(cohort_id|cohortId|target_id|targetId|outcome_id|outcomeId|concept_id|unit_concept_id|index_year|risk_window_start|risk_window_end|horizon_days|n_orphan_candidates|n_tasks|n_cohorts_requested|n_cohorts_failed|diagnostics_version|min_cell_count)$"
  nonCountPat <- "(pct|rate|ratio|auroc|median|mean|min_val|max_val|p05|p50|p95|seconds|elapsed)"
  violations <- character(0)

  for (f in files) {
    if (!file.exists(f) || !grepl("\\.csv$", f, ignore.case = TRUE)) next
    df <- tryCatch(utils::read.csv(f, stringsAsFactors = FALSE), error = function(e) NULL)
    if (is.null(df) || nrow(df) == 0L) next
    for (col in names(df)) {
      if (!is.numeric(df[[col]])) next
      if (grepl(skipPat, col) || grepl(nonCountPat, col, ignore.case = TRUE)) next
      vals <- df[[col]]
      bad <- !is.na(vals) & vals > 0 & vals < minCellCount & vals == floor(vals)
      if (any(bad)) {
        violations <- c(violations, sprintf("%s:%s (%d cells < %d)", basename(f), col, sum(bad), minCellCount))
      }
    }
  }
  if (length(violations) > 0L) {
    stop("Privacy gate blocked export! Small-cell violations detected: ",
         paste(violations, collapse = "; "), call. = FALSE)
  }
  invisible(TRUE)
}
