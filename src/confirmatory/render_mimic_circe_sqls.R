#!/usr/bin/env Rscript
# Pre-render PhenotypeLibrary and local PlpBenchmarks/SAS Circe JSONs into DuckDB SQL
# targeting MIMIC-IV OMOP CDM (since CirceR/PhenotypeLibrary are installed locally).

suppressPackageStartupMessages({
  library(PhenotypeLibrary)
  library(CirceR)
  library(SqlRender)
  library(jsonlite)
})

out_path <- file.path(Sys.getenv("PTC_ROOT", "."), "data/confirmatory_selection/mimic_rendered_cohorts.json")

render_one <- function(cid, json_str, label) {
  err <- ""
  stmts <- character(0)
  tryCatch({
    opts <- CirceR::createGenerateOptions(generateStats = FALSE)
    sql <- CirceR::buildCohortQuery(CirceR::cohortExpressionFromJson(json_str), opts)
    sql <- SqlRender::render(
      sql,
      cdm_database_schema = "mimic.cdm",
      vocabulary_database_schema = "mimic.cdm",
      target_database_schema = "main",
      results_database_schema = "main",
      target_cohort_table = "work_cohorts",
      target_cohort_id = cid,
      warnOnMissingParameters = FALSE
    )
    sql <- SqlRender::translate(sql, targetDialect = "duckdb")
    stmts <- trimws(SqlRender::splitSql(sql))
    stmts <- stmts[nzchar(stmts)]
  }, error = function(e) {
    err <<- conditionMessage(e)
  })
  list(cid = cid, label = label, error = err, statements = as.list(stmts))
}

pl_ids <- c(
  23,    # Inpatient visit
  24,    # ED visit
  25,    # All cause mortality
  75,    # Ischemic stroke with inpatient admission
  82,    # ICU stay
  95,    # Delirium
  362,   # Acute Kidney Injury AKI
  405,   # Atrial Fibrillation or Flutter
  411,   # Sepsis
  707,   # Inpatient hospitalisation
  710,   # Cirrhosis of liver or its sequela
  865,   # Major non-cardiac surgery / surgery
  872,   # Colorectal surgery
  881,   # Acute myocardial infarction events
  888,   # Gastrointestinal bleeding events (v=1)
  938,   # Hospitalization with heart failure events
  965,   # 3-point MACE
  1005,  # Venous thromboembolism
  1106,  # Non-Emergent Major Non Cardiac Surgery
  1271,  # COPD
  1289   # Major surgery
)

out <- list()
for (pid in pl_ids) {
  cd <- PhenotypeLibrary::getPlCohortDefinitionSet(pid)
  out[[length(out) + 1]] <- render_one(pid, cd$json[1], sprintf("PL#%d %s", pid, cd$cohortName[1]))
}

SAS <- file.path(Sys.getenv("SAS_DIR", "SignalAdaptiveStudy"), "inst/cohorts")
local_files <- list(
  list(6010, file.path(SAS, "3010.json"), "SAS 3010 MACEMNCS target (PlpBench)"),
  list(6011, file.path(SAS, "3011.json"), "SAS 3011 MACEMNCS outcome (PlpBench)")
)
for (lf in local_files) {
  if (file.exists(lf[[2]])) {
    txt <- paste(readLines(lf[[2]], warn = FALSE), collapse = "\n")
    out[[length(out) + 1]] <- render_one(lf[[1]], txt, lf[[3]])
  }
}

jsonlite::write_json(out, out_path, auto_unbox = TRUE, pretty = FALSE)
cat(sprintf("Rendered %d cohorts to %s (errors: %d)\n",
            length(out), out_path, sum(vapply(out, function(x) nzchar(x$error), logical(1)))))
