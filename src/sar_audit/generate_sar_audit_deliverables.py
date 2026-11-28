#!/usr/bin/env python3
"""
Generate final SAR 60-task phenotype audit deliverables:
  1. data/sar_audit/sar_task_phenotype_audit_v3.csv
  2. data/sar_audit/SAR_PHENOTYPE_AUDIT_REPORT.md
Combines:
  - Static Circe JSON + OMOP Vocabulary audit (sar_static_structural_audit.csv)
  - Live IPCI duckyS.duckdb V3 M1-M7 (diagnostics_v3/ipci/*.csv)
  - Live MIMIC-IV v3.1 mi-arran V3 M1-M7 (diagnostics_v3/mimic_iv/*.csv)
  - US 6-database event counts from SignalAdaptiveStudy/results/taskSelection/task_phenotype_review.csv
  - Deep per-cohort verified Circe & OMOP concept-seed findings.
"""
import csv, json, os, collections

BASE = "/home/egill/github/PredictionTaskCatalogue/data/sar_audit"
SAR_REV = "/home/egill/github/SignalAdaptiveStudy/results/taskSelection/task_phenotype_review.csv"

static_rows = list(csv.DictReader(open(f"{BASE}/sar_static_structural_audit.csv")))
ipci_map    = {r["task_id"]: r for r in csv.DictReader(open(f"{BASE}/diagnostics_v3/ipci/summary_v3.csv"))}
mimic_map   = {r["task_id"]: r for r in csv.DictReader(open(f"{BASE}/diagnostics_v3/mimic_iv/summary_v3.csv"))}
rev_map     = {r["task"]: r for r in csv.DictReader(open(SAR_REV))}

