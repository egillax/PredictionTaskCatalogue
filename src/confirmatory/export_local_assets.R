#!/usr/bin/env Rscript
# Export a searchable index of all locally available OMOP phenotypes / cohort JSONs
# (read-only against PhenotypeLibrary, IpciBenchmark, and SignalAdaptiveStudy).

suppressPackageStartupMessages({
  library(PhenotypeLibrary)
  library(jsonlite)
})

out_dir <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection")
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

# 1. OHDSI PhenotypeLibrary (707 cohorts)
pl <- PhenotypeLibrary::listPhenotypes()
pl_cols <- intersect(
  c(
    "cohortId", "cohortName", "cohortNameLong", "status", "addedVersion",
    "logicDescription", "isCirceJson", "restrictedByVisit",
    "domainConditionOccurrence", "domainDrugExposure", "domainMeasurement",
    "domainProcedureOccurrence", "domainVisitOccurrence", "domainDeath",
    "domainObservation", "domainDeviceExposure", "domainDrugEra",
    "continousObservationWindowPrior", "demographicCriteriaAge", "demographicCriteriaGender",
    "notes"
  ),
  names(pl)
)
pl_sub <- pl[, pl_cols, drop = FALSE]
write.csv(pl_sub, file.path(out_dir, "phenotype_library_index.csv"), row.names = FALSE)
cat(sprintf("Wrote %d PhenotypeLibrary cohorts\n", nrow(pl_sub)))

# Helper to summarize local cohort JSON files
summarize_cohort_dir <- function(dir_path, source_label) {
  if (!dir.exists(dir_path)) return(data.frame())
  files <- sort(list.files(dir_path, pattern = "\\.json$", full.names = TRUE, recursive = TRUE))
  if (length(files) == 0) return(data.frame())
  rows <- lapply(files, function(f) {
    rel <- sub(paste0("^", normalizePath(dir_path), "/?"), "", normalizePath(f))
    cs_names <- ""
    domains <- ""
    err <- ""
    tryCatch({
      obj <- jsonlite::fromJSON(f, simplifyVector = FALSE)
      if (!is.null(obj$ConceptSets) && length(obj$ConceptSets) > 0) {
        cs_names <- paste(vapply(obj$ConceptSets, function(x) as.character(x$name %||% ""), character(1)), collapse = "; ")
      }
      if (!is.null(obj$PrimaryCriteria$CriteriaList) && length(obj$PrimaryCriteria$CriteriaList) > 0) {
        domains <- paste(unique(unlist(lapply(obj$PrimaryCriteria$CriteriaList, names))), collapse = "; ")
      }
    }, error = function(e) {
      err <<- conditionMessage(e)
    })
    data.frame(
      source = source_label,
      cohort_file = rel,
      abs_path = normalizePath(f),
      primary_domains = domains,
      concept_sets = substr(cs_names, 1, 300),
      parse_error = err,
      stringsAsFactors = FALSE
    )
  })
  do.call(rbind, rows)
}

`%||%` <- function(a, b) if (!is.null(a)) a else b

local_dfs <- list(
  summarize_cohort_dir(file.path(Sys.getenv("IPB_DIR", "IpciBenchmark"), "cohorts"), "IpciBenchmark"),
  summarize_cohort_dir(file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts"), "SignalAdaptiveStudy_inst"),
  summarize_cohort_dir(file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/settings/taskScreening/cohorts"), "SignalAdaptiveStudy_screening")
)
local_df <- do.call(rbind, local_dfs[vapply(local_dfs, nrow, integer(1)) > 0])
write.csv(local_df, file.path(out_dir, "local_cohorts_index.csv"), row.names = FALSE)
cat(sprintf("Wrote %d local cohort JSON entries\n", nrow(local_df)))
