DELETE FROM @target_database_schema.@target_cohort_table WHERE cohort_definition_id = @target_cohort_id;
WITH daily_cr AS (
  SELECT person_id, measurement_date AS dt, MIN(cr_mgdl) AS min_cr, MAX(cr_mgdl) AS max_cr
  FROM (
    SELECT person_id, measurement_date,
      CASE
        WHEN unit_concept_id = 8749 THEN value_as_number / 88.4
        WHEN (unit_concept_id IS NULL OR unit_concept_id = 0) AND measurement_concept_id IN (3020564, 40762887) THEN value_as_number / 88.4
        WHEN unit_concept_id = 8840 THEN value_as_number
        WHEN (unit_concept_id IS NULL OR unit_concept_id = 0) AND measurement_concept_id IN (3016723, 3051825, 4013964) THEN value_as_number
        ELSE NULL
      END AS cr_mgdl
    FROM @cdm_database_schema.measurement
    WHERE measurement_concept_id IN (3016723, 3020564, 4013964, 3051825, 40762887)
      AND value_as_number IS NOT NULL AND value_as_number > 0
  ) norm_cr
  WHERE cr_mgdl >= 0.2 AND cr_mgdl <= 25.0
  GROUP BY person_id, measurement_date
),
pre_aki AS (
  SELECT DISTINCT a.person_id, a.dt
  FROM daily_cr a
  JOIN daily_cr b ON a.person_id = b.person_id AND b.dt >= DATEADD(day, -7, a.dt) AND b.dt < a.dt
  WHERE (b.dt >= DATEADD(day, -2, a.dt) AND a.max_cr >= b.min_cr + 0.3) OR (a.max_cr >= 1.5 * b.min_cr)
),
surg_stays AS (
  SELECT v.person_id, v.visit_occurrence_id, v.visit_start_date, MIN(p.procedure_date) AS surg_dt
  FROM @cdm_database_schema.visit_occurrence v
  JOIN @cdm_database_schema.person _per ON _per.person_id = v.person_id
  JOIN @cdm_database_schema.procedure_occurrence p ON p.visit_occurrence_id = v.visit_occurrence_id
  JOIN @vocabulary_database_schema.concept_ancestor ca ON p.procedure_concept_id = ca.descendant_concept_id
  WHERE YEAR(p.procedure_date) - _per.year_of_birth >= 18
    AND v.visit_concept_id IN (9201, 262)
    AND p.procedure_date BETWEEN v.visit_start_date AND COALESCE(v.visit_end_date, p.procedure_date)
    AND ca.ancestor_concept_id IN (709956,709957,725062,2001339,2001342,2002549,2003223,2003224,2003225,2003708,2003724,2005415,2005457,2005882,2006227,2006228,2006242,2006421,2006432,2006433,2006434,2102700,2102701,2102712,2102721,2102734,2102736,2102759,2102761,2102773,2103375,2103867,2104839,2104840,2104896,2104897,2104898,2104899,2104900,2104912,2104913,2104914,2104917,2104918,2104919,2104920,2104934,2104943,2105149,2105163,2105165,2105166,2105446,2105448,2105449,2105450,2105451,2106769,2106770,2106890,2106891,2107101,2107112,2107574,2107740,2107837,2107882,2107924,2107931,2107949,2108020,2108475,2108482,2108485,2108486,2108490,2108640,2108643,2108645,2108937,2108974,2109316,2109368,2109574,2109616,2109617,2109657,2109680,2109715,2109722,2109723,2109724,2110038,2110177,2110209,2110211,2110372,2211642,2722214,2722215,2722216,2722219,2733567,2733576,2733577,2733579,2733582,2740455,2740654,2740664,2744230,2746511,2747939,2750467,2753127,2753497,2753611,2756407,2756411,2756413,2760818,2764799,2767013,2768119,2768214,2771350,2771464,2773682,2773685,2773695,2773832,2773934,2773938,2774933,2775402,2775665,2775671,2775672,2775894,2775927,2775928,2776176,2776752,2778676,2780476,2784250,2784251,2784362,2798725,2811735,2819144,2819622,2824740,2830031,2832272,2839189,2852443,2860039,2865764,2865770,2886663,2886683,2891748,2896830,3177626,3186130,3188936,3363351,4000088,4000882,4001562,4002375,4010266,4012004,4013040,4021108,4021529,4021530,4022030,4022807,4022960,4023403,4027426,4029570,4030825,4031312,4032622,4032640,4033555,4035152,4047234,4049675,4051031,4052252,4059308,4064295,4067461,4069129,4070209,4072416,4075926,4076334,4077122,4077764,4078547,4090926,4096783,4100937,4101626,4107717,4118715,4119910,4120425,4120657,4121242,4125173,4125465,4127484,4127886,4127887,4128868,4134888,4135199,4138738,4141110,4141456,4142436,4142641,4143795,4159841,4180074,4181152,4183741,4184788,4187533,4195136,4196081,4199966,4203442,4203771,4208330,4211987,4216471,4216472,4219032,4229920,4231761,4234536,4234989,4235644,4236706,4236715,4240486,4240962,4241198,4242997,4243023,4244434,4251035,4259553,4263586,4264289,4264332,4270496,4283095,4286744,4288997,4294254,4297155,4297365,4301336,4301338,4302594,4304536,4305183,4306070,4306298,4312613,4312749,4314436,4315036,4321450,4322818,4337034,4338257,4345349,36676344,36676345,40480531,40482705,40483096,40487106,40489434,40493483,40756876,40757028,42538159,42538160,42732332,42732580,42733287,42733288,42735001,42742510,42742521,42872694,42872696,42872711,43018211,43531416,43531648,44793144,44809456,44809457,45769911,45769913,45769914,45887730,46270641,46271672)
    AND NOT EXISTS (
      SELECT 1 FROM @vocabulary_database_schema.concept_ancestor ca_ex
      WHERE ca_ex.descendant_concept_id = p.procedure_concept_id
        AND ca_ex.ancestor_concept_id IN (4311405, 4304358, 4322471, 4076862)
    )
  GROUP BY v.person_id, v.visit_occurrence_id, v.visit_start_date
)
INSERT INTO @target_database_schema.@target_cohort_table (cohort_definition_id, subject_id, cohort_start_date, cohort_end_date)
SELECT @target_cohort_id AS cohort_definition_id, s.person_id AS subject_id,
       s.surg_dt AS cohort_start_date, s.surg_dt AS cohort_end_date
FROM surg_stays s
WHERE 1 = 1
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.condition_occurrence co_esrd
    JOIN @vocabulary_database_schema.concept_ancestor ca_esrd ON co_esrd.condition_concept_id = ca_esrd.descendant_concept_id
    WHERE co_esrd.person_id = s.person_id
      AND ca_esrd.ancestor_concept_id IN (193782, 443611, 42539502)
      AND co_esrd.condition_start_date <= s.surg_dt
  )
  AND NOT EXISTS (
    SELECT 1 FROM @cdm_database_schema.procedure_occurrence po_krt
    JOIN @vocabulary_database_schema.concept_ancestor ca_krt ON po_krt.procedure_concept_id = ca_krt.descendant_concept_id
    WHERE po_krt.person_id = s.person_id
      AND ca_krt.ancestor_concept_id IN (4032243, 4120120, 4146536, 4324124, 37018292, 4322471)
      AND po_krt.procedure_date <= s.surg_dt
  )
  AND NOT EXISTS (
    SELECT 1 FROM pre_aki pa
    WHERE pa.person_id = s.person_id
      AND pa.dt BETWEEN s.visit_start_date AND s.surg_dt
  );