# Per-task curated clinical & structural audit findings (100% grounded in verified Circe JSON,
# OMOP concept resolution, live IPCI V3 M1-M7, and live MIMIC-IV V3 M1-M7).
# Format: task_id -> (severity, status, verified_issues, recommended_fixes)
# Severity: CRITICAL_FIX | MODERATE_FIX | MINOR_POLISH | CLEAN_OR_READY
CURATED = {
    # ==================== PRIORITY 2: CANCER OR RARE, VALIDATED MODEL (16) ====================
    "N19": (
        "CRITICAL_FIX", "NEEDS_TARGET_REBUILD",
        "T(200010) uses broad ATC L01 (21601387) which includes NSAID celecoxib (L01XX33: 27.9% of IPCI cohort!), low-dose RA methotrexate, hydroxyurea (12% of MIMIC cohort), & topical/ophthalmic cytotoxics; prior cancer (443392) includes non-melanoma skin cancer (BCC/SCC) & any remote history (-inf..0) with no ambulatory filter. O(PL#1005) has 2 non-standard/1 invalid concept.",
        "Rebuild T: restrict to systemic cytotoxic chemotherapy ingredients (exclude celecoxib, low-dose oral MTX, hydroxyurea, topical/ophthalmic forms), exclude non-melanoma skin cancer (use PL#945 logic) & require cancer diagnosis within [-180..0d] (newly diagnosed) on ambulatory/outpatient index. Refresh PL#1005 invalid concept."
    ),
    "N43": (
        "MODERATE_FIX", "NEEDS_OUTCOME_EXPANSION",
        "O(200071) arterial/venous thrombosis omits SNOMED 4278217 Arterial thrombosis (n=40,661 IPCI) & 444247 Venous thrombosis (n=35,547 IPCI; 18.3% of PL#1005 VTE), and includes outpatient/historical codes without acute hospital/ED restriction. T(200027) is a single SNOMED concept (438383) without washout/confirmation.",
        "Expand O(200071) to include arterial thrombosis (4278217), venous thrombosis (444247), & TIA/splanchnic thrombosis per IPSET-thrombosis definition; require acute Inpatient/ED encounter for outcome events; add PL#1005-style exclusions for obstetric/superficial thrombosis."
    ),
    "SAR-248": (
        "CRITICAL_FIX", "DO_NOT_USE_AS_IS_LEAKAGE",
        "T(PL#119) has +90d FUTURE LOOK-AHEAD inside PrimaryCriteria CorrelatedCriteria (StartWindow [0..+90d] requiring SLE diagnosis), leaking future diagnosis into t=0 & causing 90-day immortal-time bias; also enters on non-systemic steroids (prednisolone eye drops 51k persons, intra-articular methylprednisolone 33k in IPCI), misses age>=18 filter, and has 10/25 items with includeDescendants=FALSE. O(PL#1005) has 2 non-standard/1 invalid concept.",
        "REPLACE T(PL#119) with a strictly causal t=0 established SLE cohort (index on 2nd SLE diagnosis or SLE diagnosis + systemic immunosuppressant/hydroxychloroquine with NO future window; add age>=18; exclude ophthalmic/otic/topical/intra-articular steroids). Refresh PL#1005."
    ),
    "N21": (
        "MODERATE_FIX", "NEEDS_BLANKING_AND_ORPHAN_CHECK",
        "MIMIC-IV early-events-spike (d1-7=6.1%, 9.45x; IPCI d1-7=3.7%, 4.45x) reflects classic pancreatic-cancer reverse-causality diagnostic workup (new-onset hyperglycemia coded during cancer workup). T(200011) misses T2DM complication orphans in MIMIC M2 (43531578 CKD due to T2DM n=7,829; 37016349 Hyperglycemia due to T2DM n=7,116); should consider PL#957.",
        "Evaluate 14-30d TAR blanking (or sensitivity analysis) to separate true prospective prediction from concurrent pancreatic cancer workup; adopt PL#957 T2DM + age>=50 + exclude prior T1DM/gestational/pancreatic-surgery diabetes."
    ),
    "N26b": (
        "MINOR_POLISH", "ACCEPTABLE_VERIFY_IN_US_V3",
        "T(200087) cleanly combines Condition (4002359, 4082463) + Observation (4149022) MGUS; 0 static flags; 0 in IPCI (GP coding), 34 events in MIMIC-IV (5/6 US DBs feasible). Needs US production V3 check for day 1-30 myeloma diagnostic-workup spike.",
        "Check earlyRatio (d1-7/d1-30) in US claims/EHR V3 run (MGUS coded right before myeloma confirmation biopsy); consider adopting PL#791 for O(Multiple Myeloma) and adding prior plasma-cell neoplasm exclusion."
    ),
    "N35": (
        "CRITICAL_FIX", "NEEDS_TARGET_AND_PRIOR_OUTCOME_FIX",
        "DOUBLE CRITICAL BUG: (1) T(200010) uses ATC L01 (celecoxib 26.0% of IPCI cohort, RA MTX, hydroxyurea, topicals) & includes non-melanoma skin cancer; (2) O(200066 Hospital/ED visit) has Limit=First and TaskDiagnostics removePriorOutcome=TRUE wipes out 98.7% of MIMIC-IV cancer patients (5,595->70) and heavily biases US cohorts by excluding anyone with ANY prior hospitalization/biopsy/ED visit! IPCI syAUC=0.756 (80.1% zero-sites).",
        "Rebuild T(200010) to true systemic anticancer therapy (exclude celecoxib/RA-MTX/topicals & NMSC). CRITICAL: set removePriorOutcome=FALSE for N35, change O(200066) to Limit=All with EndStrategy=EndDate+0, and exclude planned/elective chemo-infusion admissions."
    ),
    "N45": (
        "MINOR_POLISH", "ACCEPTABLE_VERIFY_IN_US_V3",
        "0 static flags; T(200029 MDS 138994) and O(200073 AML 140352) are clean SNOMED concepts (5/6 US DBs feasible; MIMIC pop=885, ev=52). Need US V3 check for diagnostic workup spike (MDS coded during AML bone-marrow workup) and prior AML/therapy-related MDS.",
        "Verify earlyRatio and M1 index codes in US production V3 run; exclude prior cytotoxic chemotherapy/AML if targeting primary MDS; consider 14-30d blanking sensitivity if d1-7 spike appears in US claims."
    ),
    "N24": (
        "MODERATE_FIX", "NEEDS_BLANKING_AND_PL710_CHECK",
        "MIMIC-IV early-events-spike (d1-7=3.5%, 5.44x; pop=7,592, ev=142) from simultaneous cirrhosis+HCC diagnosis at initial workup. T(200014) uses only 4064161 (Cirrhosis of liver) vs PL#710 (Cirrhosis or sequelae); misses non-HCC primary liver cancer codes if needed, though 4001171 (Liver cell carcinoma) is specific.",
        "Adopt PL#710 (with decompensation/cirrhosis review) or confirm 4064161 M2 orphans in US DBs; exclude prior liver transplant & prior liver cancer; evaluate 30d blanking to eliminate concurrent cirrhosis+HCC workup."
    ),
    "N44": (
        "MODERATE_FIX", "NEEDS_ESRD_EXCLUSION_AND_OUTCOME_CLEANUP",
        "T(200028 ADPKD 35623051) relies solely on removePriorOutcome to enforce 'not on KRT' and does not exclude baseline CKD stage 5 / prior kidney transplant status codes. O(200072) mixes acute inpatient dialysis (AKI) with chronic KRT without requiring chronicity (e.g. >=2 dialysis codes or ESRD/transplant).",
        "Exclude baseline CKD stage 5 (443611), ESRD (193782), and prior transplant status in T(200028). Require chronic KRT in O(200072) (e.g., >=2 outpatient dialysis codes >=30d apart, ESRD diagnosis, dialysis dependence, or kidney transplant) to prevent transient AKI dialysis false positives."
    ),
    "SAR-189r": (
        "CRITICAL_FIX", "NEEDS_TARGET_AND_PL208_REBUILD",
        "T(200043) uses broad ATC L01 (21601387 -> celecoxib, oral targeted/non-cytotoxic drugs, topicals!) instead of cytotoxic breast cancer chemotherapy, and allows any remote breast cancer (-inf..0). O(PL#208 Febrile Neutropenia) has 25 NON-STANDARD & 25 INVALID/DEPRECATED concepts, lacks ED/hospitalization-only consistency across claims vs EHR (relies on ANC lab/temp Measurements unavailable in US claims!), and requires complex InclusionRules.",
        "Rebuild T(200043) to true cytotoxic breast-cancer chemotherapy regimens (anthracyclines, taxanes, cyclophosphamide, platinum, fluorouracil IV, capecitabine; exclude celecoxib/MTX/topicals) with recent breast cancer [-180..0d]. Rebuild O(PL#208) removing 25 invalid concepts and defining an explicit Inpatient/ED febrile neutropenia (neutropenia+fever/infection) claims-compatible cohort."
    ),
    "SAR-225": (
        "MODERATE_FIX", "NEEDS_ENDSTRATEGY_AND_PAH_CHECK",
        "Both T(PL#769 Scleroderma) and O(PL#747 PAH) lack EndStrategy (minor since Limit=First). PL#747 requires Echo or Right Heart Catheterization in AdditionalCriteria (good specificity, but yields 0 events in MIMIC-IV and low counts in MDCD=73/MDCR=261); M2 flags 4322024 Pulmonary hypertension (n=4,247 MIMIC) not included.",
        "Add explicit EndStrategy to PL#769/PL#747; check in US V3 whether PL#747's Echo/RHC procedural requirement causes site-level coding confounding (syAUC / zero-sites) or misses valid PAH codes."
    ),
    "N29": (
        "MODERATE_FIX", "NEEDS_DRUG_COMPLETENESS_AND_PL1005_FIX",
        "T(200018) myeloma drug list (8 ingredients) is clean on IPCI M7 (no topical leaks) but misses cyclophosphamide, dexamethasone/prednisone-only, elotuzumab, isatuximab, & belantamab, and allows remote myeloma (-inf..0) rather than newly diagnosed starting 1st-line therapy. O(PL#1005) has 2 non-standard/1 invalid concept.",
        "Align T(200018) with PL#791 + newly diagnosed myeloma window ([-180..0d] before 1st myeloma therapy) and check completeness of first-line myeloma agents in US V3 M1; refresh PL#1005 invalid concept."
    ),
    "N30": (
        "MINOR_POLISH", "ACCEPTABLE_CHECK_HOSPITAL_LABS",
        "0 static flags; T(200019 cisplatin 1397599) is cleanly IV-only; TAR=1..14 is clinically well-aligned. O(200062 AKI or dialysis) uses Condition 197320 + dialysis Procedures (no serum Cr lab KDIGO criterion -> fine for claims, but check sensitivity/day-1 coding in US V3; consider PL#362 washout of prior AKI/ESRD).",
        "Exclude baseline ESRD/chronic dialysis and recent AKI ([-30..-1d]) in T(200019) (as in PL#362); verify cisplatin J-code (J9060) capture in US claims V3 M1."
    ),
    "N40": (
        "MODERATE_FIX", "NEEDS_CHOLANGIOCARCINOMA_EXCLUSION_AND_OUTCOME_FIX",
        "T(200024 PSC 4058821) omits the stated 'without prior cholangiocarcinoma' exclusion completely! O(200068 Hepatic decompensation) includes only Ascites/Bleeding varices/Hepatic encephalopathy — MIMIC M2 flags 4245975 Hepatic failure (n=3,250) missing, and hepatorenal syndrome / spontaneous bacterial peritonitis are also omitted.",
        "Add no-prior-cholangiocarcinoma (4001664/40486896/194589/198695/4208660) exclusion to T(200024). Expand O(200068) to cover hepatic failure (4245975), hepatorenal syndrome, SBP, and non-bleeding->bleeding varices/portal-HTN decompensation per hepatology standard."
    ),
    "N47": (
        "CRITICAL_FIX", "MISSING_KIDNEY_INVOLVEMENT_CRITERION",
        "T(200030 ANCA vasculitis: 313223 GPA, 606328 MPA) completely omits the stated 'with kidney involvement' criterion (no glomerulonephritis/hematuria/proteinuria/CKD/AKI requirement -> dilutes target with ENT/pulmonary-only GPA) and misses EGPA if intended. O(200072) mixes acute dialysis with chronic ESRD.",
        "Add kidney-involvement criterion to T(200030) (e.g. glomerulonephritis, nephritic syndrome, hematuria, proteinuria, AKI, or CKD within [-90..0d]) OR rename task to all ANCA-associated vasculitis; require chronic ESRD/KRT in O(200072) (or adopt PL#930)."
    ),
    "N27": (
        "MODERATE_FIX", "MISSING_LIVER_HEART_CPT4_CODES",
        "T(200016 solid organ transplant) includes CPT4 codes for kidney (2109586/7) and lung (2106871/82/84) but OMITS CPT4 codes for liver transplant (47135/2109131) and heart transplant (33945/2107222) — major under-ascertainment in US claims (only 2/6 US DBs feasible!). Also verify whether O(200060) should exclude prior skin cancer (removePriorOutcome handles) and whether BCC vs invasive SCC/melanoma is intended.",
        "Add CPT4 & ICD-10-PCS procedure codes for liver, heart, pancreas, and multiorgan transplant to T(200016) (likely rescues feasibility to >=4/6 US DBs!); verify BCC vs SCC/melanoma composition in US V3 M1."
    ),

    # ==================== PRIORITY 3: OTHER, VALIDATED MODEL (22) ====================
    "N01": (
        "MODERATE_FIX", "DEAD_CONCEPT_AND_EARLY_SPIKE",
        "O(200050 OUD) contains dead concept 1448830 (NOT_IN_VOCAB!). MIMIC-IV shows early-events-spike (d1-7=10.4%, 5.40x) from patients presenting with OUD/withdrawal receiving opioids on admission. T(200001 ATC N02A) includes transdermal fentanyl/buprenorphine (used for OUD/cancer pain!) & rectal/nasal opioids; does not exclude buprenorphine/methadone MAT.",
        "Remove dead concept 1448830 from O(200050) and add opioid withdrawal/poisoning review; exclude OUD-treatment formulations (buprenorphine/naloxone, methadone MAT) and cancer/palliative care from T(200001) (compare PL#1391); evaluate 7-14d blanking."
    ),
    "N05": (
        "CRITICAL_FIX", "PRIOR_DEPRESSION_CONTAMINATION",
        "IPCI M3 temporal profile reveals 31.7% of 'New MDD' outcome cases ALREADY had 440383 (Depressive disorder) in [-365..-31d] and 15.0% in [-30..-1d], and 21.7% of outcomes are coded 'Recurrent major depressive episodes'! Because O(200084) uses only 4152280 (MDD), removePriorOutcome fails to exclude patients with prior general depression (440383) or prior antidepressant use.",
        "Exclude ANY prior depressive disorder (440383 + descendants, bipolar, dysthymia) and prior antidepressant use (ATC N06A) in [-365..0d] from T(200004), and consider PL#199 for O(MDD); restrict T(200004) beta-blockers to systemic oral forms (exclude ophthalmic timolol/betaxolol if RxNorm descendants leak)."
    ),
    "N08": (
        "MINOR_POLISH", "MOSTLY_CLEAN_MINOR_PL888_POLISH",
        "MIMIC-IV PASS_V3 (pop=76,755, ev=967, d1-7=5.4%/2.78x, 98.9% inpatient/ED day 0). T(200006) antihypertensive ATCs are cleanly oral on IPCI M7 (note: includes loop diuretics like furosemide via ATC C03). O(PL#888 GI bleed) has 1 missing-descendant (4147683) and 1 non-standard/invalid concept.",
        "Refresh the 1 invalid concept & missing descendant in PL#888; consider excluding loop diuretics (C03CA) from T(200006) if targeting essential hypertension rather than HF fluid overload, and align hypertension with PL#770."
    ),
    "N13": (
        "CRITICAL_FIX", "INDEX_ON_ADMISSION_NOT_DISCHARGE",
        "T(200008 first inpatient stay) indexes on visit_start_date (ADMISSION DATE), NOT visit_end_date (DISCHARGE DATE)! With TAR=1..30, patients are immortal during their index stay, split/transfer stays trigger false readmissions (IPCI d1-7=42.6%; MIMIC d1-7=23.3%), and baseline covariates miss the entire index hospitalization! O(200054) also lacks EndStrategy and does not exclude planned/elective readmissions or obstetric/rehab admissions.",
        "CRITICAL REBUILD: anchor T(200008) cohort_start_date to DISCHARGE DATE (visit_end_date) of patients discharged ALIVE (exclude in-hospital death); set EndStrategy on O(200054), set removePriorOutcome=FALSE (or index O strictly > discharge_date), and exclude elective/rehab/obstetric transfers."
    ),
    "N51": (
        "MODERATE_FIX", "PL944_MISSING_DESCENDANTS_AND_EARLY_SPIKE",
        "O(PL#944 Ischemic stroke) has includeDescendants=FALSE on 3 of 4 stroke concepts (372924 Cerebral artery occlusion, 375557 Cerebral embolism, 441874 Cerebral thrombosis — misses all sub-codes!). IPCI shows d1-7=50% (6.25x) early spike (TIA upgraded to stroke during initial admission workup, also seen clinically in ABCD2 cohorts — check if same-stay stroke coding is occurring).",
        "Fix includeDescendants=TRUE on 372924/375557/441874 in PL#944; check in US V3 whether same-hospitalization TIA->stroke coding causes artificial day-1 leakage (consider anchoring after TIA visit end or excluding same-day stroke)."
    ),
    "N52": (
        "MINOR_POLISH", "CLEAN_ON_MIMIC_ADD_ENDSTRATEGY",
        "MIMIC-IV PASS_V3 (pop=7,818, ev=161, d1-7=8.1%/4.07x, TAR=8..365 avoids acute symptomatic days 1-7 seizures!). Minor static issue: T(200033) has Limit=All with EndStrategy=None (era-collapse risk, though TaskDiagnostics takes MIN(start_date)). O(200075) cleanly captures Seizure (68%) + Epilepsy.",
        "Add EndStrategy=StartDate+1 (or Limit=First) to T(200033); confirm no prior seizure/epilepsy or anti-seizure medication (ATC N03A) before stroke; verify O(200075) vs PL#1007 in US V3."
    ),
    "N54": (
        "CRITICAL_FIX", "MASSIVE_TARGET_AND_OUTCOME_CONTAMINATION",
        "TRIPLE CRITICAL DEFECT verified on BOTH IPCI & MIMIC-IV: (1) T(200035) uses root 432586 (Mental disorder) with ZERO exclusions -> #1 code in IPCI is 'Physical AND emotional exhaustion' (21.7% of 299,734!) and #1 in MIMIC-IV is 'Nicotine dependence in remission' (21% of 120,123!), plus includes organic/dementia disorders! (2) O(200077) uses 436073 (Psychotic disorder) with ZERO organic exclusion -> 36.1% of IPCI outcomes are 'Organic psychotic condition' (violating 'non-organic'!). (3) Severe early-events-spike on BOTH DBs (IPCI 10.2x, MIMIC 18.2x).",
        "COMPLETELY REBUILD BOTH T(200035) & O(200077): exclude organic mental disorders/dementia/delirium, tobacco/nicotine dependence, fatigue/burnout, developmental disorders, and substance-induced psychosis from T; exclude ALL organic/delirium/dementia/substance-induced psychoses (4100247 etc.) from O(200077); add 14-30d blanking to address diagnostic refinement spike."
    ),
    "N57": (
        "MODERATE_FIX", "OUTCOME_INCOMPLETE_AND_IPCI_EARLY_SPIKE",
        "MIMIC-IV PASS_V3 (pop=4,454, ev=805, d1-7=2.6%/3.55x), but IPCI shows early-events-spike (d1-7=12.0%, 12.22x) and 100% Ascites. O(200068 Hepatic decompensation) omits 4245975 Hepatic failure (n=3,250 MIMIC M2 orphan), hepatorenal syndrome, & SBP; T(200014) is single concept 4064161 vs PL#710.",
        "Expand O(200068) to include hepatic failure (4245975), SBP, hepatorenal syndrome, and variceal bleeding; check PL#710 for T; verify earlyRatio in US V3 (concurrent cirrhosis+ascites diagnosis)."
    ),
    "N60": (
        "CRITICAL_FIX", "SEVERE_EXACERBATION_MISCLASSIFIED_AND_EARLY_SPIKE",
        "VERIFIED ON BOTH IPCI & MIMIC-IV: Severe early-events-spike (IPCI d1-7=30.1%, 14.55x; MIMIC d1-7=27.4%, 12.62x) AND massive 82.3% attrition on MIMIC-IV (23,829->4,214). M1/M3 prove O(200079) is NOT capturing true exacerbations: 37.0% of MIMIC outcomes are literally coded 'Uncomplicated asthma' and 47.4% plain 'Asthma' (80.6% plain Asthma in IPCI) — ANY incidental chronic asthma code during an unrelated hospital/ED visit triggers O(200079)! Also missing EndStrategy on O(200079).",
        "REBUILD O(200079): require primary/principal inpatient/ED diagnosis of asthma exacerbation/status asthmaticus OR ED/inpatient asthma WITH concurrent systemic oral/IV corticosteroid (prednisone/methylprednisolone/dexamethasone) within [-1..+3d]; add EndStrategy=StartDate+14; set removePriorOutcome=FALSE (or 30d washout) so prior exacerbations don't wipe out severe asthmatics."
    ),
    "N64b": (
        "CRITICAL_FIX", "NON_JOINT_PROSTHETIC_INFECTIONS_AND_MISSING_HIP_CPT4",
        "O(200092 PJI, wider) includes 440276 ('Infection/inflammatory reaction due to internal prosthetic device') — 96.3% of MIMIC-IV outcomes enter via 440276! That matches ANY device infection (pacemaker, vascular graft, heart valve, urinary/venous catheter, breast/lens implant), NOT just hip/knee PJI! Also verify CPT4 27130 (maps to SNOMED 4203771) capture for total hip arthroplasty in US claims.",
        "Restrict O(200092) strictly to joint-prosthesis infection concepts (4308690 Prosthetic joint infection + ConditionSourceConcept ICD-10 T84.5*/ICD-9 996.66; EXCLUDE cardiac/vascular/genitourinary/general prosthetic device infections under 440276). Confirm CPT4 27130 -> SNOMED 4203771 mapping in US claims for T(200003)."
    ),
    "N65": (
        "MODERATE_FIX", "EARLY_SPIKE_SITE_CONFOUNDING_AND_ORPHAN_VTE",
        "Fires early-events-spike on MIMIC-IV (d1-7=4.8%, 11.21x right after day 91 -> follow-up coding of index VTE during inpatient stay!) and CONFOUNDING_FLAG on IPCI (syAUC=0.771, 82.1% zero-sites). Both T(200040) & O(200083) miss 444247 Venous thrombosis (n=35,547 IPCI; 18.3% of PL#1005), T(200040) includes pregnancy-provoked Antepartum DVT (435887) & remote cancer exclusion (-inf..0 instead of active cancer [-365..0d]), and O(200083) lacks EndStrategy.",
        "Align T/O VTE concepts with PL#1005 (include 444247, exclude obstetric/superficial VTE); narrow 'no active cancer' in T(200040) to [-365..0d]; require primary inpatient/ED diagnosis or new anticoagulation restart for O(200083) to suppress carryover coding at day 91; add EndStrategy=StartDate+14."
    ),
    "SAR-043r": (
        "CRITICAL_FIX", "BASELINE_ESRD_LEAKAGE_AND_EARLY_SPIKE",
        "MIMIC-IV fires early-events-spike (d1-7=12.0%, 12.1x; pop=13,335, ev=594) and M3 reveals 27.4% of cases ALREADY had End-stage renal disease in [-30..-1d] and 12.5% in [-365..-31d] BEFORE the KRT outcome! T(200047 CKD 3-4) fails to exclude baseline CKD stage 5 / ESRD (193782, 443611), while O(200086) omits kidney transplant & ESRD and does not distinguish acute inpatient AKI dialysis from chronic KRT initiation.",
        "Exclude prior CKD stage 5 (443611), ESRD (193782), kidney transplant, and prior dialysis in T(200047). Add kidney transplant & require chronic KRT confirmation (>=2 outpatient dialysis codes or ESRD + dialysis) in O(200086) so acute AKI hemodialysis does not trigger KRT."
    ),
    "N04": (
        "MINOR_POLISH", "MOSTLY_CLEAN_POLISH_ELECTIVE_AND_PL1005",
        "T(200002 knee replacement 40+) cleanly has Age>=40 and SNOMED+CPT4 2105103 (27447), though does not explicitly exclude revision arthroplasty/trauma/ED-emergent surgery. O(PL#1005 VTE) has 2 non-standard/1 invalid concept.",
        "Exclude revision TKA & emergent/fracture knee procedures in T(200002); refresh the 2 non-standard/1 invalid concepts in PL#1005."
    ),
    "N17b": (
        "CRITICAL_FIX", "SILENT_AGE_45_BUG_AND_DELIVERY_CAPTURE",
        "SILENT CIRCE BUG: T(200009) JSON contains duplicate key '\"Age.1\": {\"Op\":\"lte\",\"Value\":45}' which Circe SILENTLY IGNORES — so the upper age limit <=45 is NEVER APPLIED! Also T(200009) queries ProcedureOccurrence only (capturing 100% Cesarean section in IPCI GP EHR; check vaginal delivery & live-birth vs stillbirth capture in US claims). O(200090) includes generic 440383 Depressive disorder (50.4% in IPCI) & broad puerperal mental disorders (37165997).",
        "FIX T(200009) Age filter immediately to valid Circe syntax: 'Age': {'Op': 'bt', 'Value': 18, 'Extent': 45}; add ConditionOccurrence live-birth delivery codes (excluding stillbirth/abortion) for cross-setting capture; verify prior-depression exclusion & postpartum-specific O(200090) codes in US V3."
    ),
    "N61": (
        "MODERATE_FIX", "INCIDENTAL_INPATIENT_CODING_RISK",
        "O(200080 bronchiectasis admission) has the same structural weakness as N60: ANY bronchiectasis diagnosis (256449) overlapping ANY inpatient visit triggers the outcome (incidental chronic coding during unrelated admission), while respiratory-cause admissions (pneumonia/respiratory failure) without re-coded bronchiectasis are missed; also lacks EndStrategy.",
        "Require primary/principal admission diagnosis of bronchiectasis exacerbation or acute lower respiratory infection/respiratory failure in O(200080), add EndStrategy=StartDate+14, and evaluate removePriorOutcome=FALSE (or 30d washout) so prior exacerbations don't exclude high-risk patients."
    ),
    "N02": (
        "CRITICAL_FIX", "INVERTED_COHORT_98PCT_ATTRITION_BUG",
        "CATASTROPHIC INTERACTION BUG CONFIRMED ON MIMIC-IV (98.8% attrition: 12,137->141, <5 events!): O(200051 persistent opioid use) is Limit=First DrugExposure(ATC N02A) with NO inclusion rules. Because TAR=90..180 and TaskDiagnostics removePriorOutcome=TRUE drops anyone with O < index_date+90, EVERY surgical patient who receives normal perioperative/postoperative opioids on days 0-89 is EXCLUDED! It predicts the opposite of prolonged postoperative opioid use. Also T(PL#1106) has 72 non-standard & 35 invalid/deprecated concepts!",
        "REBUILD O(200051): set Limit=All, EndStrategy=StartDate+1, and set removePriorOutcome=FALSE (relying on PL#1106's built-in -365..-14d opioid-naive rule — OR define O as opioid prescription in [90..180d] WITH perioperative opioid in [-14..+30d]). Clean up the 35 deprecated/72 non-standard concepts in PL#1106."
    ),
    "N62b": (
        "CRITICAL_FIX", "BROKEN_12M_WORKING_GRAFT_LANDMARK_LEAKAGE",
        "LANDMARK BIAS CONFIRMED ON MIMIC-IV (0% attrition 398->398, early-events-spike 10.69x at day 366-372, M3 shows 43.2% ESRD & 54.1% graft disorder in [-30..-1d]!): T(200039) indexes on transplant day 0 with NO exclusion of graft failure/dialysis during months 1-12, while O(200091) only fires >=365d post-transplant — so removePriorOutcome (<day 366) fails to remove patients whose graft ALREADY FAILED in months 1-11 and are on chronic dialysis at month 12! Also misses CPT4/ICD-10-PCS & lacks EndStrategy.",
        "REBUILD AS TRUE 12-MONTH LANDMARK COHORT: shift index_date to transplant + 365 days (or add T inclusion rule requiring ZERO chronic dialysis [days +30..+365], ZERO retransplant, alive & in observation at day +365) so baseline features include 12-month post-transplant creatinine/status and failed grafts are truly excluded!"
    ),
    "SAR-065r": (
        "MODERATE_FIX", "PL1074_INVALID_CONCEPTS_AND_CYCLOSPORINE_EYE_DROPS",
        "O(PL#1074 Serious Infection) has 3 non-standard/3 invalid concepts (note: PL#1074 DOES have Inpatient/ER visit restriction in AdditionalCriteria despite static text check, verify visit-overlap accuracy in US V3). T(200041) psoriasis systemics catches cyclosporine ophthalmic eye drops (54 persons in IPCI M7!) and allows remote psoriasis (-inf..0).",
        "Exclude ophthalmic/topical cyclosporine (eye drops/ointment) from T(200041) and require psoriasis diagnosis within [-730..0d]; refresh the 3 invalid concepts in PL#1074."
    ),
    "N07": (
        "MODERATE_FIX", "PL944_MISSING_DESCENDANTS_AND_MONOTHERAPY",
        "O(PL#944 Ischemic stroke) has includeDescendants=FALSE on 3/4 concepts (372924, 375557, 441874 — misses sub-codes). T(200005) does not enforce 'first-line monotherapy' (does not exclude prior csDMARDs/bDMARDs or concurrent biologics/other DMARDs).",
        "Fix includeDescendants=TRUE on 372924/375557/441874 in PL#944; exclude prior non-MTX DMARDs/biologics in [-365..0d] in T(200005) to match first-line MTX monotherapy."
    ),
    "N53": (
        "MODERATE_FIX", "OPIOID_OVERDOSE_UNDERCAPTURE_AND_LOW_FEASIBILITY",
        "Only 2/6 US DBs feasible (0 events in IPCI, 22 in MIMIC-IV). O(200076) uses 4170685 (Morphinan opioid overdose) + 4335394 (Accidental poisoning by opiate agonist) + 1076108 — likely misses synthetic opioid (fentanyl/tramadol/methadone) and undetermined/intentional opioid poisoning codes! T(200034) includes transdermal/rectal/MAT opioids and excludes NMSC via broad 443392.",
        "Compare O(200076) against PL#1330 / standard ICD-10 T40.0-T40.4/T40.6 SNOMED targets (ensure fentanyl/synthetic/methadone/tramadol overdoses of any intent are captured — may improve US feasibility!). Exclude MAT buprenorphine/methadone from T(200034)."
    ),
    "SAR-264": (
        "MODERATE_FIX", "PL872_NONSTANDARD_AND_NO_DESCENDANTS",
        "T(PL#872 Colectomy) has 5 non-standard concepts and 55/55 items with includeDescendants=FALSE (plus only 2/6 US DBs feasible; MDCD=143, MDCR=213, Optum_EHR=203). O(PL#852 Surgical wound infection) is clean single-concept 4237450 (d=1), though misses organ-space SSI / anastomotic leak if clinically expected.",
        "Refresh the 5 non-standard concepts in PL#872 and verify ICD-10-PCS/CPT4 colectomy coverage across US claims/EHR V3 M1; verify whether O(PL#852) misses deep/organ-space SSI (437474 Postoperative infection was top M2 orphan n=3,434 in MIMIC)."
    ),
    "SAR-265": (
        "MODERATE_FIX", "PL872_NONSTANDARD_AND_LOW_FEASIBILITY",
        "Same T(PL#872 Colectomy: 5 non-standard, 55/55 no-descendants, only 2/6 US DBs feasible). O(PL#362 AKI) is strong (includes 30d AKI washout + no baseline ESKD/chronic dialysis!), though MIMIC-IV M3 shows 45% 'Acquired absence of organ' on day 0 (index surgery stay) — check day-1 vs post-op AKI timing.",
        "Refresh the 5 non-standard concepts in PL#872; verify PL#362 AKI timing (d1-3 vs d4-30) in US claims/EHR V3 to confirm perioperative AKI capture."
    ),

    # ==================== PRIORITY 4: OTHER (22) ====================
    "N22": (
        "MODERATE_FIX", "DIAGNOSTIC_WORKUP_SPIKE_AND_HEMATURIA_CODE",
        "T(200012) uses 79864 (Hematuria syndrome -> 0 hits in IPCI GP EHR, 3,807 in MIMIC-IV; verify US M1 mapping of R31.0/R31.2/R31.9 gross vs microscopic hematuria!). TAR=1..180 starts day 1 with high risk of reverse-causality diagnostic workup (cystoscopy/CT cancer confirmation within days 1-14); misses urethral/prostate? (urological malignancy exclusion relies on O only).",
        "Verify 79864 captures R31.0/R31.2/R31.9 in US claims/EHR V3 M1 (check for microscopic vs gross hematuria orphans); evaluate 14-30d blanking to separate diagnostic workup from prospective risk prediction."
    ),
    "N59": (
        "MINOR_POLISH", "CLEAN_ON_MIMIC_ADD_ENDSTRATEGY",
        "MIMIC-IV PASS_V3 (pop=4,867, ev=574, d1-7=24.4%/1.96x — TAR=15..75 cleanly enforces >=14d gap via O(200078) InclusionRule!). Minor static issue: O(200078) lacks EndStrategy (era-collapse risk on Limit=All). Note: in hospital/claims data, day 15-30 CDI re-coding without new vancomycin/fidaxomicin treatment can represent persistent index stay coding.",
        "Add EndStrategy=StartDate+14 to O(200078); verify in US V3 M3 whether day 15-75 recurrent CDI events have corroborating new CDI antibiotic treatment (oral vancomycin/fidaxomicin/metronidazole) rather than chronic carryover coding."
    ),
    "SAR-013r": (
        "MODERATE_FIX", "SUBARACHNOID_HEMORRHAGE_CONTAMINATION",
        "IPCI M1 proves 40% of O(200093 Intracerebral hemorrhage) outcomes are actually 432923 SUBARACHNOID HEMORRHAGE (SAH), because 376713 (Cerebral hemorrhage, d=1) includes SAH descendants! MIMIC-IV PASS_V3 (ev=343) but also pulls SAH & traumatic intracranial hemorrhage descendants if unexcluded. T(PL#770) lacks EndStrategy & has 1/2 missing-descendant (316866); O(200093) lacks EndStrategy.",
        "Exclude Subarachnoid hemorrhage (432923) and traumatic intracranial hemorrhage (4017107) from O(200093) so it strictly measures non-traumatic intracerebral hemorrhage (ICH); add EndStrategy=StartDate+14 to O(200093)."
    ),
    "SAR-015": (
        "CLEAN_OR_READY", "PASS_V3_BOTH_DBS_MINOR_POLISH",
        "STRONGEST CLEAN PASS across BOTH live databases: IPCI PASS_V3 (pop=152,970, ev=1,571, syAUC=0.572, 0site=10.0%, d1-7=5.4%/2.61x, 95% AF + 5% flutter); MIMIC-IV PASS_V3 (pop=85,888, ev=1,854, d1-7=6.6%/3.38x); 6/6 US DBs feasible! Only minor static note: T(PL#770) has EndStrategy=None (Limit=First) and 316866 d=0 (intentional in PL#770).",
        "Ready for production! Optionally add explicit EndStrategy to PL#770 for hygiene and verify zero-site/syAUC in US V3."
    ),
    "SAR-045r": (
        "CRITICAL_FIX", "MISSING_HOSPITAL_FILTER_AND_LAB_BIAS",
        "O(PL#940 Hyperkalemia) has NO Hospital/ED visit restriction despite task specifying 'Hyperkalemia requiring hospital care', AND includes raw Measurement potassium lab criteria (which fire in EHR like Optum_EHR/MIMIC but NOT in US claims CCAE/MDCD/MDCR/Optum_claims -> massive cross-database phenotype heterogeneity!), plus 1 non-standard/invalid concept. T(200047) lacks baseline CKD5/ESRD exclusion.",
        "Add explicit Inpatient/ED visit restriction to O(PL#940), decide whether to use diagnosis-only across all DBs (for claims/EHR parity) or stratify EHR vs claims, refresh invalid concept, and exclude baseline CKD5/ESRD from T(200047)."
    ),
    "SAR-091": (
        "CRITICAL_FIX", "NO_HOSPITAL_CARE_FILTER_AND_PL864_BUGS",
        "IPCI visit context proves 0% hospital care on O(PL#95 Delirium): Home Visit=36.8%, Outpatient=32.8%, Telehealth=30.6% (plus IPCI CONFOUNDING_FLAG 0site=27.0%), because PL#95 has NO Inpatient/ED visit restriction despite task specifying 'Delirium requiring hospital care'! PL#95 also includes Alcohol withdrawal delirium (2.9% of dementia cohort!). T(PL#864 Dementia) has 31/45 items with includeDescendants=FALSE + 4 non-standard concepts!",
        "Add mandatory Inpatient/ED visit restriction to O(PL#95) and exclude alcohol/substance-withdrawal delirium (4088373, 377830). Clean up T(PL#864): restore includeDescendants where appropriate and replace the 4 non-standard concepts."
    ),
    "SAR-108r": (
        "MINOR_POLISH", "CLEAN_ON_MIMIC_MINOR_PL888_POLISH",
        "MIMIC-IV PASS_V3 (pop=18,927, ev=416, d1-7=5.5%/2.84x, 99.8% inpatient/ED day 0, 6/6 US DBs feasible). T(200042) OACs cleanly include warfarin + all 4 DOACs including correct dabigatran etexilate (40228152)! Minor issues: O(PL#888) has 1 invalid concept & 1 missing descendant; T(200042) AF is 313217 only (misses atrial flutter 314665 vs PL#405) and allows remote AF (-inf..0).",
        "Refresh the 1 invalid concept & missing descendant in PL#888; optionally add atrial flutter (314665) / align with PL#405 in T(200042), and exclude prior GI bleed in [-90..0d] or anytime (removePriorOutcome handles anytime)."
    ),
    "N23": (
        "MODERATE_FIX", "DIAGNOSTIC_WORKUP_SPIKE_RISK",
        "0 static flags, 5/6 US DBs feasible (0 in IPCI GP EHR, pop=9,639/ev=19 in MIMIC-IV). TAR=1..180 starts Day 1 -> high risk of reverse-causality upper endoscopy (EGD) diagnostic workup within days 1-14 after first dysphagia code.",
        "Check earlyRatio (d1-7 / d1-30) in US production V3 run; evaluate 14-30d blanking sensitivity and verify whether dysphagia symptom concepts beyond 31317 exist as M2 orphans in US claims/EHR."
    ),
    "N28": (
        "CRITICAL_FIX", "57PCT_PCOS_CONTAMINATION_AND_EARLY_SPIKE",
        "SHOWSTOPPER FOUND ON IPCI M1: 56.9% of T(200017 'ovarian cyst or adnexal mass') is actually 40443308 POLYCYSTIC OVARY SYNDROME (PCOS)!! Because 197610 (Cyst of ovary, d=1) includes PCOS as a SNOMED descendant! Also fires early-events-spike on IPCI (d1-7=28.6%, 7.0x) from surgical/imaging workup.",
        "IMMEDIATELY EXCLUDE Polycystic ovary syndrome (40443308, isExcluded=TRUE, includeDescendants=TRUE) & functional/physiologic corpus luteum cysts from T(200017); add 14-30d blanking sensitivity for immediate diagnostic surgery workup."
    ),
    "N31": (
        "MINOR_POLISH", "ACCEPTABLE_VERIFY_PROCEDURE_CAPTURE_IN_US",
        "0 static flags; T(200020) cleanly includes Gender=FEMALE, Age>=18, breast cancer prior, and SNOMED + CPT4 axillary procedures (2108469, 40757010); 5/6 US DBs feasible (0 IPCI, 459/7 MIMIC-IV). Note: CPT4 40757010 (sentinel node mapping) captures low-risk SLNB alongside full ALND — check clinical intent.",
        "Verify SLNB vs ALND procedure mix (CPT4 38525/38745/19307) in US V3 M1 and confirm O(200063) lymphedema concepts (42709748, 438178) have no major M2 orphans (e.g. generic lymphedema)."
    ),
    "N32": (
        "CRITICAL_FIX", "EXTREME_72X_EARLY_SPIKE_AND_CELECOXIB_IN_OUTCOME",
        "DOUBLE CRITICAL DEFECT verified on BOTH IPCI & MIMIC-IV: (1) Extreme early-events-spike (MIMIC d1-7=32.0%, 71.53x!!; IPCI d1-7=4.5%, 6.47x + 65.3% zero-sites) — patients diagnosed with CLL at initiation of treatment! (2) O(200064 'Start of first CLL treatment') uses broad ATC L01 (21601387 -> includes celecoxib NSAID, RA methotrexate, topical creams!) instead of CLL-directed therapies (BTKi, venetoclax, anti-CD20, fludarabine, chlorambucil, bendamustine).",
        "REBUILD O(200064) to specific CLL-directed systemic agents (exclude celecoxib/MTX/topicals) AND apply a 30-90d landmark/blanking window (per CLL-IPI 'watch-and-wait' time-to-first-treatment cohorts) to eliminate immediate-treatment CLL patients!"
    ),
    "N33b": (
        "CRITICAL_FIX", "INVALID_CONDITION_CONCEPT_AND_REGIONAL_NODES",
        "DOUBLE CRITICAL DEFECT: (1) O(200089 brain metastasis) Condition concept 4091764 ('Secondary malignant neoplasm of brain or spinal cord') is INVALID/NON-STANDARD (std=NULL, inv=U -> 0 matches in standard OMOP CDM! Only Cancer Modifier Measurement concepts fire, causing severe under-capture in US claims!); (2) T(200088 metastatic breast cancer) includes 36768587 ('Spread to lymph node' = regional Stage II/III locoregional breast cancer, NOT Stage IV distant metastatic!) & generic 36769180/432851.",
        "Replace invalid 4091764 in O(200089) with standard SNOMED/Cancer Modifier brain/CNS metastasis concepts (35225775, 36768862, 35226099, 35225743, 704986)! Remove 36768587 (Spread to lymph node) from T(200088) so target is strictly Stage IV distant metastatic breast cancer."
    ),
    "SAR-081r": (
        "MODERATE_FIX", "DEPRECATED_CONCEPTS_AND_NO_DESCENDANTS_IN_2007",
        "O(2007 hip_fracture) has 39 items ALL with includeDescendants=FALSE, 1 dead concept NOT_IN_VOCAB (3177751), and 3 INVALID/UPGRADED concepts (4012431, 4012436, 4015501)! Also fires IPCI CONFOUNDING_FLAG (60.7% zero-sites -> GP vs hospital fracture coding variability) and misses intertrochanteric/subtrochanteric hip fracture sub-codes in newer SNOMED releases.",
        "Rebuild O(2007) with clean standard parent concepts + includeDescendants=TRUE (covering femoral neck, intertrochanteric/pertrochanteric, and subtrochanteric hip fractures; removing 3177751 & 3 invalid concepts); verify hospital/ED visit coding in US V3."
    ),
    "SAR-231": (
        "MINOR_POLISH", "ACCEPTABLE_VERIFY_EARLY_SPIKE_IN_US",
        "Only minor static note: O(PL#769 Scleroderma) lacks EndStrategy (Limit=First). 5/6 US DBs feasible (IPCI pop=7,512/ev=0; MIMIC pop=1,028/ev=5). Needs US V3 check for Raynaud->SSc diagnostic workup spike (d1-7/d1-30).",
        "Add EndStrategy to PL#769; inspect earlyRatio and M1 index codes in US production V3 (ensure Raynaud coded concurrently with SSc diagnosis does not inflate d1-7)."
    ),
    "N09": (
        "MINOR_POLISH", "ACCEPTABLE_CHECK_SLE_SPECIFICITY",
        "0 static flags; 4/6 US DBs feasible (MDCR=115; MIMIC pop=1,206/ev=29). T(200007 new SLE 257628) is much cleaner and strictly causal compared to SAR-248's broken PL#119! Verify O(200053 606430 Renal disorder due to SLE) captures nephritic/proteinuric lupus nephritis codes in US V3 M2.",
        "Keep causal T(200007) (do NOT replace with PL#119!); run US V3 M2 orphan scan on O(200053) to confirm glomerular/nephritic lupus codes (37016279, 4145240) are descendants of 606430 and check earlyRatio."
    ),
    "N48": (
        "MODERATE_FIX", "TARGET_ALL_ADMISSIONS_AND_NO_ENDSTRATEGY",
        "T(200031 heme malignancy admitted) has Limit=All with EndStrategy=None (era-collapse risk) and allows ANY prior heme malignancy (-inf..0) including patients in long-term remission admitted for unrelated reasons; also misses non-Aspergillus/Mucor moulds (Fusarium/Scedosporium) if intended. Only 3/6 US DBs feasible (MDCD=33, MDCR=136).",
        "Add EndStrategy=EndDate+0 to T(200031), require active hematologic malignancy/neutropenia/chemo within [-180..0d], and verify O(200074) fungal infection M1/M3 corroboration (voriconazole/posaconazole/amphotericin B) in US V3."
    ),
    "SAR-071": (
        "CRITICAL_FIX", "SEVERE_12X_EARLY_SPIKE_AND_NONSPECIFIC_COLECTOMY",
        "MIMIC-IV fires severe early-events-spike (d1-7=24.1%, 11.84x; pop=4,374, ev=320) -> patients first coded with IBD AT the time of emergency/surgical colectomy! O(PL#1296 Colectomy) has 5 non-standard concepts, 55/55 items with includeDescendants=FALSE, AND is broader than IBD-related bowel surgery (captures cancer/diverticulitis colectomy; misses small-bowel resection for Crohn's disease!).",
        "Add 30d blanking (or exclude same-hospitalization IBD+colectomy) to eliminate surgery-at-presentation bias; refresh 5 non-standard concepts in PL#1296, add small-bowel/ileocecal resection for Crohn's, and exclude colorectal cancer colectomies."
    ),
    "SAR-193r": (
        "CRITICAL_FIX", "NEEDS_TARGET_AND_PL208_REBUILD",
        "Same double critical defect as SAR-189r: T(200044) uses broad ATC L01 (21601387 -> celecoxib, TKIs/non-cytotoxics, topicals!) instead of cytotoxic lung-cancer chemotherapy; O(PL#208) has 25 non-standard & 25 invalid/deprecated concepts plus lab/temp Measurement dependence unsuited for claims-only DBs.",
        "Rebuild T(200044) to cytotoxic lung-cancer chemotherapy (cisplatin, carboplatin, paclitaxel, docetaxel, pemetrexed, etoposide, gemcitabine, vinorelbine; exclude celecoxib/TKIs/topicals) with lung cancer [-180..0d]. Rebuild O(PL#208) without invalid concepts and with explicit Inpatient/ED claims-compatible criteria."
    ),
    "SAR-214r": (
        "MODERATE_FIX", "MISSES_CTLA4_AND_GENERIC_PNEUMONITIS",
        "T(200046) uses 955128 (ATC L01FF PD-1/PD-L1 inhibitors: pembrolizumab, nivolumab, durvalumab, atezolizumab — clean IV routes on IPCI M7!) but misses CTLA-4 inhibitors (ipilimumab, tremelimumab) and allows remote lung cancer (-inf..0). O(200085) uses generic 253506 Pneumonitis (includes aspiration pneumonitis & radiation pneumonitis!).",
        "Add CTLA-4 inhibitors (ipilimumab, tremelimumab) if full ICI class intended & require lung cancer [-365..0d]; exclude aspiration pneumonitis & check radiation pneumonitis share in US V3 M1."
    ),
    "N42": (
        "MODERATE_FIX", "INCIDENTAL_INPATIENT_CODING_AND_LOW_FEASIBILITY",
        "Only 2/6 US DBs feasible (MDCR=35, Optum_claims=295). O(200070 CF admission) triggers on ANY inpatient stay with a CF diagnosis (441267) — captures non-pulmonary/GI/surgical admissions and lacks EndStrategy.",
        "Require pulmonary exacerbation/respiratory infection code or IV antipseudomonal antibiotics alongside CF admission in O(200070), add EndStrategy=StartDate+14, and evaluate removePriorOutcome=FALSE (recurrent exacerbations)."
    ),
    "SAR-212r": (
        "MINOR_POLISH", "CLEAN_CONCEPTS_LOW_FEASIBILITY",
        "0 static flags! T(200045 anthracyclines 21603731) is cleanly IV-only on IPCI M7 (doxorubicin, epirubicin, daunorubicin) and O(PL#938 HF hospitalization) is a well-constructed VisitOccurrence+CorrelatedCriteria cohort! Main limitation is low event count (only 2/6 US DBs feasible; MDCD=138, MDCR=458).",
        "Phenotypes are structurally solid; restrict breast cancer window in T(200045) to [-365..0d] and verify US claims J-code capture (J9000 doxorubicin, J9178 epirubicin) in US V3 M1."
    ),
    "SAR-226": (
        "MINOR_POLISH", "ACCEPTABLE_LOW_FEASIBILITY",
        "Only minor static note: T(PL#769 Scleroderma) lacks EndStrategy (Limit=First). O(PL#1272 Chronic ILD) cleanly excludes ARDS/pulmonary edema. Main limitation is low event count (only 2/6 US DBs feasible: MDCD=90, MDCR=113) & poor published model discrimination.",
        "Add EndStrategy to PL#769; check earlyRatio in US V3 (concurrent SSc+ILD diagnosis at baseline workup)."
    ),
}

