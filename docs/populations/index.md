# Care Settings & Populations

Tasks in `PredictionTaskCatalogue` are organized by **clinical care setting** rather than database vendor name, separating *where a clinical prediction problem is well-defined* from *which OMOP databases have empirically validated it*.

| Care Setting (`setting=`) | Accepted Aliases | Primary Tasks | Cross-Setting Total | Empirically Validated On | Typical Horizon |
|---|---|---:|---:|---|---|
| **[General Practice](general-practice.md)** (`general_practice`) | `primary_care`, `gp`, `ipci` | **35** | 41 | IPCI version S (`35/35 PASS_V3`) | 30d – 5y |
| **[Hospital & ICU](hospital-icu.md)** (`hospital_icu`) | `icu`, `mimic`, `inpatient_icu` | **38** | 38 | MIMIC-IV v3.1 (`38/38 PASS_V3`) | 7d – 1y |
| **[Administrative Claims](claims-and-ehr.md)** (`claims`) | `us_claims` | **97** | 97 | CCAE, MDCD, MDCR, Optum Claims, HealthVerity | 30d – 5y |
| **[Hospital EHR](claims-and-ehr.md)** (`hospital_ehr`) | `ehr`, `idn_ehr` | **96** | 96 | Optum EHR | 30d – 5y |

!!! tip "Choosing a starting care setting"
    - **Outpatient / GP EHR (e.g., IPCI, CPRD, SIDIAP, THIN):** Start with `ptc.get_tasks("general_practice")` — all 35 tasks avoid inpatient-only visit restrictions and are ranked `#1` to `#35`.
    - **Inpatient / ED / ICU EHR (e.g., MIMIC-IV, eICU, hospital OMOP):** Start with `ptc.get_tasks("hospital_icu")` — all 38 tasks use exact admission/discharge/ICU timestamps and 100% Grade A external literature precedent.
    - **Administrative Claims & Integrated Health Systems (e.g., MarketScan, Optum, HealthVerity):** Start with `ptc.get_tasks(wave="wave1")` (44/44 verified across 6 US databases) or `ptc.get_tasks("claims")` (97 total across Waves 1–2).
    - **Why `claims` has 97 tasks vs. `hospital_ehr` 96:** One Wave 1 surgical task (`big6_surg_cea_to_stroke_30d`, carotid endarterectomy → 30-day stroke) had sparse inpatient CPT capture in Optum EHR while passing across claims databases.

---

## Validated Databases Reference { #validated-databases }

The empirical validation metrics across this site come from **8 real OMOP CDM databases** spanning European primary care, US academic ICU/hospital EHR, and US commercial/public claims:

| Database ID | Description & Care Setting | Population / Age Scope | Populated `death` Table? |
|---|---|---|:-:|
| **`IPCI_vS`** | **IPCI version S** — Integrated Primary Care Information (Dutch GP EHR) | All ages (general primary care) | Yes |
| **`MIMIC_IV_v3.1`** | **MIMIC-IV v3.1 OMOP** — Beth Israel Deaconess Medical Center (US academic hospital & ICU EHR) | Adult inpatient, ED, and ICU | Yes |
| **`CCAE`** | Merative MarketScan Commercial Claims and Encounters (US employer-sponsored claims) | Working-age & dependents (`< 65`) | No |
| **`MDCD`** | Merative MarketScan Multi-State Medicaid (US Medicaid claims) | Low-income & pediatric/maternal/adult | No |
| **`MDCR`** | Merative MarketScan Medicare Supplemental (US Medicare claims) | Older adults (`>= 65`) | No |
| **`OPTUM_CLAIMS`** | Optum De-Identified Clinformatics Data Mart (US commercial & Medicare Advantage claims) | All ages | Yes |
| **`OPTUM_EHR`** | Optum De-Identified Electronic Health Record (US integrated health-system EHR) | All ages | Yes |
| **`HEALTHVERITY`** | HealthVerity Closed Claims + linked mortality (US multi-payer claims) | All ages | Yes |

*(Mortality tasks evaluate on databases with populated `death` tables; pediatric and maternal tasks exclude Medicare `MDCR`; geriatric `>= 65` tasks exclude commercial `< 65` `CCAE`.)*
