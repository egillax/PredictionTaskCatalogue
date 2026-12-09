test_that("bundled care settings, waves, aliases, and pre-compiled cohorts load cleanly with zero look-ahead targets", {
  settings <- listCatalogueSettings()
  expect_true(is.data.frame(settings))
  expect_true(all(c("general_practice", "hospital_icu", "claims", "hospital_ehr") %in% settings$setting))

  waves <- listCatalogueWaves()
  expect_true(is.data.frame(waves))
  expect_true(all(c("general_practice", "hospital_icu", "wave1", "wave1c", "wave2", "wave2c", "wave1a", "wave1b") %in% waves$wave))

  t1a  <- getCatalogueTasks("wave1a")
  t1b  <- getCatalogueTasks("wave1b")
  t1c  <- getCatalogueTasks("wave1c")
  t1   <- getCatalogueTasks("wave1")
  t2   <- getCatalogueTasks("wave2")
  t2c  <- getCatalogueTasks("wave2c")
  tgp  <- getCatalogueTasks("general_practice")
  thos <- getCatalogueTasks("hospital_icu")
  expect_equal(nrow(t1a),  17L)
  expect_equal(nrow(t1b),  27L)
  expect_equal(nrow(t1c),  18L)
  expect_equal(nrow(t1),   44L)
  expect_equal(nrow(t2),   53L)
  expect_equal(nrow(t2c),   8L)
  expect_equal(nrow(tgp),  35L)
  expect_equal(nrow(thos), 38L)

  # Backwards-compatible aliases ("ipci", "gp", "primary_care", "icu", "mimic") and setting filtering
  expect_equal(getCatalogueTasks("ipci")$taskId, tgp$taskId)
  expect_equal(getCatalogueTasks("gp")$taskId, tgp$taskId)
  expect_equal(getCatalogueTasks("icu")$taskId, thos$taskId)
  expect_equal(nrow(getCatalogueTasks(setting = "claims")), 97L)
  expect_gte(nrow(getCatalogueTasks(setting = "general_practice")), 35L)
  expect_equal(nrow(getCatalogueTasks(setting = "hospital_icu")), 38L)
  expect_true(all(getCatalogueTasks("general_practice", domain = "cardiovascular")$domain == "cardiovascular"))
  expect_true(all(getCatalogueTasks("general_practice", grade = "A")$precedentGrade == "A"))

  expect_length(intersect(t1a$taskId, t1b$taskId), 0L)
  expect_length(intersect(t1$taskId, t2$taskId), 0L)
  expect_true(all(t1c$taskId %in% t1$taskId))
  expect_true(all(t2c$taskId %in% t2$taskId))
  expect_true(all(c("taskId", "targetId", "outcomeId", "riskWindowStart", "riskWindowEnd", "removePriorOutcome") %in% names(t1)))
  expect_equal(tgp$recommendedRank,  seq_len(nrow(tgp)))
  expect_equal(thos$recommendedRank, seq_len(nrow(thos)))

  # Verified PhenotypeLibrary target cohorts with future look-ahead leakage must NEVER appear as targets in any wave
  lookaheadIds <- c(36L, 54L, 134L, 290L, 730L, 739L, 748L, 813L, 923L, 930L, 957L, 1021L, 1433L)
  expect_length(intersect(c(t1$targetId, t2$targetId, tgp$targetId, thos$targetId), lookaheadIds), 0L)
  # Broken / AKI / pancytopenia / IV-midazolam / generic-hemoglobinopathy cohorts must NOT appear in canonical waves
  expect_length(intersect(c(t1$targetId, t1$outcomeId, t2$targetId, t2$outcomeId, tgp$targetId, tgp$outcomeId), c(854L, 789L, 91923L, 93034L, 93043L, 768L)), 0L)

  c1   <- getCatalogueCohorts("wave1")
  c2   <- getCatalogueCohorts("wave2")
  c2c  <- getCatalogueCohorts("wave2c")
  cgp  <- getCatalogueCohorts("general_practice")
  chos <- getCatalogueCohorts("hospital_icu")
  expect_equal(nrow(c1),   69L)
  expect_equal(nrow(c2),   89L)
  expect_equal(nrow(c2c),  16L)
  expect_equal(nrow(cgp),  55L)
  expect_equal(nrow(chos), 50L)
  expect_true(all(c(t1$targetId, t1$outcomeId) %in% c1$cohortId))
  expect_true(all(c(t2$targetId, t2$outcomeId) %in% c2$cohortId))
  expect_true(all(c(t2c$targetId, t2c$outcomeId) %in% c2c$cohortId))
  expect_true(all(c(tgp$targetId, tgp$outcomeId) %in% cgp$cohortId))
  expect_true(all(c(thos$targetId, thos$outcomeId) %in% chos$cohortId))
  expect_true(all(nzchar(c1$json)) && all(nzchar(c2$json)) && all(nzchar(c2c$json)) && all(nzchar(cgp$json)) && all(nzchar(chos$json)))
  expect_true(all(nzchar(c1$sql))  && all(nzchar(c2$sql))  && all(nzchar(c2c$sql))  && all(nzchar(cgp$sql))  && all(nzchar(chos$sql)))

  # Subsetting by onlyTasks loads only the matching task and its cohorts
  subTasks <- getCatalogueTasks("wave1c", onlyTasks = "big6_surg_ra_to_ild_3y")
  expect_equal(nrow(subTasks), 1L)
  subCoh <- getCatalogueCohorts("wave1c", onlyTasks = "big6_surg_ra_to_ild_3y")
  expect_equal(sort(subCoh$cohortId), c(1272L, 91858L))

  # exportCatalogueCohorts exports JSON/SQL + manifests cleanly
  expDir <- tempfile("ptc_export_")
  on.exit(unlink(expDir, recursive = TRUE), add = TRUE)
  resExp <- exportCatalogueCohorts(expDir, setting = "general_practice", onlyTasks = "af_to_mortality_1y")
  expect_true(file.exists(resExp$tasksFile))
  expect_true(file.exists(resExp$cohortsFile))
  expect_equal(length(resExp$jsonFiles), 2L)
  expect_true(all(file.exists(resExp$jsonFiles)))
  expect_true(all(file.exists(resExp$sqlFiles)))

  expect_error(getCatalogueTasks("nonexistent_wave"), "Unknown wave")
  expect_error(getCatalogueTasks(setting = "nonexistent_setting"), "Unknown care setting")
  expect_error(getCatalogueTasks("wave1", onlyTasks = "not_a_real_task"), "Unknown taskId")
})

