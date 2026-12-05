# Internal helper: resolve canonical care-setting aliases
.resolveSetting <- function(setting) {
  s <- tolower(trimws(setting))
  if (identical(s, "big6")) return("claims")
  settingsDf <- listCatalogueSettings()
  if (s %in% settingsDf$setting) return(s)
  for (i in seq_len(nrow(settingsDf))) {
    als <- tolower(trimws(strsplit(settingsDf$aliases[i], ";", fixed = TRUE)[[1]]))
    if (s %in% als) return(settingsDf$setting[i])
  }
  stop(
    sprintf("Unknown care setting '%s'. Available settings: %s",
            setting, paste(settingsDf$setting, collapse = ", ")),
    call. = FALSE
  )
}

# Internal helper: resolve wave aliases (e.g. "ipci" / "gp" / "primary_care" -> "general_practice")
.resolveWave <- function(wave) {
  w <- tolower(trimws(wave))
  wavesDf <- listCatalogueWaves()
  if (w %in% wavesDf$wave) return(w)
  aliasMap <- c(
    ipci = "general_practice",
    gp = "general_practice",
    primary_care = "general_practice",
    mimic = "hospital_icu",
    icu = "hospital_icu",
    inpatient_icu = "hospital_icu"
  )
  if (w %in% names(aliasMap)) return(unname(aliasMap[[w]]))
  stop(
    sprintf("Unknown wave '%s'. Available waves: %s",
            wave, paste(wavesDf$wave, collapse = ", ")),
    call. = FALSE
  )
}

#' List Available Clinical Care Settings
#'
#' Returns the canonical care-setting taxonomy (`general_practice`,
#' `hospital_icu`, `claims`, `hospital_ehr`) bundled in `PredictionTaskCatalogue`,
#' including accepted aliases, task/cohort counts, and empirically validated databases.
#'
#' @return A `data.frame` with columns `setting`, `title`, `aliases`,
#'   `primaryWaves`, `validatedOn`, `nTasks`, `nCohorts`, and `description`.
#' @export
listCatalogueSettings <- function() {
  settingsFile <- system.file("tasks", "settings.csv", package = "PredictionTaskCatalogue")
  if (!nzchar(settingsFile) || !file.exists(settingsFile)) {
    stop("Bundled setting registry inst/tasks/settings.csv not found.", call. = FALSE)
  }
  utils::read.csv(settingsFile, stringsAsFactors = FALSE)
}

#' List Available Catalogue Waves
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

