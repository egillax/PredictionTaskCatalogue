# Wave 2 (`ONE_IN_PL`, 53 Tasks) — Build, Athena Resolution & Live IPCI Audit (`v0.4.0`)

**Package version:** `PredictionTaskCatalogue` `v0.4.0`
**Wave ID:** `wave2` (`53` causal tasks, `88` unique cohorts: `61` new cohorts `#93001`–`#93061`, `5` reused Wave-1 repairs, `22` verbatim clean PhenotypeLibrary cohorts)
**Total catalogue bundled in `pkg/`:** `97` unique tasks across `139` pre-compiled OHDSI cohorts (`44` Wave-1 + `53` Wave-2; remaining `31` `CUSTOM_BUILD` tasks queued for Wave 3)

---

## 1. Domain Breakdown (53 Tasks)

| Clinical Domain | Prefix | Tasks |
|---|---:|---:|
| Oncology & Hematology | `big6_onc_*` | 13 |
| Cardiology & Vascular | `big6_cv_*` | 10 |
| Infectious Disease, Respiratory, OB/Peds & Safety | `big6_idrs_*` | 10 |
| Neurology, Psychiatry & Addiction | `big6_np_*` | 9 |
| Metabolic, Renal & GI | `big6_mrgi_*` | 8 |
| Surgery, Ortho & MSK | `big6_surg_*` | 3 |
| **Total** | | **53** |

Database coverage design across the US Big Six (`CCAE`, `MDCD`, `MDCR`, `OPTUM_CLAIMS`, `OPTUM_EHR`, `HEALTHVERITY`):
- `39` tasks target all `6/6` databases
- `7` young / pediatric / maternal tasks target `5/6` (excl. `MDCR`)
- `3` geriatric tasks target `5/6` (excl. `MDCD` or `CCAE`)
- `4` all-cause mortality tasks target `3/6` databases with populated `death` tables (`OPTUM_CLAIMS`, `OPTUM_EHR`, `HEALTHVERITY`)

---

## 2. Static PhenotypeLibrary Audit & Look-Ahead Elimination

All `41` PhenotypeLibrary definitions referenced by Wave 2 were statically audited prior to building. Zero look-ahead (`> 0` days) remains in any Wave-2 target cohort:

| PhenotypeLibrary Cohort | Issue Detected | Wave-2 Resolution |
|---|---|---|
| `PL#134` (ADHD) | `+365d` future confirmation look-ahead | Replaced by `#93053` (causal Youth/Young Adult ADHD age 12–35) |
| `PL#290` (Thyroiditis) | `+365d` future confirmation look-ahead | Replaced by `#93037` (causal autoimmune thyroiditis, 0 look-ahead) |
| `PL#739` (ITP) | `+7d` future look-ahead | Replaced by `#93036` (causal ITP, 0 look-ahead) |
| `PL#220` (Angioedema) | `+3d` future look-ahead | Replaced by `#93040` (causal angioedema, 0 look-ahead) |
| `PL#208` (Febrile Neutropenia) | `+1d` look-ahead | Replaced by `#93029` (causal IP/ED febrile neutropenia, 14d ERA) |
| `PL#992` (DKA) | `+1d` look-ahead | Replaced by `#93022` (causal IP/ED DKA, 14d ERA) |
| `PL#930`, `PL#931`, `PL#957`, `PL#1330`, `PL#1433` | Repaired in Wave 1B | Reused directly (`#91930`, `#91931`, `#91957`, `#92330`, `#92433`) |

---

## 3. Athena Vocabulary Resolution Highlights (Verified Live)

- **US CPT4 → SNOMED non-standard mappings:** Modern OMOP vocabularies map key surgical CPT4 codes to standard SNOMED procedures — both CPT4 and mapped SNOMED roots are included so cohorts fire across US claims (`CPT4`) and EHR (`SNOMED`):
  - Sleeve gastrectomy (`43775` → `4122328`) & RYGB (`43846` → `40483730`) in `#93020`
  - Intravitreal injection (`67028` → `4334590`) & vitrectomy (`67036` → `4314406`) in `#93034`
  - Fem-pop / distal lower-extremity arterial bypass (`35556/35566/35571/35583` → `4175600/4052256/4049680`) in `#93005`
  - 2023+ ventral/incisional hernia CPT4 codes (`49591–49618` → `1552264–1552275`) alongside legacy CPT4 + SNOMED in `#93045`
- **Systemic vs. Topical/Ophthalmic Drug Routes:** Explicitly excluded all `66` topical/ophthalmic NSAID `Clinical Drug Form`s from `#93013` (`ATC M01A` systemic NSAIDs) and `14` topical antineoplastic forms from `#93061`. Live IPCI `drug_route_v3.csv` confirmed **0% topical/ophthalmic leakage** in both cohorts.

---

## 4. Live IPCI `duckyS.duckdb` Verification (`TaskDiagnosticsV3` M1–M7)

All `88` Wave-2 cohorts generated cleanly on IPCI (`0` SQL errors) and all `53` tasks completed `TaskDiagnosticsV3` M1–M7 (`minCellCount = 5`, `0` privacy violations across all `6` diagnostic CSVs).

### 3 Critical Concept-Hierarchy Bugs Caught & Fixed Pre-Production

