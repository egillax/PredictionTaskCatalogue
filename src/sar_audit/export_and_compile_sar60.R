#!/usr/bin/env Rscript
# Exports metadata + Circe JSONs for all 60 non-benchmark SAR tasks from SignalAdaptiveStudy (READ-ONLY)
# and compiles all 105 unique cohorts through CirceR + SqlRender::translate(..., "duckdb") for mi-arran.

suppressPackageStartupMessages({
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

SAS_DIR <- "/home/egill/github/SignalAdaptiveStudy"
rds   <- readRDS(file.path(SAS_DIR, "inst/settings/taskScreening/cohorts.rds"))
tasks <- read.csv(file.path(SAS_DIR, "inst/settings/taskScreening/tasks.csv"), stringsAsFactors = FALSE)
rev   <- read.csv(file.path(SAS_DIR, "results/taskSelection/task_phenotype_review.csv"), stringsAsFactors = FALSE)
rev60 <- rev[rev$priority != "1 PLP benchmark", , drop = FALSE]

m <- merge(
  rev60,
  tasks[, c("taskId", "group", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "outcomeKind")],
  by.x = "task", by.y = "taskId", all.x = TRUE, suffixes = c("", "_t")
)
m <- m[order(m$priority, m$task), ]
stopifnot(nrow(m) == 60L, all(!is.na(m$targetId)), all(!is.na(m$outcomeId)))

uniq_cids <- sort(unique(c(m$targetId, m$outcomeId)))
sub_rds <- rds[match(uniq_cids, rds$cohortId), ]
stopifnot(all(!is.na(sub_rds$cohortId)))

extract_items <- function(json_txt) {
  expr <- fromJSON(json_txt, simplifyVector = FALSE)
  ids <- unlist(lapply(expr$PrimaryCriteria$CriteriaList, function(crit) lapply(crit, function(x) x$CodesetId)))
  rows <- lapply(expr$ConceptSets, function(set) {
    if (!set$id %in% ids) return(NULL)
    lapply(set$expression$items, function(item) {
      list(
        concept_id = as.integer(item$concept$CONCEPT_ID),
        concept_name = ifelse(is.null(item$concept$CONCEPT_NAME), "", as.character(item$concept$CONCEPT_NAME)),
        domain_id = ifelse(is.null(item$concept$DOMAIN_ID), "", as.character(item$concept$DOMAIN_ID)),
        vocabulary_id = ifelse(is.null(item$concept$VOCABULARY_ID), "", as.character(item$concept$VOCABULARY_ID)),
        include_descendants = isTRUE(item$includeDescendants),
        is_excluded = isTRUE(item$isExcluded)
      )
    })
  })
  unlist(rows, recursive = FALSE)
}

sanitize_circe <- function(json_txt) {
  expr <- fromJSON(json_txt, simplifyVector = FALSE)
  if (!is.null(expr$CensorWindow) && length(expr$CensorWindow) == 0) {
    expr$CensorWindow <- setNames(list(), character(0))
  }
  toJSON(expr, auto_unbox = TRUE, null = "null")
}

cohorts_compiled <- list()
cohorts_meta <- list()
n_err <- 0L

for (i in seq_len(nrow(sub_rds))) {
  cid <- as.integer(sub_rds$cohortId[i])
  cname <- as.character(sub_rds$cohortName[i])
  jtxt <- as.character(sub_rds$json[i])
  err_msg <- ""
  stmts <- list()
  tryCatch({
    raw_sql <- CirceR::buildCohortQuery(
      CirceR::cohortExpressionFromJson(jtxt),
      CirceR::createGenerateOptions(generateStats = FALSE)
    )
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
    stmts <- as.list(Filter(nzchar, trimws(SqlRender::splitSql(translated))))
  }, error = function(e) {
    # Fallback: try sanitized JSON
    tryCatch({
      j2 <- sanitize_circe(jtxt)
      raw_sql <- CirceR::buildCohortQuery(
        CirceR::cohortExpressionFromJson(j2),
        CirceR::createGenerateOptions(generateStats = FALSE)
      )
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
      stmts <<- as.list(Filter(nzchar, trimws(SqlRender::splitSql(translated))))
    }, error = function(e2) {
      err_msg <<- conditionMessage(e2)
      n_err <<- n_err + 1L
    })
  })

  items <- tryCatch(extract_items(jtxt), error = function(e) list())
  cohorts_compiled[[as.character(cid)]] <- list(
    cid = cid, name = cname, error = err_msg, statements = stmts, concept_items = items
  )
  cohorts_meta[[as.character(cid)]] <- list(
    cid = cid, name = cname, error = err_msg, json = jtxt, concept_items = items
  )
}

task_list <- lapply(seq_len(nrow(m)), function(i) {
  list(
    task_id = m$task[i],
    priority = m$priority[i],
    group = m$group[i],
    target_desc = m$target[i],
    outcome_desc = m$outcome[i],
    target_source = m$target_source[i],
    outcome_source = m$outcome_source[i],
    notes = ifelse(is.na(m$notes[i]), "", m$notes[i]),
    precedent = ifelse(is.na(m$precedent[i]), "", m$precedent[i]),
    databases_feasible = as.integer(m$databases_feasible[i]),
    target_cid = as.integer(m$targetId[i]),
    outcome_cid = as.integer(m$outcomeId[i]),
    tar_start = as.integer(m$riskWindowStart[i]),
    tar_end = as.integer(m$riskWindowEnd[i]),
    outcome_kind = as.character(m$outcomeKind[i])
  )
})

dir.create("/home/egill/github/PredictionTaskCatalogue/data/sar_audit", recursive = TRUE, showWarnings = FALSE)
write_json(list(tasks = task_list, cohorts = cohorts_compiled), "/tmp/sar_60_mimic_bundle.json", auto_unbox = TRUE)
write_json(list(tasks = task_list, cohorts = cohorts_meta), "/tmp/sar_60_meta.json", auto_unbox = TRUE)
cat(sprintf("Exported 60 SAR tasks (%d unique cohorts; compile errors=%d) -> /tmp/sar_60_mimic_bundle.json & /tmp/sar_60_meta.json\n",
            length(uniq_cids), n_err))