# Internal helper: read a single wave CSV with typed standard columns
.readWaveTasks <- function(waveName) {
  taskFile <- system.file("tasks", paste0(waveName, ".csv"), package = "PredictionTaskCatalogue")
  if (!nzchar(taskFile) || !file.exists(taskFile)) {
    avail <- paste(listCatalogueWaves()$wave, collapse = ", ")
    stop(sprintf("Unknown wave '%s'. Available waves: %s", waveName, avail), call. = FALSE)
  }
  tasks <- utils::read.csv(taskFile, stringsAsFactors = FALSE)
  reqCols <- c("taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "removePriorOutcome")
  missing <- setdiff(reqCols, names(tasks))
  if (length(missing) > 0L) {
    stop(sprintf("Wave '%s' task table is missing columns: %s", waveName, paste(missing, collapse = ", ")),
         call. = FALSE)
  }
  tasks$targetId <- as.integer(tasks$targetId)
  tasks$outcomeId <- as.integer(tasks$outcomeId)
  tasks$riskWindowStart <- as.integer(tasks$riskWindowStart)
  tasks$riskWindowEnd <- as.integer(tasks$riskWindowEnd)
  tasks$removePriorOutcome <- as.logical(tasks$removePriorOutcome)
  tasks
}

#' Load Prediction Tasks by Care Setting or Catalogue Wave
#'
#' Loads the task specification table for a clinical care setting
#' (`"general_practice"`, `"hospital_icu"`, `"claims"`, `"hospital_ehr"`) or a
#' bundled wave (`"general_practice"`, `"hospital_icu"`, `"wave1"`, `"wave2"`,
#' `"wave1c"`). Legacy aliases such as `"ipci"`, `"gp"`, `"primary_care"`, and
#' `"icu"` are accepted transparently.
#'
#' @param wave Optional wave name (or alias) from [listCatalogueWaves()].
#'   Defaults to `"wave1"` when both `wave` and `setting` are `NULL`.
#' @param onlyTasks Optional character vector of `taskId` values to subset to.
#' @param setting Optional clinical care setting from [listCatalogueSettings()]
#'   (e.g., `"general_practice"`, `"hospital_icu"`, `"claims"`, `"hospital_ehr"`).
#'   When provided and `wave` is `NULL`, returns all canonical tasks applicable
#'   to that care setting.
#' @param domain Optional clinical domain filter (case-insensitive exact match).
#' @param grade Optional literature precedent grade filter (e.g., `"A"`, `"B"`).
#'
#' @return A `data.frame` of task definitions ready for [runCatalogueScreening()]
#'   and [runTaskDiagnosticsV3()].
#' @export
getCatalogueTasks <- function(wave = NULL,
                              onlyTasks = NULL,
                              setting = NULL,
                              domain = NULL,
                              grade = NULL) {
  if (!is.null(setting)) {
    canonSetting <- .resolveSetting(setting)
    if (!is.null(wave)) {
      tasks <- .readWaveTasks(.resolveWave(wave))
      if ("settings" %in% names(tasks)) {
        keep <- grepl(paste0("(^|;)", canonSetting, "(;|$)"), tasks$settings)
        tasks <- tasks[keep, , drop = FALSE]
      }
    } else {
      # Gather across canonical waves in priority order, preserving full columns when 1 wave matches
      canonWaves <- c("general_practice", "hospital_icu", "wave1", "wave2")
      parts <- list()
      for (cw in canonWaves) {
        df <- .readWaveTasks(cw)
        if ("settings" %in% names(df)) {
          keep <- grepl(paste0("(^|;)", canonSetting, "(;|$)"), df$settings)
          df <- df[keep, , drop = FALSE]
          if (nrow(df) > 0L) {
            df$wave <- cw
            parts[[cw]] <- df
          }
        }
      }
      if (length(parts) == 1L) {
        tasks <- parts[[1L]]
      } else {
        commonCols <- c("wave", "taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd",
                        "removePriorOutcome", "outcomeKind", "domain", "settings", "validatedDatabases",
                        "targetDesc", "outcomeDesc")
        normParts <- lapply(parts, function(df) {
          for (col in commonCols) {
            if (!col %in% names(df)) df[[col]] <- NA_character_
          }
          df[, commonCols, drop = FALSE]
        })
        tasks <- do.call(rbind, normParts)
        tasks <- tasks[!duplicated(tasks$taskId), , drop = FALSE]
      }
    }
  } else {
    waveArg <- if (is.null(wave)) "wave1" else wave
    stopifnot(is.character(waveArg), length(waveArg) == 1L, nzchar(waveArg))
    # Allow passing a setting name like "claims" or "hospital_ehr" as first positional arg too
    settingsDf <- listCatalogueSettings()
    wLow <- tolower(trimws(waveArg))
    allSettingNames <- c(settingsDf$setting, unlist(strsplit(settingsDf$aliases, ";", fixed = TRUE)))
    wavesDf <- listCatalogueWaves()
    if (!(wLow %in% wavesDf$wave) && !(wLow %in% c("ipci", "gp", "primary_care", "mimic", "icu", "inpatient_icu")) &&
        (wLow %in% tolower(trimws(allSettingNames)))) {
      return(getCatalogueTasks(wave = NULL, onlyTasks = onlyTasks, setting = waveArg, domain = domain, grade = grade))
    }
    tasks <- .readWaveTasks(.resolveWave(waveArg))
  }

  if (!is.null(domain) && nzchar(domain) && "domain" %in% names(tasks)) {
    tasks <- tasks[tolower(tasks$domain) == tolower(domain), , drop = FALSE]
  }
  if (!is.null(grade) && nzchar(grade) && "precedentGrade" %in% names(tasks)) {
    tasks <- tasks[toupper(tasks$precedentGrade) %in% toupper(grade), , drop = FALSE]
  }

  if (!is.null(onlyTasks) && length(onlyTasks) > 0L) {
    unknown <- setdiff(onlyTasks, tasks$taskId)
    if (length(unknown) > 0L) {
      scope <- if (!is.null(setting)) paste0("setting '", setting, "'") else paste0("wave '", if (is.null(wave)) "wave1" else wave, "'")
      stop(sprintf("Unknown taskId(s) in %s: %s", scope, paste(unknown, collapse = ", ")),
           call. = FALSE)
    }
    tasks <- tasks[tasks$taskId %in% onlyTasks, , drop = FALSE]
  }
  rownames(tasks) <- NULL
  tasks
}

#' Load Pre-Compiled Cohort Definitions for a Care Setting or Catalogue Wave
#'
#' Builds a `CohortGenerator`-compatible `cohortDefinitionSet` from the
#' pre-compiled OHDSI Circe SQL and JSON shipped under `inst/cohorts/`.
#' Requires neither `PhenotypeLibrary` nor `CirceR` at runtime.
#'
#' @param wave Optional wave name from [listCatalogueWaves()] (default `"wave1"`
#'   when both `wave` and `setting` are `NULL`).
#' @param cohortIds Optional integer vector of cohort IDs to load; if `NULL`,
#'   loads all target and outcome cohorts referenced by `wave` / `setting`.
#' @param onlyTasks Optional character vector of `taskId` values; when supplied
#'   and `cohortIds` is `NULL`, loads only cohorts required by those tasks.
#' @param setting Optional clinical care setting from [listCatalogueSettings()].
#'
#' @return A `data.frame` with columns `cohortId`, `cohortName`, `json`, `sql`.
#' @export
getCatalogueCohorts <- function(wave = NULL, cohortIds = NULL, onlyTasks = NULL, setting = NULL) {
  metaFile <- system.file("cohorts", "CohortsToCreate.csv", package = "PredictionTaskCatalogue")
  if (!nzchar(metaFile) || !file.exists(metaFile)) {
    stop("Bundled cohort registry inst/cohorts/CohortsToCreate.csv not found.", call. = FALSE)
  }
  meta <- utils::read.csv(metaFile, stringsAsFactors = FALSE)
  meta$cohortId <- as.integer(meta$cohortId)

  if (is.null(cohortIds)) {
    tasks <- getCatalogueTasks(wave = wave, onlyTasks = onlyTasks, setting = setting)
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

#' Export Bundled Cohort JSON/SQL Files and Task Manifest to a Directory
#'
#' Writes the pre-compiled OHDSI Circe JSON and parameterized SQL files for a
#' care setting or catalogue wave (or a subset of `onlyTasks` / `cohortIds`)
#' into `outDir` alongside `CohortsToCreate.csv` and `tasks_<label>.csv`.
#'
#' @param outDir Destination directory (created if it does not exist).
#' @param wave Optional wave name from [listCatalogueWaves()] (defaults to
#'   `"general_practice"` when both `wave` and `setting` are `NULL`).
#' @param onlyTasks Optional character vector of `taskId` values to export.
#' @param cohortIds Optional integer vector of cohort IDs to export directly.
#' @param overwrite Logical; overwrite existing files in `outDir` (default `TRUE`).
#' @param setting Optional care setting from [listCatalogueSettings()].
#'
#' @return Invisibly returns a list with `outDir`, `tasksFile`, `cohortsFile`,
#'   `jsonFiles`, and `sqlFiles`.
#' @export
exportCatalogueCohorts <- function(outDir,
                                   wave = NULL,
                                   onlyTasks = NULL,
                                   cohortIds = NULL,
                                   overwrite = TRUE,
                                   setting = NULL) {
  stopifnot(is.character(outDir), length(outDir) == 1L, nzchar(outDir))
  if (is.null(wave) && is.null(setting) && is.null(cohortIds) && is.null(onlyTasks)) {
    wave <- "general_practice"
  }
  if (is.null(wave) && is.null(setting) && is.null(cohortIds) && !is.null(onlyTasks)) {
    # Search across all canonical waves when onlyTasks is given without wave/setting
    allCanon <- do.call(rbind, lapply(c("general_practice", "hospital_icu", "wave1", "wave2"), function(cw) {
      df <- .readWaveTasks(cw)
      common <- c("taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "removePriorOutcome")
      out <- df[, common, drop = FALSE]
      out$wave <- cw
      out
    }))
    allCanon <- allCanon[!duplicated(allCanon$taskId), , drop = FALSE]
    unknown <- setdiff(onlyTasks, allCanon$taskId)
    if (length(unknown) > 0L) {
      stop(sprintf("Unknown taskId(s): %s", paste(unknown, collapse = ", ")), call. = FALSE)
    }
    tasks <- allCanon[allCanon$taskId %in% onlyTasks, , drop = FALSE]
    rownames(tasks) <- NULL
    cids <- sort(unique(c(tasks$targetId, tasks$outcomeId)))
    cohorts <- getCatalogueCohorts(cohortIds = cids)
  } else {
    cohorts <- getCatalogueCohorts(wave = wave, cohortIds = cohortIds, onlyTasks = onlyTasks, setting = setting)
    tasks <- if (is.null(cohortIds)) getCatalogueTasks(wave = wave, onlyTasks = onlyTasks, setting = setting) else NULL
  }

  jsonDir <- file.path(outDir, "json")
  sqlDir  <- file.path(outDir, "sql")
  dir.create(jsonDir, recursive = TRUE, showWarnings = FALSE)
  dir.create(sqlDir,  recursive = TRUE, showWarnings = FALSE)

  jsonFiles <- character(nrow(cohorts))
  sqlFiles  <- character(nrow(cohorts))
  for (i in seq_len(nrow(cohorts))) {
    cid <- cohorts$cohortId[i]
    jf <- file.path(jsonDir, paste0(cid, ".json"))
    sf <- file.path(sqlDir,  paste0(cid, ".sql"))
    if (isTRUE(overwrite) || !file.exists(jf)) writeLines(cohorts$json[i], jf, useBytes = TRUE)
    if (isTRUE(overwrite) || !file.exists(sf)) writeLines(cohorts$sql[i],  sf, useBytes = TRUE)
    jsonFiles[i] <- jf
    sqlFiles[i]  <- sf
  }

  cohortsFile <- file.path(outDir, "CohortsToCreate.csv")
  utils::write.csv(
    data.frame(
      cohortId = cohorts$cohortId,
      cohortName = cohorts$cohortName,
      jsonFile = file.path("json", paste0(cohorts$cohortId, ".json")),
      sqlFile  = file.path("sql",  paste0(cohorts$cohortId, ".sql")),
      stringsAsFactors = FALSE
    ),
    cohortsFile,
    row.names = FALSE
  )

  tasksFile <- NULL
  if (!is.null(tasks)) {
    label <- if (!is.null(setting)) .resolveSetting(setting) else if (!is.null(wave)) .resolveWave(wave) else "catalogue"
    tasksFile <- file.path(outDir, paste0("tasks_", label, ".csv"))
    utils::write.csv(tasks, tasksFile, row.names = FALSE)
  }

  invisible(list(
    outDir = normalizePath(outDir, mustWork = FALSE),
    tasksFile = tasksFile,
    cohortsFile = cohortsFile,
    jsonFiles = jsonFiles,
    sqlFiles = sqlFiles
  ))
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