# Verify 100% coverage of all 60 tasks
assert len(CURATED) == len(static_rows) == 60, f"Mismatch: curated={len(CURATED)}, static={len(static_rows)}"

# Build full 60-row CSV
out_csv = f"{BASE}/sar_task_phenotype_audit_v3.csv"
cols = [
    "priority", "task_id", "group", "target_cid", "outcome_cid",
    "target_source", "outcome_source", "tar_start", "tar_end", "outcome_kind",
    "target_desc", "outcome_desc", "us_dbs_feasible", "us_total_events",
    "ipci_pop", "ipci_events", "ipci_v3_verdict", "ipci_sy_auc", "ipci_zero_site_pct",
    "ipci_early_d1_7_pct", "ipci_early_ratio", "ipci_top_target", "ipci_top_outcome",
    "mimic_pop", "mimic_events", "mimic_v3_verdict", "mimic_early_d1_7_pct", "mimic_early_ratio",
    "mimic_top_target", "mimic_top_outcome",
    "static_flag_count", "static_flags",
    "clinical_audit_severity", "overall_phenotype_status",
    "verified_phenotype_issues", "recommended_phenotype_fixes", "sar_existing_notes"
]

rows_out = []
for st in static_rows:
    tid = st["task_id"]
    ip  = ipci_map.get(tid, {})
    mi  = mimic_map.get(tid, {})
    rv  = rev_map.get(tid, {})
    sev, status, issues, fixes = CURATED[tid]
    us_ev_cols = ["events_CCAE", "events_MDCD", "events_MDCR", "events_Optum_claims", "events_Optum_EHR", "events_HealthVerity"]
    us_tot = sum(int(rv.get(c, 0) or 0) for c in us_ev_cols)
    tar_parts = st["tar"].split("..")
    row = {
        "priority": st["priority"],
        "task_id": tid,
        "group": st["group"],
        "target_cid": st["target_cid"],
        "outcome_cid": st["outcome_cid"],
        "target_source": st["target_source"],
        "outcome_source": st["outcome_source"],
        "tar_start": tar_parts[0],
        "tar_end": tar_parts[1] if len(tar_parts) > 1 else "",
        "outcome_kind": st["outcome_kind"],
        "target_desc": st["target_desc"],
        "outcome_desc": st["outcome_desc"],
        "us_dbs_feasible": rv.get("databases_feasible", ""),
        "us_total_events": us_tot,
        "ipci_pop": ip.get("population", ""),
        "ipci_events": ip.get("events", ""),
        "ipci_v3_verdict": ip.get("v3_verdict", ""),
        "ipci_sy_auc": ip.get("auroc_site_plus_year", ""),
        "ipci_zero_site_pct": ip.get("pct_zero_event_sites", ""),
        "ipci_early_d1_7_pct": ip.get("early_d1_7_pct", ""),
        "ipci_early_ratio": ip.get("early_ratio", ""),
        "ipci_top_target": ip.get("top_target_code", ""),
        "ipci_top_outcome": ip.get("top_outcome_code", ""),
        "mimic_pop": mi.get("population", ""),
        "mimic_events": mi.get("events", ""),
        "mimic_v3_verdict": mi.get("v3_verdict", ""),
        "mimic_early_d1_7_pct": mi.get("early_d1_7_pct", ""),
        "mimic_early_ratio": mi.get("early_ratio", ""),
        "mimic_top_target": mi.get("top_target_code", ""),
        "mimic_top_outcome": mi.get("top_outcome_code", ""),
        "static_flag_count": st["n_static_flags"],
        "static_flags": st["static_flags"],
        "clinical_audit_severity": sev,
        "overall_phenotype_status": status,
        "verified_phenotype_issues": issues,
        "recommended_phenotype_fixes": fixes,
        "sar_existing_notes": st["sar_existing_notes"],
    }
    rows_out.append(row)

