#!/usr/bin/env Rscript
# Compiles all 20 on-disk Milestone 2 MIMIC-IV cohorts (task_defs/mimic_*.json + cohorts/mimic_*.{json,sql})
# through CirceR + SqlRender::translate(..., "duckdb") into a self-contained JSON bundle
# ready to execute directly on mi-arran against /data/efridgeirsson/mimic-omop/data/mimic-iv-3.1-cdm.duckdb.

suppressPackageStartupMessages({
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

MEDS_ROOT <- "/home/egill/projects/meds_omop_experiments"
LIT_ROOT  <- file.path(MEDS_ROOT, "configs/tasks/literature_v1")
OUT_JSON  <- "/tmp/mimic_m2_compiled.json"

manifest <- read.csv(file.path(LIT_ROOT, "manifest.csv"), stringsAsFactors = FALSE)
mimic_m <- manifest[manifest$database == "mimic_iv", , drop = FALSE]
stopifnot(nrow(mimic_m) >= 20L)

extract_json_items <- function(json_txt) {
  expr <- fromJSON(json_txt, simplifyVector = FALSE)
  ids <- unlist(lapply(expr$PrimaryCriteria$CriteriaList, function(crit) lapply(crit, function(x) x$CodesetId)))
  rows <- lapply(expr$ConceptSets, function(set) {
    if (!set$id %in% ids) return(NULL)
    lapply(set$expression$items, function(item) {
      list(
        concept_id = as.integer(item$concept$CONCEPT_ID),
        include_descendants = isTRUE(item$includeDescendants),
        is_excluded = isTRUE(item$isExcluded)
      )
    })
  })
  unlist(rows, recursive = FALSE)
}

compile_cohort <- function(rel_json, rel_sql, cid) {
  use_sql <- nzchar(rel_sql) && file.exists(file.path(MEDS_ROOT, rel_sql))
  if (use_sql) {
    raw_sql <- paste(readLines(file.path(MEDS_ROOT, rel_sql), warn = FALSE), collapse = "\n")
    mode <- "ohdsi_sql"
    src_file <- rel_sql
    items <- list()
  } else {
    json_txt <- paste(readLines(file.path(MEDS_ROOT, rel_json), warn = FALSE), collapse = "\n")
    raw_sql <- CirceR::buildCohortQuery(
      CirceR::cohortExpressionFromJson(json_txt),
      CirceR::createGenerateOptions(generateStats = FALSE)
    )
    mode <- "circe_json"
    src_file <- rel_json
    items <- extract_json_items(json_txt)
  }
  rendered <- SqlRender::render(
    raw_sql,
    cdm_database_schema = "mimic.cdm",
    vocabulary_database_schema = "mimic.cdm",
    results_database_schema = "main",
    target_database_schema = "main",
    target_cohort_table = "work_cohorts",
    target_cohort_id = cid,
    warnOnMissingParameters = FALSE
  )
  translated <- SqlRender::translate(rendered, targetDialect = "duckdb")
  stmts <- Filter(nzchar, trimws(SqlRender::splitSql(translated)))
  list(
    cid = cid,
    mode = mode,
    source_file = src_file,
    statements = as.list(stmts),
    concept_items = items
  )
}

bundle <- list()
next_cid <- 1001L
for (i in seq_len(nrow(mimic_m))) {
  tid <- mimic_m$task_id[i]
  td <- fromJSON(file.path(MEDS_ROOT, mimic_m$task_def_path[i]))
  t_cid <- next_cid; next_cid <- next_cid + 1L
  o_cid <- next_cid; next_cid <- next_cid + 1L
  t_comp <- compile_cohort(td$inputs$target_json, ifelse(is.null(td$inputs$target_sql), "", td$inputs$target_sql), t_cid)
  o_comp <- compile_cohort(td$inputs$outcome_json, ifelse(is.null(td$inputs$outcome_sql), "", td$inputs$outcome_sql), o_cid)
  bundle[[i]] <- list(
    task_id = tid,
    domain = td$domain,
    settings = td$settings,
    target = t_comp,
    outcome = o_comp
  )
}

write_json(bundle, OUT_JSON, auto_unbox = TRUE, pretty = TRUE)
cat(sprintf("Compiled %d Milestone 2 MIMIC-IV tasks (%d cohorts) -> %s\n",
            length(bundle), 2L * length(bundle), OUT_JSON))