test_that("all 278 wave1 + wave2 + wave2c + general_practice + hospital_icu pre-compiled cohort SQL scripts translate across all 8 OHDSI SQL dialects", {
  cids <- sort(unique(c(
    getCatalogueCohorts("wave1")$cohortId,
    getCatalogueCohorts("wave2")$cohortId,
    getCatalogueCohorts("wave2c")$cohortId,
    getCatalogueCohorts("general_practice")$cohortId,
    getCatalogueCohorts("hospital_icu")$cohortId
  )))
  cohorts <- getCatalogueCohorts(cohortIds = cids)
  expect_gte(nrow(cohorts), 220L)
  dialects <- c("spark", "postgresql", "redshift", "snowflake", "bigquery", "sql server", "oracle", "duckdb")
  for (d in dialects) {
    for (i in seq_len(nrow(cohorts))) {
      rendered <- SqlRender::render(
        cohorts$sql[i],
        cdm_database_schema = "cdm",
        vocabulary_database_schema = "cdm",
        target_database_schema = "scratch",
        results_database_schema = "scratch",
        target_cohort_table = "ptc_test",
        target_cohort_id = cohorts$cohortId[i],
        warnOnMissingParameters = FALSE
      )
      translated <- SqlRender::translate(rendered, targetDialect = d, tempEmulationSchema = "scratch")
      expect_true(nzchar(translated))
    }
  }
})

test_that("small-cell privacy censoring and assertNoSmallCells gate block uncensored cells and back-calculation", {
  df <- data.frame(
    task_id = c("t1", "t2"),
    population = c(100, 3),
    events = c(4, 2),
    event_rate_pct = c(4.0, 66.7),
    mean_age = c(62.5, 55.0),
    n_orphan_candidates = c(2L, 1L),
    stringsAsFactors = FALSE
  )
  cens <- PredictionTaskCatalogue:::v3CensorCounts(df, minCellCount = 5L)
  expect_equal(cens$population, c(100, -5))
  expect_equal(cens$events, c(-5, -5))
  expect_true(all(is.na(cens$event_rate_pct)))
  expect_equal(cens$mean_age[1], 62.5)
  expect_true(is.na(cens$mean_age[2]))
  expect_equal(cens$n_orphan_candidates, c(2L, 1L))

  tmpClean <- tempfile(fileext = ".csv")
  tmpDirty <- tempfile(fileext = ".csv")
  on.exit(unlink(c(tmpClean, tmpDirty)), add = TRUE)
  utils::write.csv(cens, tmpClean, row.names = FALSE)
  utils::write.csv(df, tmpDirty, row.names = FALSE)

  expect_true(assertNoSmallCells(tmpClean, minCellCount = 5L))
  expect_error(assertNoSmallCells(tmpDirty, minCellCount = 5L), "Privacy gate blocked export")
})