# Sort by Priority (2,3,4), then US feasible DBs desc, then US total events desc
rows_out.sort(key=lambda r: (r["priority"], -int(r["us_dbs_feasible"] or 0), -int(r["us_total_events"] or 0)))

with open(out_csv, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols)
    w.writeheader()
    w.writerows(rows_out)

# Summary stats for report
sev_counts = collections.Counter(r["clinical_audit_severity"] for r in rows_out)
sev_by_prio = collections.defaultdict(collections.Counter)
for r in rows_out:
    sev_by_prio[r["priority"]][r["clinical_audit_severity"]] += 1

print("Wrote:", out_csv, "rows=", len(rows_out))
print("Severity counts:", dict(sev_counts))
for p, c in sorted(sev_by_prio.items()):
    print(f"  {p}: {dict(c)}")

# Build comprehensive Markdown Audit Report
def fmt_num(v):
    if v in ("", None, "NA"): return "-"
    try:
        n = int(float(v))
        if n < 0: return f"<{abs(n)}"
        return f"{n:,}"
    except Exception:
        return str(v)

md = []
md.append("# SignalAdaptiveStudy (SAR) — 60-Task Phenotype Diagnostic Audit (V3)")
md.append("")
md.append("**Date:** 2026-11-27  ")
md.append("**Scope:** All **60 non-benchmark proposed SAR tasks** (16 Priority 2 Cancer/Rare, 22 Priority 3 Other Validated, 22 Priority 4 Other; **105 unique cohorts**: 93 custom `200xxx` cohorts + PhenotypeLibrary & study cohorts) from `SignalAdaptiveStudy/results/taskSelection/task_phenotype_review.csv`.  ")
md.append("**Methods Applied:**")
md.append("1. **Static Circe JSON + OMOP Vocabulary Structural Audit** across all 105 unique cohorts (future look-ahead windows, missing hospital/ED restrictions, non-standard/invalid concepts, `includeDescendants=FALSE`, duplicate JSON keys, missing `EndStrategy`, demographic filter fidelity, and drug-route risk).")
md.append("2. **Live `TaskDiagnosticsV3` (Modules 1–7, aggregate-only, `minCellCount = 5`) on IPCI (`duckyS.duckdb`, Dutch primary-care EHR)** — all 105 cohorts materialized (`0` errors) and all 60 tasks diagnosed.")
md.append("3. **Live `TaskDiagnosticsV3` (Modules 1–7, aggregate-only, `minCellCount = 5`) on MIMIC-IV v3.1 (`mi-arran`, US tertiary hospital/ICU EHR)** — all 105 cohorts materialized (`0` errors) and all 60 tasks diagnosed.")
md.append("4. **Production Multi-Dialect OHDSI `SqlRender` Companion Module (`TaskDiagnosticsV3_SAR.R`)** — drop-in extension to `SignalAdaptiveStudy/R/TaskDiagnostics.R`, verified across all **8 OHDSI SQL dialects** (`postgresql`, `redshift`, `spark`, `snowflake`, `bigquery`, `oracle`, `sql server`, `duckdb`) and live smoke-tested end-to-end on `duckyS.duckdb` with zero `minCellCount = 5` privacy violations.")
md.append("")
md.append("> [!IMPORTANT]")
md.append(f"> **Why IPCI + MIMIC-IV alone are complementary — and why running V3 in US production matters:** IPCI (GP EHR, ICPC-mapped) and MIMIC-IV (hospital/ICU EHR, ICD-9/10) already caught **{sev_counts['CRITICAL_FIX']} `CRITICAL_FIX` defects** and **{sev_counts['MODERATE_FIX']} `MODERATE_FIX` defects** across the 60 tasks — most of which are *structural Circe/vocabulary bugs* that affect **all 6 US production databases (`CCAE`, `MDCD`, `MDCR`, `Optum_claims`, `Optum_EHR`, `HealthVerity`)** identically! However, many rare/specialty/CPT-anchored tasks have `<100` events in IPCI and MIMIC-IV and require running `TaskDiagnosticsV3_SAR.R` inside `SignalAdaptiveStudy` in production to obtain US M1–M7 aggregates.")
md.append("")
md.append("## 1. Executive Triage Summary")
md.append("")
md.append("| Priority Tier | Tasks | `CRITICAL_FIX` | `MODERATE_FIX` | `MINOR_POLISH` | `CLEAN_OR_READY` |")
md.append("|---|---:|---:|---:|---:|---:|")
for p in sorted(sev_by_prio.keys()):
    c = sev_by_prio[p]
    tot = sum(c.values())
    md.append(f"| {p} | {tot} | **{c['CRITICAL_FIX']}** | {c['MODERATE_FIX']} | {c['MINOR_POLISH']} | {c['CLEAN_OR_READY']} |")