Live IPCI M1 (`index_codes_v3.csv`) and M7 (`drug_route_v3.csv`) caught three non-obvious vocabulary traps before shipping to the US Big Six:

1. **`#93061` (Systemic Antineoplastics, `ATC L01`):**
   - *Caught:* `32.8%` **`celecoxib` (`1118084`)** because WHO ATC classifies celecoxib under `L01XX33`!
   - *Fixed:* Excluded `1118084` (`celecoxib`) + `14` topical `ATC L01` forms.
   - *Re-verified on IPCI:* **0% celecoxib, 0% topical**; top drugs are capecitabine, methotrexate (nested in malignancy), carboplatin IV, hydroxyurea, doxorubicin IV, paclitaxel IV, cyclophosphamide, melphalan, rituximab IV, temozolomide. Task **`big6_onc_cancer_systemic_to_mortality_180d`** improved to **`PASS_V3`** (`pop = 6,224`, `ev = 689`, `11.07%` 180-day mortality, `syAUC = 0.558`).

2. **`#93024` (Acute Traumatic Brain Injury, IP/ED):**
   - *Caught:* SNOMED `437409` (`Intracranial injury`) subsumes `381316` (`Cerebrovascular accident`), `443454` (`Cerebral infarction`), and `379778` (`Multi-infarct dementia`), while `4132546` (`Traumatic brain injury`) subsumes `4090535` (`Sunstroke`) — causing `95%` stroke contamination on first run!
   - *Fixed:* Restricted `437409` to `includeDescendants = FALSE` (exact match only), included the true traumatic `S06*` roots (`4132546`, `4136546`, `4017107`, `42873157`, `437385`, `444198`, `436526`, `437106`, `378165`), and explicitly excluded `4090535`, `381591`, `381316`, `443454`, and `379778`.
   - *Re-verified on IPCI:* **100.0% pure TBI** (`61.0%` traumatic subdural hematoma, `26.9%` contusion of cerebrum, `9.2%` cerebral hemorrhage due to trauma, `3.5%` traumatic extradural hematoma; **0% stroke/infarction/dementia/sunstroke**; `pop = 490`, `ev = 12`, `2.45%` 2-year PTE rate).

3. **`#93054` (Incident Substance Use Disorder):**
   - *Caught:* SNOMED `4279309` (`Substance abuse`) subsumes `437264` (`Tobacco dependence syndrome`, `38.8%` of outcomes).
   - *Fixed:* Dropped `4279309` and explicitly excluded `437264` (`Tobacco dependence syndrome`) & `4209423` (`Nicotine dependence`).
   - *Re-verified on IPCI:* **0% tobacco/nicotine** (`34.1%` cannabis dependence, `18.9%` cannabis abuse, `16.8%` alcohol abuse, `15.1%` alcohol dependence, `13.5%` persistent alcohol abuse, `11.9%` cocaine dependence, `6.5%` psychostimulant dependence, plus opioid dependence/abuse; `pop = 18,713`, `ev = 185`, `0.99%` 3-year rate).

### 2 TAR Blanking Refinements Verified on IPCI

- `big6_mrgi_15_masld_nafld_to_cirrhosis_decompensation_5y`: `riskWindowStart` bumped `30d → 90d` (`early_ratio` dropped from `10.6x` → **`0.00x`**).
- `big6_np_first_seizure_to_epilepsy_2y`: `riskWindowStart` bumped `15d → 30d` (`early_ratio` dropped under threshold to **`4.02x`**).

### Summary of Non-Low-Event IPCI Tasks (`events >= 100`, GP-EHR Baseline)

Because IPCI is a Dutch GP EHR (sparse inpatient procedure & CPT4 codes), `42/53` Wave-2 tasks are hospital/procedure-heavy (`LOW_EVENTS` on GP IPCI, designed for US claims & hospital EHRs). Of the `11` tasks with `>= 100` IPCI events, `5` passed `PASS_V3` immediately on GP data (`big6_mrgi_05_prediabetes_to_incident_t2dm_3y`, `big6_idrs_peds_wheeze_eczema_asthma_5y`, `big6_cv_hf_discharge_to_mortality_1y`, `big6_onc_cancer_systemic_to_mortality_180d`, `big6_onc_aml_to_mortality_1y`), and the remaining `6` showed clean clinical index codes with expected GP practice-level `pct_zero_event_sites` sparsity.

---

## 5. Package QA & Production Launch Command

- **`R CMD check --no-manual PredictionTaskCatalogue_0.4.0.tar.gz`:** **`Status: OK`** (`0` errors, `0` warnings, `0` notes)
- **Dialect test:** All `139` bundled cohorts × `8` OHDSI SQL dialects (`1,112` translations) verified
- **Zero-lookahead test:** All `97` tasks across `wave1` + `wave2` verified `0` look-ahead in target cohorts
- **Privacy gate:** `assertNoSmallCells(..., minCellCount = 5L)` passed with `0` violations across all diagnostic CSVs

```powershell
git pull
Rscript -e 'install.packages("pkg", repos = NULL, type = "source", INSTALL_opts = "--no-multiarch")'
Rscript pkg\extras\runCatalogueScreening.R --wave=wave2
```