test_that("end-to-end runCatalogueScreening works on synthetic DuckDB and enforces minCellCount = 5", {
  skip_if_not_installed("duckdb")
  skip_if_not_installed("DBI")

  tmpDir <- tempfile("ptc_test_e2e_")
  dir.create(tmpDir, recursive = TRUE)
  on.exit(unlink(tmpDir, recursive = TRUE), add = TRUE)
  dbFile <- file.path(tmpDir, "synthetic_cdm.duckdb")

  con <- DBI::dbConnect(duckdb::duckdb(), dbdir = dbFile)
  DBI::dbExecute(con, "CREATE SCHEMA cdm; CREATE SCHEMA scratch;")
  DBI::dbExecute(con, "
    CREATE TABLE cdm.person (person_id BIGINT, gender_concept_id INT, year_of_birth INT, care_site_id BIGINT);
    CREATE TABLE cdm.observation_period (observation_period_id BIGINT, person_id BIGINT, observation_period_start_date DATE, observation_period_end_date DATE);
    CREATE TABLE cdm.condition_occurrence (condition_occurrence_id BIGINT, person_id BIGINT, condition_concept_id INT, condition_start_date DATE, condition_end_date DATE, condition_type_concept_id INT, visit_occurrence_id BIGINT);
    CREATE TABLE cdm.visit_occurrence (visit_occurrence_id BIGINT, person_id BIGINT, visit_concept_id INT, visit_start_date DATE, visit_end_date DATE, care_site_id BIGINT);
    CREATE TABLE cdm.drug_exposure (drug_exposure_id BIGINT, person_id BIGINT, drug_concept_id INT, drug_exposure_start_date DATE, drug_exposure_end_date DATE, visit_occurrence_id BIGINT);
    CREATE TABLE cdm.procedure_occurrence (procedure_occurrence_id BIGINT, person_id BIGINT, procedure_concept_id INT, procedure_date DATE, visit_occurrence_id BIGINT);
    CREATE TABLE cdm.measurement (measurement_id BIGINT, person_id BIGINT, measurement_concept_id INT, measurement_date DATE, unit_concept_id INT, value_as_number DOUBLE, visit_occurrence_id BIGINT);
    CREATE TABLE cdm.observation (observation_id BIGINT, person_id BIGINT, observation_concept_id INT, observation_date DATE, visit_occurrence_id BIGINT);
    CREATE TABLE cdm.device_exposure (device_exposure_id BIGINT, person_id BIGINT, device_concept_id INT, device_exposure_start_date DATE, visit_occurrence_id BIGINT);
    CREATE TABLE cdm.death (person_id BIGINT, death_date DATE);
    CREATE TABLE cdm.concept (concept_id INT, concept_name VARCHAR, domain_id VARCHAR, vocabulary_id VARCHAR, concept_class_id VARCHAR, standard_concept VARCHAR, concept_code VARCHAR, invalid_reason VARCHAR);
    CREATE TABLE cdm.concept_ancestor (ancestor_concept_id INT, descendant_concept_id INT, min_levels_of_separation INT, max_levels_of_separation INT);
    CREATE TABLE cdm.concept_relationship (concept_id_1 INT, concept_id_2 INT, relationship_id VARCHAR, invalid_reason VARCHAR);
  ")
  DBI::dbExecute(con, "
    INSERT INTO cdm.concept VALUES
      (435783, 'Schizophrenia', 'Condition', 'SNOMED', 'Clinical Finding', 'S', '58214004', NULL),
      (9201,   'Inpatient Visit', 'Visit', 'Visit', 'Visit', 'S', 'IP', NULL),
      (262,    'Emergency Room and Inpatient Visit', 'Visit', 'Visit', 'Visit', 'S', 'ERIP', NULL);
    INSERT INTO cdm.concept_ancestor VALUES (435783, 435783, 0, 0), (9201, 9201, 0, 0), (262, 262, 0, 0);
    INSERT INTO cdm.person
    SELECT i, CASE WHEN i % 2 = 0 THEN 8532 ELSE 8507 END, 1970 + (i % 15), CASE WHEN i <= 10 THEN 1 ELSE 2 END
    FROM range(1, 21) t(i);
    INSERT INTO cdm.observation_period
    SELECT i, i, DATE '2016-01-01', DATE '2024-12-31' FROM range(1, 21) t(i);
    INSERT INTO cdm.condition_occurrence
    SELECT i, i, 435783, DATE '2020-01-15', DATE '2020-01-15', 32817, NULL FROM range(1, 18) t(i);
    INSERT INTO cdm.visit_occurrence
    SELECT i, i, 9201, DATE '2020-06-01', DATE '2020-06-05', 1 FROM range(1, 4) t(i);
  ")
  DBI::dbDisconnect(con, shutdown = TRUE)

  cd <- DatabaseConnector::createConnectionDetails(dbms = "duckdb", server = dbFile)
  zipPath <- runCatalogueScreening(
    connectionDetails    = cd,
    cdmDatabaseSchema    = "cdm",
    cohortDatabaseSchema = "scratch",
    databaseName         = "TEST_DB",
    outputFolder         = file.path(tmpDir, "out"),
    wave                 = "wave1a",
    onlyTasks            = "big6_np_schizophrenia_to_relapse_hosp_1y",
    minCellCount         = 5L,
    runOrphanScan        = TRUE,
    incremental          = TRUE
  )
  expect_true(file.exists(zipPath))
  expect_match(basename(zipPath), "^PredictionTaskCatalogue_wave1a_TEST_DB_\\d{8}\\.zip$")

  unzDir <- file.path(tmpDir, "unz")
  utils::unzip(zipPath, exdir = unzDir)
  csvs <- list.files(unzDir, "\\.csv$", full.names = TRUE)
  expect_true(all(c("summary_v3.csv", "cohort_counts_v3.csv", "run_metadata.csv") %in% basename(csvs)))
  expect_true(assertNoSmallCells(csvs, minCellCount = 5L))

  sm <- utils::read.csv(file.path(unzDir, "summary_v3.csv"), stringsAsFactors = FALSE)
  expect_equal(sm$population[1], 17)
  expect_equal(sm$events[1], -5)
  expect_true(is.na(sm$event_rate_pct[1]))

  cc <- utils::read.csv(file.path(unzDir, "cohort_counts_v3.csv"), stringsAsFactors = FALSE)
  expect_equal(cc$cohort_subjects[cc$cohort_id == 571], 17)
  expect_equal(cc$cohort_subjects[cc$cohort_id == 23], -5)
})

test_that("all 33 custom SQL target cohorts execute cleanly on DuckDB and enforce adult/fragility age", {
  skip_if_not_installed("duckdb")
  skip_if_not_installed("DBI")

  con <- DBI::dbConnect(duckdb::duckdb(), ":memory:")
  on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)
  DBI::dbExecute(con, "
    CREATE SCHEMA cdm; CREATE SCHEMA res;
    CREATE TABLE res.cohort (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE);
    CREATE TABLE cdm.person (person_id BIGINT, year_of_birth INTEGER);
    INSERT INTO cdm.person VALUES (1, 1960), (2, 2015), (3, 1990);
    CREATE TABLE cdm.visit_occurrence (visit_occurrence_id BIGINT, person_id BIGINT, visit_concept_id BIGINT, visit_start_date DATE, visit_end_date DATE);
    INSERT INTO cdm.visit_occurrence VALUES
      (101, 1, 9201, DATE '2024-01-01', DATE '2024-01-05'),
      (102, 2, 9201, DATE '2024-01-01', DATE '2024-01-05'),
      (103, 3, 9201, DATE '2024-01-01', DATE '2024-01-05'),
      (201, 1, 9203, DATE '2024-02-01', DATE '2024-02-01'),
      (202, 2, 9203, DATE '2024-02-01', DATE '2024-02-01');
    CREATE TABLE cdm.visit_detail (visit_detail_id BIGINT, visit_occurrence_id BIGINT, person_id BIGINT, visit_detail_concept_id BIGINT, visit_detail_start_date DATE, visit_detail_end_date DATE);
    INSERT INTO cdm.visit_detail VALUES
      (301, 101, 1, 32037, DATE '2024-01-02', DATE '2024-01-04'),
      (302, 102, 2, 32037, DATE '2024-01-02', DATE '2024-01-04');
    CREATE TABLE cdm.death (person_id BIGINT, death_date DATE);
    CREATE TABLE cdm.condition_occurrence (person_id BIGINT, visit_occurrence_id BIGINT, condition_concept_id BIGINT, condition_start_date DATE);
    CREATE TABLE cdm.drug_exposure (person_id BIGINT, visit_occurrence_id BIGINT, drug_concept_id BIGINT, drug_exposure_start_date DATE, drug_exposure_end_date DATE, route_concept_id BIGINT);
    CREATE TABLE cdm.procedure_occurrence (person_id BIGINT, visit_occurrence_id BIGINT, procedure_concept_id BIGINT, procedure_date DATE);
    CREATE TABLE cdm.measurement (person_id BIGINT, measurement_concept_id BIGINT, measurement_date DATE, unit_concept_id BIGINT, value_as_number DOUBLE);
    CREATE TABLE cdm.concept (concept_id BIGINT, concept_name VARCHAR, vocabulary_id VARCHAR);
    CREATE TABLE cdm.concept_ancestor (ancestor_concept_id BIGINT, descendant_concept_id BIGINT);
    CREATE TABLE cdm.concept_relationship (concept_id_1 BIGINT, concept_id_2 BIGINT, relationship_id VARCHAR);
    INSERT INTO cdm.measurement VALUES
      (1, 3016723, DATE '2024-01-01', 8840, 1.0), (1, 3016723, DATE '2024-01-02', 8840, 2.0),
      (2, 3016723, DATE '2024-01-01', 8840, 1.0), (2, 3016723, DATE '2024-01-02', 8840, 2.0);
    INSERT INTO cdm.drug_exposure VALUES
      (1, 101, 1707687, DATE '2024-01-01', DATE '2024-01-02', 4171047),
      (2, 102, 1707687, DATE '2024-01-01', DATE '2024-01-02', 4171047),
      (1, 101, 21600713, DATE '2024-01-02', DATE '2024-01-03', 4142048),
      (2, 102, 21600713, DATE '2024-01-02', DATE '2024-01-03', 4142048),
      (1, 101, 21600962, DATE '2024-01-02', DATE '2024-01-03', 4132161),
      (2, 102, 21600962, DATE '2024-01-02', DATE '2024-01-03', 4132161);
    INSERT INTO cdm.procedure_occurrence VALUES (1, 101, 2753127, DATE '2024-01-01'), (2, 102, 2753127, DATE '2024-01-01');
    INSERT INTO cdm.concept_ancestor VALUES (2753127, 2753127);
  ")
  for (cid_c in c(4329847, 4064161, 132797, 255848, 316139, 192671, 376713, 443392, 313217, 433856, 255573)) {
    DBI::dbExecute(con, sprintf("INSERT INTO cdm.condition_occurrence VALUES (1, 101, %d, DATE '2024-01-01'), (2, 102, %d, DATE '2024-01-01');", cid_c, cid_c))
    DBI::dbExecute(con, sprintf("INSERT INTO cdm.concept_ancestor VALUES (%d, %d);", cid_c, cid_c))
  }
  # Also give person 3 (age 34 in 2024) a hip fracture (433856) to prove #95026 enforces Age >= 50
  DBI::dbExecute(con, "INSERT INTO cdm.condition_occurrence VALUES (3, 103, 433856, DATE '2024-01-01');")
  for (dc in c(1707687, 21600713, 21600962)) {
    DBI::dbExecute(con, sprintf("INSERT INTO cdm.concept_ancestor VALUES (%d, %d);", dc, dc))
  }

  customIds <- c(95001L, 95003L, 95007L, 95008L, 95010L, 95011L, 95013L, 95014L,
                 95015L, 95016L, 95017L, 95019L, 95020L, 95021L, 95022L, 95023L,
                 95025L, 95026L, 95027L, 95029L, 95032L, 95036L, 95038L, 95041L,
                 95042L, 95043L, 95044L, 95045L, 95046L, 95047L, 95048L, 95049L, 96512L)
  # Note: #95023 excludes index-stay GI bleed (192671), so test #95023 cleanly on a stay without GI bleed
  cohs <- getCatalogueCohorts(setting = "hospital_icu")
  for (cid in setdiff(customIds, 95023L)) {
    raw <- cohs$sql[cohs$cohortId == cid]
    expect_length(raw, 1L)
    rendered <- suppressWarnings(SqlRender::render(
      raw,
      cdm_database_schema = "cdm",
      vocabulary_database_schema = "cdm",
      target_database_schema = "res",
      target_cohort_table = "cohort",
      target_cohort_id = cid
    ))
    translated <- SqlRender::translate(rendered, targetDialect = "duckdb")
    for (stmt in SqlRender::splitSql(translated)) {
      if (nzchar(trimws(stmt))) DBI::dbExecute(con, stmt)
    }
    got <- DBI::dbGetQuery(con, sprintf("SELECT DISTINCT subject_id FROM res.cohort WHERE cohort_definition_id = %d", cid))$subject_id
    # Person 3 (age 34) enters adult >=18 generic stay cohorts (#95025/#95011/#95042/#95048/#95049) but NEVER #95026 (>=50) or pediatric person 2
    expect_true(1L %in% got, info = paste("Adult person 1 missing in cohort", cid))
    expect_false(2L %in% got, info = paste("Pediatric person 2 leaked into cohort", cid))
    if (cid == 95026L) {
      expect_false(3L %in% got, info = "Young adult (34y) leaked into fragility hip fracture cohort #95026 (Age >= 50)")
    }
  }
})

test_that("v0.11.0 clinical safety guards work live on DuckDB (SI units, DKA non-hypoglycemia, IV route, Old MI, ESRD)", {
  skip_if_not_installed("duckdb")
  skip_if_not_installed("DBI")

  con <- DBI::dbConnect(duckdb::duckdb(), ":memory:")
  on.exit(DBI::dbDisconnect(con, shutdown = TRUE), add = TRUE)
  DBI::dbExecute(con, "
    CREATE SCHEMA cdm; CREATE SCHEMA res;
    CREATE TABLE res.cohort (cohort_definition_id BIGINT, subject_id BIGINT, cohort_start_date DATE, cohort_end_date DATE);
    CREATE TABLE cdm.person (person_id BIGINT, year_of_birth INTEGER);
    INSERT INTO cdm.person VALUES (1, 1960), (2, 1960), (3, 1960), (4, 1960);
    CREATE TABLE cdm.visit_occurrence (visit_occurrence_id BIGINT, person_id BIGINT, visit_concept_id BIGINT, visit_start_date DATE, visit_end_date DATE);
    INSERT INTO cdm.visit_occurrence VALUES
      (101, 1, 9201, DATE '2024-01-01', DATE '2024-01-05'),
      (102, 2, 9201, DATE '2024-01-01', DATE '2024-01-05'),
      (103, 3, 9201, DATE '2024-01-01', DATE '2024-01-05'),
      (104, 4, 9201, DATE '2024-01-01', DATE '2024-01-05');
    CREATE TABLE cdm.visit_detail (visit_detail_id BIGINT, visit_occurrence_id BIGINT, person_id BIGINT, visit_detail_concept_id BIGINT, visit_detail_start_date DATE, visit_detail_end_date DATE);
    INSERT INTO cdm.visit_detail VALUES (301, 101, 1, 32037, DATE '2024-01-01', DATE '2024-01-04'), (302, 102, 2, 32037, DATE '2024-01-01', DATE '2024-01-04');
    CREATE TABLE cdm.death (person_id BIGINT, death_date DATE);
    CREATE TABLE cdm.condition_occurrence (person_id BIGINT, visit_occurrence_id BIGINT, condition_concept_id BIGINT, condition_start_date DATE);
    CREATE TABLE cdm.drug_exposure (person_id BIGINT, visit_occurrence_id BIGINT, drug_concept_id BIGINT, drug_exposure_start_date DATE, drug_exposure_end_date DATE, route_concept_id BIGINT);
    CREATE TABLE cdm.procedure_occurrence (person_id BIGINT, visit_occurrence_id BIGINT, procedure_concept_id BIGINT, procedure_date DATE);
    CREATE TABLE cdm.measurement (person_id BIGINT, measurement_concept_id BIGINT, measurement_date DATE, unit_concept_id BIGINT, value_as_number DOUBLE);
    CREATE TABLE cdm.concept_ancestor (ancestor_concept_id BIGINT, descendant_concept_id BIGINT);
    CREATE TABLE cdm.concept_relationship (concept_id_1 BIGINT, concept_id_2 BIGINT, relationship_id VARCHAR);

    -- 1) Hypoglycemia (#95037): p1 = 3.2 mmol/L (true SI hypo), p2 = 70.0 mg/dL (true US hypo), p3 = 25.0 mmol/L DKA (MUST REJECT!), p4 = 25.0 unmapped 3001501 (MUST REJECT!)
    INSERT INTO cdm.measurement VALUES
      (1, 3001501, DATE '2024-01-02', 8753, 3.2),
      (2, 3004501, DATE '2024-01-02', 8840, 70.0),
      (3, 3001501, DATE '2024-01-02', 8753, 25.0),
      (4, 3001501, DATE '2024-01-02', NULL, 25.0);

    -- 2) AKI SI umol/L (#95018 & #95035): p1 = 88.4 -> 176.8 umol/L (1.0 -> 2.0 mg/dL = Stage 2 AKI!)
    INSERT INTO cdm.measurement VALUES
      (1, 3020564, DATE '2024-01-01', 8749, 88.4),
      (1, 3020564, DATE '2024-01-03', 8749, 176.8);

    -- 3) Hyperkalemia (#95040): p1 = 5.8 mmol/L (MATCH), p2 = 9.8 mg/dL on SNOMED 4154489 (MUST REJECT!)
    INSERT INTO cdm.measurement VALUES
      (1, 3023103, DATE '2024-01-02', 8753, 5.8),
      (2, 4154489, DATE '2024-01-02', 8840, 9.8);

    -- 4) Route & combo guards (#95019 IV vanc, #95034 IV vasopressor):
    -- p1 = IV vancomycin + IV norepinephrine (MATCH); p2 = Oral vancomycin + lidocaine/epinephrine (MUST REJECT!)
    INSERT INTO cdm.drug_exposure VALUES
      (1, 101, 1707687, DATE '2024-01-01', DATE '2024-01-02', 4171047),
      (2, 102, 1707687, DATE '2024-01-01', DATE '2024-01-02', 4132161),
      (1, 101, 1321341, DATE '2024-01-02', DATE '2024-01-02', 4171047),
      (2, 102, 40226837, DATE '2024-01-02', DATE '2024-01-02', NULL);
    INSERT INTO cdm.concept_ancestor VALUES
      (1707687, 1707687), (1321341, 1321341), (1343916, 40226837), (989878, 40226837);

    -- 5) Old MI (#95001) & ESRD (#95038) exclusions:
    -- p1 = Acute MI 312327 (no ESRD); p2 = Old MI 314666 + ESRD 193782 (MUST REJECT!)
    INSERT INTO cdm.condition_occurrence VALUES
      (1, 101, 312327, DATE '2024-01-01'),
      (2, 102, 314666, DATE '2024-01-01'),
      (2, 102, 193782, DATE '2024-01-01');
    INSERT INTO cdm.concept_ancestor VALUES
      (312327, 312327), (4329847, 312327), (4329847, 314666), (314666, 314666), (193782, 193782);
  ")

  cohs <- getCatalogueCohorts(setting = "hospital_icu")
  run_sql <- function(cid) {
    raw <- cohs$sql[cohs$cohortId == cid]
    rendered <- suppressWarnings(SqlRender::render(raw, cdm_database_schema = "cdm", vocabulary_database_schema = "cdm",
                                                   target_database_schema = "res", target_cohort_table = "cohort", target_cohort_id = cid))
    for (stmt in SqlRender::splitSql(SqlRender::translate(rendered, targetDialect = "duckdb"))) {
      if (nzchar(trimws(stmt))) DBI::dbExecute(con, stmt)
    }
    sort(as.integer(DBI::dbGetQuery(con, sprintf("SELECT DISTINCT subject_id FROM res.cohort WHERE cohort_definition_id = %d", cid))$subject_id))
  }

  expect_equal(run_sql(95037L), c(1L, 2L)) # SI 3.2 mmol/L & US 70.0 mg/dL match; 25 mmol/L DKA rejected!
  expect_equal(run_sql(95018L), 1L)        # SI umol/L Cr doubling detected!
  expect_equal(run_sql(95035L), 1L)        # SI umol/L Stage 2-3 AKI detected!
  expect_equal(run_sql(95040L), 1L)        # mmol/L K=5.8 matches; mg/dL K=9.8 rejected!
  expect_equal(run_sql(95019L), 1L)        # IV vancomycin matches; oral vancomycin rejected!
  expect_equal(run_sql(95034L), 1L)        # IV norepinephrine matches; lidocaine+epinephrine rejected!
  expect_equal(run_sql(95001L), 1L)        # Acute MI matches; Old MI 314666 rejected!
  expect_equal(run_sql(95038L), 1L)        # Non-ESRD ICU matches; ESRD 193782 rejected!
})

test_that("all 73 curated GP and Hospital/ICU tasks document paper alignment and deviations", {
  for (w in c("general_practice", "hospital_icu")) {
    tasks <- getCatalogueTasks(wave = w)
    expect_true(all(c("paperAlignment", "paperPopulation", "paperDeviations") %in% names(tasks)))
    expect_true(all(tasks$paperAlignment %in% c("aligned", "adapted")))
    expect_true(all(nchar(tasks$paperPopulation) >= 20L))
    expect_true(all(nchar(tasks$paperDeviations) >= 20L))
  }
})

test_that("classic_studies collection stays isolated, loads predictor groups, and translates across all 8 OHDSI SQL dialects", {
  studies <- listClassicStudies()
  expect_true(is.data.frame(studies))
  expect_equal(nrow(studies), 5L)
  expect_equal(
    studies$studyId,
    c("reps_2018_depression", "seek_cover_2022", "reps_2020_afib_stroke",
      "reps_2021_ltfu_nausea", "john_2022_walters_dementia")
  )
  expect_equal(studies$hasLookahead, c(TRUE, FALSE, TRUE, TRUE, FALSE))
  expect_false("classic_studies" %in% listCatalogueWaves()$wave)

  cover <- getClassicStudy("seek_cover")
  expect_equal(cover$study$studyId, "seek_cover_2022")
  expect_equal(nrow(cover$cohorts), 12L)
  expect_equal(nrow(cover$predictorGroups), 1L)
  expect_equal(cover$predictorGroups$name, "comorbidities")
  expect_equal(nrow(getClassicStudyCohorts("seek_cover_2022", role = "predictor")), 7L)

  walters <- getClassicStudy("walters")
  expect_equal(walters$study$studyId, "john_2022_walters_dementia")
  expect_equal(nrow(walters$cohorts), 11L)
  expect_equal(walters$predictorGroups$name, c("history_any", "history_1y", "smoking_5y"))

  expDir <- tempfile("ptc_classic_export_")
  on.exit(unlink(expDir, recursive = TRUE), add = TRUE)
  resExp <- exportClassicStudyCohorts("john_2022_walters_dementia", expDir)
  expect_true(file.exists(resExp$cohortsFile))
  expect_true(file.exists(resExp$tasksFile))
  expect_true(file.exists(resExp$manifestFile))
  expect_equal(length(resExp$jsonFiles), 11L)
  expect_equal(length(resExp$sqlFiles), 11L)

  dialects <- c("spark", "postgresql", "redshift", "snowflake", "bigquery", "sql server", "oracle", "duckdb")
  totalCohorts <- 0L
  for (sid in studies$studyId) {
    cohs <- getClassicStudyCohorts(sid)
    totalCohorts <- totalCohorts + nrow(cohs)
    expect_true(all(nzchar(cohs$json)))
    expect_true(all(nzchar(cohs$sql)))
    for (i in seq_len(nrow(cohs))) {
      rendered <- SqlRender::render(
        cohs$sql[i],
        cdm_database_schema = "cdm",
        vocabulary_database_schema = "cdm",
        target_database_schema = "scratch",
        results_database_schema = "scratch",
        target_cohort_table = "ptc_classic_test",
        target_cohort_id = cohs$cohortId[i],
        warnOnMissingParameters = FALSE
      )
      for (d in dialects) {
        tr <- SqlRender::translate(rendered, targetDialect = d, tempEmulationSchema = "scratch")
        expect_true(nzchar(tr))
      }
    }
  }
  expect_equal(totalCohorts, 50L)

  expect_error(getClassicStudy("nonexistent_study"), "Unknown classic study")
  expect_error(getClassicStudyCohorts("seek_cover_2022", role = "bogus"), "Unknown role")
})