md.append(f"| **Total** | **60** | **{sev_counts['CRITICAL_FIX']}** | **{sev_counts['MODERATE_FIX']}** | **{sev_counts['MINOR_POLISH']}** | **{sev_counts['CLEAN_OR_READY']}** |")
md.append("")
md.append("- **Static Circe audit:** `33 / 60` tasks triggered `>= 1` structural flag (non-standard/deprecated concepts, `+90d` future look-ahead, missing `includeDescendants`, missing hospital/ED filters, missing `EndStrategy`, silent `Age.1` duplicate JSON key).")
md.append("- **Live MIMIC-IV V3 (`>= 100` events on 21/60 tasks):** `12 PASS_V3`, `9 REVIEW_FLAG` (early-event spikes `5.4x–71.5x`).")
md.append("- **Live IPCI V3 (`>= 100` events on 11/60 tasks):** `2 PASS_V3` (`SAR-015`, `N13`), `1 REVIEW_FLAG` (`N54`, `10.2x`), `8 CONFOUNDING_FLAG` (GP practice `zero-sites > 25%` or `syAUC >= 0.70`, e.g., `N35` `syAUC=0.756`, `N65` `syAUC=0.771`).")
md.append("")
md.append("## 2. High-Impact Phenotype Defects Caught (Fix Before US Production Runs)")
md.append("")
md.append("These **13 verified defects** directly corrupt cohorts, invert target populations, or introduce causal leakage across US claims and EHR databases:")
md.append("")
md.append("1. **`ATC L01 (21601387)` NSAID & Non-Chemo Contamination — affects 5 Cancer Tasks (`N19`, `N35`, `SAR-189r`, `SAR-193r`, `N32`):**")
md.append("   - WHO ATC `L01 Antineoplastic agents` includes **`celecoxib` (`L01XX33`)**, **low-dose oral methotrexate**, **`hydroxyurea`**, and **topical/ophthalmic cytotoxics** (`eflornithine`, `methyl 5-aminolevulinate`, `mitomycin` eye drops, topical `5-FU`).")
md.append("   - **Live proof:** In IPCI M1/M7, **`celecoxib` is the #1 index drug in `N19` (27.9%: 18.1% 100mg + 9.7% 200mg) and `N35` (26.0%)** (`97,354` IPCI users of `celecoxib` vs `4,684` `capecitabine`!). In MIMIC-IV M1, **`hydroxyurea` is #1 in `N19` (12%)**. Combined with broad `443392` (`Malignant neoplastic disease`, which includes basal cell skin cancer — `95,206` persons in IPCI) with `-inf..0` lookback, cancer survivors taking arthritis NSAIDs enter as \"newly diagnosed cancer starting first-line chemotherapy.\"")
md.append("2. **`SAR-248` (`PL#119` SLE -> `PL#1005` VTE, Priority 2) — `+90d` Future Look-Ahead & Steroid Eye Drops:**")
md.append("   - `PL#119` (`PrimaryCriteria.CorrelatedCriteria`) requires an SLE diagnosis in **`StartWindow [0..+90 days]`** AFTER indexing on non-specific rash/symptoms or steroids (`prednisone`, `prednisolone`, `methylprednisolone`), leaking future diagnosis into `t=0` and inducing **90-day immortal-time bias**.")
md.append("   - **Live M7 proof:** `PL#119`'s steroid concept set captures **`prednisolone Ophthalmic Suspension/Ointment/Solution` (`51,064` IPCI users!)** and **intra-articular `Lidocaine/Methylprednisolone` (`33,380` users)**, misses `Age >= 18`, and has `10/25` items with `includeDescendants = FALSE`. Replace with a strictly causal `t=0` SLE definition (as in `N09` `200007`).")
md.append("3. **`N02` (`PL#1106` Surgery -> `200051` Prolonged Postop Opioid Use, `TAR 90..180`, Priority 3) — Inverted Cohort (`98.8%` Attrition!):**")
md.append("   - `200051` is `Limit: First` `DrugExposure(ATC N02A)` with no inclusion rules. Because `TaskDiagnostics.R` removes any patient with an outcome `< index_date + riskWindowStart` (`< day +90`), **every surgical patient who receives normal perioperative/postoperative opioids on days `0..89` is excluded**!")
md.append("   - **Live MIMIC-IV proof:** `12,137` surgical patients collapse to **`141` (`98.8%` attrition, `<5` events)**! Plus `PL#1106` contains **`72` non-standard and `35` invalid/deprecated concepts**.")
md.append("4. **`N35` (`200010` Cancer Starting Systemic Therapy -> `200066` ED/Hospitalization, Priority 2) — `98.7%` Prior-Hospitalization Wipeout:**")
md.append("   - `200066` (`VisitOccurrence` Inpatient/ED) uses `Limit: First` with `removePriorOutcome = TRUE`, eliminating every cancer patient who has *ever* been hospitalized or visited an ED prior to starting chemotherapy (e.g., for tumor resection or biopsy) — **`98.7%` attrition on MIMIC-IV (`5,595 -> 70`)** and `syAUC = 0.756` (`80.1%` zero-sites) on IPCI. Requires `removePriorOutcome = FALSE` + `Limit: All` + `EndStrategy`.")
md.append("5. **`N13` (`200008` -> `200054` 30-Day Readmission, Priority 3) — Indexed on ADMISSION Date Instead of DISCHARGE Date:**")
md.append("   - `200008` (`VisitOccurrence`) sets `cohort_start_date = visit_start_date` (admission), NOT `visit_end_date` (discharge). With `TAR = 1..30`, patients are immortal during their index stay, baseline covariates miss the entire index hospitalization, and split stays/transfers trigger false readmissions (`d1-7 = 42.6%` in IPCI, `23.3%` in MIMIC-IV). Must anchor on discharge alive (`visit_end_date`) with `removePriorOutcome = FALSE`.")
md.append("6. **`N28` (`200017` Ovarian Cyst/Mass -> `200061` Ovarian Cancer, Priority 4) — `56.9%` Polycystic Ovary Syndrome (PCOS) Contamination:**")
md.append("   - `197610` (`Cyst of ovary`, `includeDescendants = TRUE`) descends to `40443308` (**Polycystic ovary syndrome**), which accounts for **`56.9%` of the entire IPCI target cohort** (`N = 5,614`)! Plus `d1-7 = 28.6% (7.0x)` surgical workup spike.")
md.append("7. **`N54` (`200035` -> `200077` Non-Organic Non-Psychotic Mental Disorder -> Non-Organic Psychosis, Priority 3) — Target & Outcome Contamination + `10x–18x` Spike:**")
md.append("   - `200035` (`432586 Mental disorder`, zero exclusions) is dominated by **`Physical AND emotional exhaustion` (`21.7%` of `299,734` in IPCI)** and **`Nicotine dependence in remission` (`21%` of `120,123` in MIMIC-IV)**!")
md.append("   - `200077` (`436073 Psychotic disorder`, zero exclusions) has **`36.1%` `Organic psychotic condition` (`4100247`) in IPCI**, directly violating \"non-organic psychotic disorder\"! Both DBs fire extreme early spikes (`IPCI 10.2x`, `MIMIC 18.2x`).")
md.append("8. **`N60` (`200037` Asthma -> `200079` Severe Exacerbation, Priority 3) — `37%` Uncomplicated Asthma & `12.6x–14.6x` Early Spike:**")
md.append("   - `200079` triggers on *any* `Asthma (317009)` code overlapping any inpatient/ED visit — **37.0% of MIMIC outcomes are coded `Uncomplicated asthma`**, `47.4%` plain `Asthma` (`80.6%` in IPCI), and both DBs fire huge early spikes (`IPCI 14.6x`, `MIMIC 12.6x`) plus `82.3%` MIMIC attrition (`23,829 -> 4,214`). Same incidental inpatient-coding flaw affects `N61` (bronchiectasis) and `N42` (CF).")
md.append("9. **`N33b` (`200088` Metastatic Breast Cancer -> `200089` Brain Metastasis, Priority 4) — Invalid Condition Concept (`4091764`) & Regional Lymph Nodes:**")
md.append("   - In `200089`, the sole Condition concept `4091764` (`Secondary malignant neoplasm of brain or spinal cord`) has **`standard_concept = NULL, invalid_reason = 'U'`** — yielding **zero** Condition-table matches in standard OMOP CDMs! Meanwhile `200088` includes `36768587` (`Spread to lymph node` = Stage II/III locoregional disease, not Stage IV metastatic).")
md.append("10. **`N17b` (`200009` Delivery Women 18–45 -> `200090` Postpartum Depression, Priority 3) — Silent `\"Age.1\"` Circe Key Bug:**")
md.append("    - `200009` JSON contains `\"Age\": {\"Op\":\"gte\",\"Value\":18}, \"Age.1\": {\"Op\":\"lte\",\"Value\":45}` — Circe silently ignores `\"Age.1\"`, dropping the upper age bound `<= 45` completely (must be `\"Op\":\"bt\", \"Value\":18, \"Extent\":45`). Also `ProcedureOccurrence`-only captures **100% Cesarean section** in IPCI GP EHR.")
md.append("11. **`N62b` (`200039` -> `200091` 12-Month Kidney Graft Failure, `TAR 366..1825`, Priority 3) — Broken 12-Month Landmark (`10.7x` Day-366 Spike):**")
md.append("    - `200039` indexes on transplant Day 0 with no exclusion of months `1–12` graft failure, while `200091` only fires `>= 365d` post-transplant -> `removePriorOutcome` (`< day 366`) removes `0%` (`398 -> 398` on MIMIC-IV!). Patients whose graft failed in months `1–11` (`43.2%` ESRD in `[-30..-1d]` on M3) immediately trigger `200091` on day 366 (`10.69x` spike).")
md.append("12. **`N05` (`200004` Beta-Blocker -> `200084` New MDD), `N64b` (`200092` PJI), `SAR-043r` (`200047` CKD 3–4 -> KRT), `N47` (`200030` ANCA), `SAR-013r` (`200093` ICH), `SAR-091` / `SAR-045r` / `SAR-189r` / `SAR-193r`:**")
md.append("    - **`N05`:** IPCI M3 proves **`31.7%`** of \"New MDD\" outcomes already had `440383 Depressive disorder` in `[-365..-31d]` and **`21.7%`** are coded `Recurrent major depressive episodes`.")
md.append("    - **`N64b`:** **`96.3%`** of MIMIC outcomes enter via `440276` (*any* internal prosthetic device infection — pacemakers, valves, catheters, breast implants!).")
md.append("    - **`SAR-043r`:** MIMIC `12.1x` early spike with **`27.4%` baseline ESRD** in `[-30..-1d]` because `200047` doesn't exclude CKD5/ESRD.")
md.append("    - **`N47`:** `200030` omits the stated **\"with kidney involvement\"** criterion completely.")
md.append("    - **`SAR-013r`:** **`40%`** of IPCI \"Intracerebral hemorrhage\" outcomes are **`432923 Subarachnoid hemorrhage`**.")
md.append("    - **`SAR-091` & `SAR-045r`:** Both omit mandatory Inpatient/ED visit restrictions (`SAR-091` is 100% Home/Outpatient/Telehealth in IPCI; `SAR-045r` mixes lab Measurements unavailable in claims). `PL#864` (Dementia) has `31/45` no-descendants + 4 non-standard; `PL#208` (Febrile neutropenia in `SAR-189r`/`SAR-193r`) has **25 invalid/non-standard concepts**; `PL#944` (Stroke in `N07`/`N51`) has `3/4` no-descendants; `N01` (`200050`) has dead concept `1448830`; `SAR-081r` (`2007`) has 1 dead + 3 invalid concepts & `39/39` no-descendants; `N27` (`200016`) omits liver/heart transplant CPT4 codes.")
md.append("13. **M2 High-Impact Clinical Orphans Verified Across IPCI & MIMIC-IV:**")
md.append("    - `N43` (`200071`): misses `4278217 Arterial thrombosis` (`n=40,661` IPCI) & `444247 Venous thrombosis` (`n=35,547` IPCI).")
md.append("    - `N65` (`200040`/`200083`): misses `444247 Venous thrombosis` (`n=35,547` IPCI; `18.3%` of `PL#1005` VTE).")
md.append("    - `N40` & `N57` (`200068` Hepatic decompensation): misses `4245975 Hepatic failure` (`n=3,250` MIMIC-IV).")
md.append("    - `N21` (`200011` T2DM): misses `43531578 CKD due to T2DM` (`n=7,829` MIMIC-IV) & `37016349 Hyperglycemia due to T2DM` (`n=7,116` MIMIC-IV).")
md.append("")
md.append("## 3. Full 60-Task Audit Triage Tables")
md.append("")
md.append("Complete machine-readable table with all M1–M7 columns: [sar_task_phenotype_audit_v3.csv](file:///home/egill/github/PredictionTaskCatalogue/data/sar_audit/sar_task_phenotype_audit_v3.csv).")
md.append("")

