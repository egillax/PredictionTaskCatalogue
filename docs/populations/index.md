# Care Settings and Populations

Tasks in `PredictionTaskCatalogue` are grouped by clinical care setting rather than database vendor. This separates where a clinical prediction problem is well-defined from which OMOP CDM databases have empirically validated it.

| Care Setting (`setting=`) | Accepted Aliases | Primary Tasks | Cross-Setting Total | Empirically Validated On | Typical Horizon |
|---|---|---:|---:|---|---|
| **[General Practice](general-practice.md)** (`general_practice`) | `primary_care`, `gp`, `ipci` | 35 | 41 | IPCI version S (35/35 `PASS_V3`) | 30d to 5y |
| **[Hospital & ICU](hospital-icu.md)** (`hospital_icu`) | `icu`, `mimic`, `inpatient_icu` | 38 | 38 | MIMIC-IV v3.1 (38/38 `PASS_V3`) | 7d to 1y |
| **[Administrative Claims](claims-and-ehr.md)** (`claims`) | `us_claims` | 97 | 97 | CCAE, MDCD, MDCR, Optum Claims, HealthVerity | 30d to 5y |
| **[Hospital EHR](claims-and-ehr.md)** (`hospital_ehr`) | `ehr`, `idn_ehr` | 96 | 96 | Optum EHR | 30d to 5y |

## Choosing a Care Setting

- **Outpatient or primary-care EHR (IPCI, CPRD, SIDIAP, THIN):** Use `ptc.get_tasks("general_practice")`. All 35 tasks avoid inpatient-only visit restrictions and are ordered #1 to #35.
- **Inpatient, emergency department, or ICU EHR (MIMIC-IV, eICU, hospital OMOP):** Use `ptc.get_tasks("hospital_icu")`. All 38 tasks align to exact admission, discharge, or ICU timestamps with Grade A external literature precedent.
- **Administrative claims and integrated health systems (MarketScan, Optum, HealthVerity):** Begin with `ptc.get_tasks(wave="wave1")` (44/44 verified across 6 US databases) or load all 97 claims tasks with `ptc.get_tasks("claims")`.
- **Difference between `claims` (97) and `hospital_ehr` (96):** One Wave 1 surgical task (`big6_surg_cea_to_stroke_30d`, carotid endarterectomy to 30-day stroke) had sparse inpatient CPT capture in Optum EHR while passing across claims databases.

## Validated Databases Reference { #validated-databases }

Empirical validation metrics across this site come from 8 OMOP CDM databases spanning European primary care, US academic hospital and ICU EHR, and US commercial and public claims:

| Database ID | Description and Care Setting | Population / Age Scope | Populated `death` Table |
|---|---|---|:-:|
| `IPCI_vS` | IPCI version S: Integrated Primary Care Information (Dutch GP EHR) | All ages (general primary care) | Yes |
| `MIMIC_IV_v3.1` | MIMIC-IV v3.1 OMOP: Beth Israel Deaconess Medical Center (US academic hospital and ICU EHR) | Adult inpatient, ED, and ICU | Yes |
| `CCAE` | Merative MarketScan Commercial Claims and Encounters (US employer-sponsored claims) | Working-age and dependents (< 65) | No |
| `MDCD` | Merative MarketScan Multi-State Medicaid (US Medicaid claims) | Low-income pediatric, maternal, and adult | No |
| `MDCR` | Merative MarketScan Medicare Supplemental (US Medicare claims) | Older adults (>= 65) | No |
| `OPTUM_CLAIMS` | Optum De-Identified Clinformatics Data Mart (US commercial and Medicare Advantage claims) | All ages | Yes |
| `OPTUM_EHR` | Optum De-Identified Electronic Health Record (US integrated health-system EHR) | All ages | Yes |
| `HEALTHVERITY` | HealthVerity Closed Claims with linked mortality (US multi-payer claims) | All ages | Yes |

Mortality tasks evaluate only on databases with populated `death` tables. Pediatric and maternal tasks exclude Medicare (`MDCR`), and geriatric tasks (>= 65) exclude commercial claims (`CCAE`).
