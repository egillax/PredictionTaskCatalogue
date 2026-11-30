# Care Settings & Populations

Tasks in `PredictionTaskCatalogue` are organized by **clinical care setting** rather than database vendor name, separating *where a clinical prediction problem is well-defined* from *which OMOP databases have empirically validated it*.

| Care Setting (`setting=`) | Accepted Aliases | Primary Tasks | Cross-Setting Total | Empirically Validated On | Typical Horizon |
|---|---|---:|---:|---|---|
| **[General Practice](general-practice.md)** (`general_practice`) | `primary_care`, `gp`, `ipci` | **35** | 41 | IPCI version S (`35/35 PASS_V3`) | 30d – 5y |
| **[Hospital & ICU](hospital-icu.md)** (`hospital_icu`) | `icu`, `mimic`, `inpatient_icu` | **38** | 38 | MIMIC-IV v3.1 (`38/38 PASS_V3`) | 2d – 1y |
| **[Administrative Claims](claims-and-ehr.md)** (`claims`) | `us_claims` | **97** | 97 | CCAE, MDCD, MDCR, Optum Claims, HealthVerity | 30d – 5y |
| **[Hospital EHR](claims-and-ehr.md)** (`hospital_ehr`) | `ehr`, `idn_ehr` | **96** | 96 | Optum EHR | 30d – 5y |

!!! tip "Choosing a starting care setting"
    - **Outpatient / GP EHR (e.g., IPCI, CPRD, SIDIAP, THIN):** Start with `ptc.get_tasks("general_practice")` — all 35 tasks avoid inpatient-only visit restrictions and are ranked `#1` to `#35`.
    - **Inpatient / ED / ICU EHR (e.g., MIMIC-IV, eICU, hospital OMOP):** Start with `ptc.get_tasks("hospital_icu")` — all 38 tasks use exact admission/discharge/ICU timestamps and 100% Grade A external literature precedent.
    - **Administrative Claims & Integrated Health Systems (e.g., MarketScan, Optum, HealthVerity):** Start with `ptc.get_tasks(wave="wave1")` (44/44 verified across 6 US databases) or `ptc.get_tasks("claims")` (97 total across Waves 1–2).
    - **Why `claims` has 97 tasks vs. `hospital_ehr` 96:** One Wave 1 surgical task (`big6_surg_cea_to_stroke_30d`, carotid endarterectomy → 30-day stroke) had sparse inpatient CPT capture in Optum EHR while passing across claims databases.