for prio in sorted(sev_by_prio.keys()):
    md.append(f"### {prio}")
    md.append("")
    md.append("| Task | T -> O (TAR) | US DBs (Ev) | IPCI Pop/Ev (V3) | MIMIC Pop/Ev (V3) | Audit Severity | Key Verified Issue & Required Fix |")
    md.append("|---|---|---:|---|---|---|---|")
    for r in [x for x in rows_out if x["priority"] == prio]:
        ip_s = f"{fmt_num(r['ipci_pop'])}/{fmt_num(r['ipci_events'])} ({r['ipci_v3_verdict'][:4]})"
        mi_s = f"{fmt_num(r['mimic_pop'])}/{fmt_num(r['mimic_events'])} ({r['mimic_v3_verdict'][:4]})"
        sev_badge = f"**{r['clinical_audit_severity']}**" if r["clinical_audit_severity"] == "CRITICAL_FIX" else r["clinical_audit_severity"]
        # concise 1-sentence issue + fix for table readability
        short_issue = r["verified_phenotype_issues"].split(".")[0]
        short_fix   = r["recommended_phenotype_fixes"].split(".")[0]
        md.append(f"| `{r['task_id']}` | `{r['target_cid']}`->`{r['outcome_cid']}` ({r['tar_start']}..{r['tar_end']}d) | {r['us_dbs_feasible']}/6 ({fmt_num(r['us_total_events'])}) | {ip_s} | {mi_s} | {sev_badge} | {short_issue}. **Fix:** {short_fix}. |")
    md.append("")

md.append("## 4. Running `TaskDiagnosticsV3` in Production Inside `SignalAdaptiveStudy`")
md.append("")
md.append("We built a drop-in OHDSI multi-dialect `SqlRender` companion module at [TaskDiagnosticsV3_SAR.R](file:///home/egill/github/PredictionTaskCatalogue/src/sar_audit/TaskDiagnosticsV3_SAR.R) designed specifically to sit alongside `SignalAdaptiveStudy/R/TaskDiagnostics.R` and run at production sites (`CCAE`, `MDCD`, `MDCR`, `Optum_claims`, `Optum_EHR`, `HealthVerity`) returning **strictly aggregate-only (`minCellCount = 5`)** zipped CSVs.")
md.append("")
md.append("### What V3 Adds Over `SignalAdaptiveStudy`'s Existing `TaskDiagnostics.R` (v2)")
md.append("| Module | Existing `TaskDiagnostics.R` (v2) | New `TaskDiagnosticsV3_SAR.R` (v3) |")
md.append("|---|---|---|")
md.append("| **M1 Index Codes** | Outcome `concept_id` counts only | **Target AND Outcome** top standard concepts with names, vocab, domain, `% of sample` (catches `celecoxib`, `PCOS`, `Organic psychotic condition`, `Nicotine dependence`) |")
md.append("| **M2 Orphan Scan** | Not included | **Database-native orphan scan** (`#v3_concept_counts >= 500p`) for Target & Outcome (catches missing `444247`, `4278217`, `4245975`, `43531578`) |")
md.append("| **M3 Temporal Profile** | 2nd record & earlier record of outcome concept only | **Clinical corroboration `[-365,-31], [-30,-1], d0, [+1,+30]`** for ALL Conditions + ATC 4th Drug classes (catches `N05` 32% prior depression, `SAR-043r` 27% prior ESRD, `N62b` 43% prior ESRD) |")
md.append("| **M4 Visit Context** | `% hospital care` scalar only | Full breakdown by `visit_concept_name` AND **`pct_on_vstart`** (catches `SAR-091` 0% hospital care, `SAR-071` in-stay coding) |")
md.append("| **M5 Site+Year Confounding** | Calendar jump scalar only | **5-fold CV `auroc_site_plus_year`, `auroc_year_only`, and `pct_zero_event_sites`** computed **in-memory** (zero small `care_site_id` cells exported!) |")
md.append("| **M6 Censoring Breakdown** | Total censored non-cases only | **3-way censoring** (`complete_noncase`, `admin_censored`, `true_ltfu`, `competing_death`) + **`post_obs_deaths_in_tar`** |")
md.append("| **M7 Route & Lab Units** | Not included | **Drug `Clinical Drug Form` route audit** (catches eye drops, topical creams, joint injections) + **Measurement `unit_concept_id` audit** (no `MIN/MAX` exported for privacy) |")
md.append("")
md.append("### 5-Line Drop-In Wiring in `SignalAdaptiveStudy::runTaskScreening()`")
md.append("Copy `src/sar_audit/TaskDiagnosticsV3_SAR.R` into `SignalAdaptiveStudy/R/` (e.g., `R/TaskDiagnosticsV3.R`) and call `runTaskDiagnosticsV3()` right after `runTaskDiagnostics()` using the **already-generated** `sar_screen_cohort_<database>` table (zero extra cohort materialization!):")
md.append("")
md.append("```r")
md.append("# Inside SignalAdaptiveStudy::runTaskScreening(), right after runTaskDiagnostics(...):")
md.append("zipV3 <- runTaskDiagnosticsV3(")
md.append("  connectionDetails   = connectionDetails,")
md.append("  cdmDatabaseSchema   = cdmDatabaseSchema,")
md.append("  cohortDatabaseSchema = cohortDatabaseSchema,")
md.append("  cohortTable         = cohortTable,")
md.append("  tasks               = tasks[usable, ],")
md.append("  cohortDefinitionSet = definitions,")
md.append("  databaseName        = databaseName,")
md.append("  outputFolder        = outputFolder,")
md.append("  minCellCount        = minCellCount,")
md.append("  tempEmulationSchema = tempEmulationSchema")
md.append(")")
md.append("# Returns aggregate-only TaskDiagnosticsV3_<database>_YYYYMMDD.zip (7 CSVs, minCellCount enforced)")
md.append("```")
md.append("")
md.append("### Production Verification & Privacy Hardening")
md.append("- **Multi-Dialect `SqlRender` Verification:** Every SQL template was dry-run translated cleanly via `SqlRender::translate()` across all **8 dialects**: `postgresql`, `redshift`, `spark`, `snowflake`, `bigquery`, `oracle`, `sql server`, and `duckdb` (using `DATEFROMPARTS` rather than `CAST('YYYY-MM-DD' AS DATE)`, moving `ROUND()` into R to prevent Postgres/Redshift `ROUND(double precision, 1)` errors, and avoiding scalar subqueries in aggregate expressions for Spark/Redshift).")
md.append("- **Strict Privacy (`minCellCount = 5`):** Zero patient-level rows; counts `1..4 -> -5`; derived `pct_*` and `mean_*` are automatically blanked (`NA`) on any censored row to prevent back-calculation; `v3LabUnitAudit` intentionally omits `MIN`/`MAX` to prevent extreme single-patient outlier disclosure; `care_site_id x year` tables stay strictly in memory to compute `auroc_site_plus_year` and `pct_zero_event_sites`.")
md.append("- **Live Smoke Test (`IPCI_SMOKE` on `duckyS.duckdb`):** Executed `runTaskDiagnosticsV3()` end-to-end via `DatabaseConnector` on `N19`, `SAR-015`, and `N54` — confirmed all aggregate CSVs + `.zip` built cleanly, `drug_route_v3.csv` immediately surfaced `celecoxib Oral Capsule` as #1 on `N19`, and `0` privacy violations across all output files.")

out_md = f"{BASE}/SAR_PHENOTYPE_AUDIT_REPORT.md"
with open(out_md, "w") as f:
    f.write("\n".join(md) + "\n")
print("Wrote:", out_md, "lines=", len(md))
