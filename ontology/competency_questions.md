# Phase 1 — Ontology Design & Competency Questions

## 1. Overview
The ontology [rice_ch4.ttl](rice_ch4.ttl) models the **Gimje Rice-Field Methane (CH4) & Water Management Dataset (2022–2024)** in **OWL 2 DL** (Turtle syntax). It can be opened directly in **Protégé**, and was independently verified with the HermiT reasoner (run via Owlready2 in Python on the ontology plus data: consistent, 0 unsatisfiable classes, all 7 inferred counts matched).

### Reused W3C Standards (Self-Contained MIREOT Pattern)
- **SOSA / SSN (`sosa:`, `ssn:`)**: `sosa:FeatureOfInterest` (`FieldPlot`, `ExperimentSite`), `sosa:Observation` (`DailyWeatherRecord`, `MethaneFluxObservation`), `sosa:ObservableProperty`, `sosa:hasFeatureOfInterest`, `sosa:observedProperty`, `sosa:hasSimpleResult`, `ssn:Property`, `ssn:hasProperty`.
- **PROV-O (`prov:`)**: `prov:Entity` (`FieldPlot`, `GrowingSeason`, `ResearchStudy`, `FieldDayRecord`), `prov:Activity` (`FieldExperiment`), `prov:Agent` (`Researcher`), `prov:wasGeneratedBy`, `prov:wasDerivedFrom`, `prov:wasAssociatedWith`, `prov:wasAttributedTo`.
- **SKOS (`skos:`)**: `skos:ConceptScheme` and `skos:Concept` controlled vocabularies for `RiceVariety`, `WaterManagementRegime`, `WaterCourseState`, and `SoilTexture`, plus `skos:prefLabel`, `skos:notation`, and `skos:editorialNote`.
- **Dublin Core Terms (`dcterms:`)**: `dcterms:title`, `dcterms:description`, `dcterms:creator`, `dcterms:bibliographicCitation`, `dcterms:source`.

*(External terms are explicitly typed locally rather than fetched via remote `owl:imports` so Protégé works offline and HermiT stays strictly within OWL 2 DL.)*

---

## 2. Core Data-Modeling Decisions
1. **Weather modeled per site/year (`DailyWeatherRecord`)**:
   - Site 1 (`35.753, 126.868`) covers 2022 (139 days) and 2023 (137 days).
   - Site 2 (`35.798, 126.846`) covers 2024 (142 days).
   - Each of the 418 unique site-year days is stored once and linked from each plot's `FieldDayRecord` via `rice:hasDailyWeather`.
2. **Blank `ch4_flux` = "not measured"**:
   - `FieldDayRecord` has `maxQualifiedCardinality 1` on `rice:hasFieldDayFluxObservation`.
   - Only actual sampling days (1,422 rows) generate a `MethaneFluxObservation`; the 6,969 blank days simply have no flux observation triple (never converted to `0`).
3. **Transparent Data-Quality Flags (Non-Destructive)**:
   - `rice:WaterLabelMismatchFlag` flags the 6 plots in 2024 (`GJ2024010121–23`, `GJ2024010151–53`) whose Excel `water_management` label does not match their CSV `course_type` schedule.
   - `rice:NegativeFluxFlag` documents the 31 measured `ch4_flux < 0` observations without altering raw values.
4. **OWL 2 DL Datatype Compliance**:
   - All decimal measurements use `xsd:decimal` (consistent with HermiT numeric facet reasoning).
   - `planting_date` and `harvesting_date` use `xsd:dateTime` (because `xsd:date` is outside the standard OWL 2 DL datatype map and triggers HermiT errors).
   - `year` and `DAT` use `xsd:integer`; all qualified cardinalities use `xsd:nonNegativeInteger`.

---

## 3. Description Logic (DL) Axioms Summary

### A. Exactly-One / Cardinality Restrictions
- **`rice:FieldPlot`**: exactly 1 `hasFieldId` (`xsd:string`), `hasRiceVariety` (`RiceVariety`), `hasWaterManagement` (`WaterManagementRegime`), `hasSoilTexture` (`SoilTexture`), `locatedAtSite` (`ExperimentSite`), `belongsToExperiment` (`FieldExperiment`), `inGrowingSeason` (`GrowingSeason`), `reportedInStudy` (`ResearchStudy`), `hasReplicateNumber` (`xsd:integer`), `hasPlantingDate` (`xsd:dateTime`), `hasHarvestingDate` (`xsd:dateTime`), `hasGrainYield` (`xsd:decimal`), `hasSeasonalCH4` (`xsd:decimal`).
- **`rice:ExperimentSite`**: exactly 1 `hasLatitude` (`xsd:decimal`), `hasLongitude` (`xsd:decimal`).
- **`rice:GrowingSeason`**: exactly 1 `hasYear` (`xsd:integer`), `atSite` (`ExperimentSite`).
- **`rice:FieldExperiment`**: exactly 1 `inGrowingSeason` (`GrowingSeason`), `directedBy` (`Researcher`).
- **`rice:DailyWeatherRecord`**: exactly 1 `inGrowingSeason`, `observedAtSite`, `hasDAT`, `hasAverageTemperature`, `hasRainfall`.
- **`rice:FieldDayRecord`**: exactly 1 `forPlot`, `hasDAT`, `hasDailyWeather`, `hasWaterCourseState`; **at most 1** (`maxQualifiedCardinality 1`) `hasFieldDayFluxObservation`.
- **`rice:MethaneFluxObservation`**: exactly 1 `observedPlot`, `recordedOnFieldDay`, `hasDAT`, `hasMethaneFlux`, and `sosa:observedProperty value rice:Prop_MethaneFlux`.

### B. Domain & Range on Every Property
- Every `owl:ObjectProperty` (28 total: 8 reused W3C + 20 `rice:`) and every `owl:DatatypeProperty` (17 total: 1 reused SOSA + 16 `rice:`) declares both `rdfs:domain` and `rdfs:range`.
- Shared properties (`rice:inGrowingSeason`, `rice:hasDAT`, `rice:hasDataQualityFlag`) use explicit `owl:unionOf` domains so they never conflict with class disjointness.

### C. Disjoint Classes (`owl:AllDisjointClasses`)
1. **Core entities (13 mutually disjoint classes)**: `ExperimentSite`, `GrowingSeason`, `Researcher`, `ResearchStudy`, `FieldExperiment`, `FieldPlot`, `DailyWeatherRecord`, `FieldDayRecord`, `MethaneFluxObservation`, `DataQualityFlag`, `skos:Concept`, `skos:ConceptScheme`, `sosa:ObservableProperty`.
2. **SKOS concept categories (4 mutually disjoint)**: `RiceVariety`, `WaterManagementRegime`, `WaterCourseState`, `SoilTexture`.
3. **Water management subtypes (3 mutually disjoint)**: `ContinuousFloodingRegime`, `MidSeasonDrainageOnlyRegime`, `MidSeasonDrainageWithAWDRegime`.
4. **Data-quality flag subtypes (2 mutually disjoint)**: `WaterLabelMismatchFlag`, `NegativeFluxFlag`.
*(Note: `HotDay` and `HeavyRainDay` are intentionally NOT disjoint because a single day can be both hot and heavily rainy.)*

### D. Defined (Equivalent) Classes for Reasoner Classification
| Defined Class | DL Definition (`owl:equivalentClass`) | Reasoning Method | Inferred Count |
| :--- | :--- | :--- | :---: |
| **`rice:HotDay`** | `DailyWeatherRecord ⊓ ∃hasAverageTemperature.xsd:decimal[>= 28.0]` | Custom ontology-driven facet script (`reasoning/run_reasoning.py`), verified by **HermiT** | **61** site-year days |
| **`rice:HeavyRainDay`** | `DailyWeatherRecord ⊓ ∃hasRainfall.xsd:decimal[>= 50.0]` | Custom ontology-driven facet script (`reasoning/run_reasoning.py`), verified by **HermiT** | **15** site-year days |
| **`rice:NegativeFluxObservation`** | `MethaneFluxObservation ⊓ ∃hasMethaneFlux.xsd:decimal[< 0.0]` | Custom ontology-driven facet script (`reasoning/run_reasoning.py`), verified by **HermiT** | **31** flux observations |
| **`rice:MeasuredFieldDay`** | `FieldDayRecord ⊓ ∃hasFieldDayFluxObservation.MethaneFluxObservation` | **`owlrl`** (`OWLRL_Semantics`), verified by **HermiT** | **1,422** field-day records |
| **`rice:AWDFieldDay`** | `FieldDayRecord ⊓ ∃hasWaterCourseState.{CourseState_AWD}` | **`owlrl`** (`OWLRL_Semantics`), verified by **HermiT** | **477** field-day records |
| **`rice:AWDManagedPlot`** | `FieldPlot ⊓ ∃hasWaterManagement.MidSeasonDrainageWithAWDRegime` | **`owlrl`** (`OWLRL_Semantics`), verified by **HermiT** | **18** plots |
| **`rice:WaterLabelMismatchPlot`** | `FieldPlot ⊓ ∃hasDataQualityFlag.WaterLabelMismatchFlag` | **`owlrl`** (`OWLRL_Semantics`), verified by **HermiT** | **6** plots |

**Reasoning Provenance Note:**
- **`owlrl` (OWL 2 RL)** inferred the four OWL 2 RL-expressible defined classes: `MeasuredFieldDay` (1,422), `AWDFieldDay` (477), `AWDManagedPlot` (18), and `WaterLabelMismatchPlot` (6), as well as RDFS/OWL subclass, subproperty, and inverse-property entailments.
- Because OWL 2 RL excludes XSD datatype facet restrictions (`owl:withRestrictions`), the three datatype-facet classes (**`HotDay`** = 61, **`HeavyRainDay`** = 15, **`NegativeFluxObservation`** = 31) were materialized by a custom script ([run_reasoning.py](../reasoning/run_reasoning.py)) that reads the ontology's own `owl:equivalentClass` / `owl:withRestrictions` axioms directly, and all seven inferred counts were independently verified with the HermiT reasoner (run via Owlready2 in Python on the ontology plus data: consistent, 0 unsatisfiable classes, all 7 inferred counts matched).

---

## 4. Competency Questions (CQs) & Independent Verification Status

All 8 competency questions (11 SPARQL 1.1 queries total) have been independently verified against pandas calculations on the original Excel/CSV dataset via `queries/verify_all_cqs.py` (0 discrepancies; max numeric delta `<= 1.14e-13`; zero duplicate counting).

1. **CQ1 (Water management & CH4) — Complete**
   - *Question*: What are the average, minimum, and maximum `seasonal_ch4` and `grain_yield` across each `WaterManagementRegime` and year?
   - *Query*: `queries/cq1_water_management_summary.rq` (16 rows; 60 distinct plots total).
   - *Returns*: `year`, `water_management`, `plot_count`, `avg_seasonal_ch4`, `min_seasonal_ch4`, `max_seasonal_ch4`, `avg_grain_yield`, `min_grain_yield`, `max_grain_yield`.
2. **CQ2 (Year & variety comparison) — Complete**
   - *Question*: How do seasonal CH4 emissions and grain yields compare across the 2022 (`dongjinchal`), 2023 (`chamdongjin`), and 2024 (`sindongjin`) growing seasons?
   - *Query*: `queries/cq2_year_variety_comparison.rq` (3 rows; 18 + 15 + 27 = 60 plots).
   - *Returns*: `year`, `rice_variety`, `plot_count`, `avg_seasonal_ch4`, `avg_grain_yield`, `min_seasonal_ch4`, `max_seasonal_ch4`.
3. **CQ3 (Daily flux & water state) — Complete**
   - *Question*: How does measured `ch4_flux` vary across daily `course_type` states (`flooding`, `drainage`, `awd`), and on which `DAT` days do emissions peak?
   - *Query*: `queries/cq3_daily_flux_by_water_state.rq` (3 rows; 990 + 90 + 342 = 1,422 measured observations; pre-aggregated subquery prevents join duplication and preserves all tied peak DATs).
   - *Returns*: `course_type`, `measured_obs_count` (measured field-day rows), `distinct_calendar_days` (distinct site-year-DAT: 66 flooding, 15 awd, 27 drainage), `avg_ch4_flux`, `min_ch4_flux`, `max_ch4_flux`, `peak_flux_dats` (all tied DATs: `92` flooding, `94` awd, `41` drainage), and `peak_flux_details`. Missing flux is never treated as zero.
4. **CQ4 (Inferred weather extremes) — Complete**
   - *Question*: Which site-year days are inferred as `HotDay` (`tavg >= 28 °C`) or `HeavyRainDay` (`rain_mm >= 50 mm per day`), and what methane fluxes were observed on those days?
   - *Queries*:
     - Annual summary: `queries/cq4_inferred_hot_and_heavy_rain_days.rq` (6 rows: `inferred_class`, `year`, `inferred_weather_days`, `measured_flux_obs_on_days`, `avg_ch4_flux_on_days`, showing `"not sampled"` when 0 observations occur).
     - Detailed per-day query: `queries/cq4_detailed_weather_flux.rq` (298 rows covering all **76** distinct extreme weather days — **61** `HotDay` + **15** `HeavyRainDay` — paired with **234** measured CH4 observations via `OPTIONAL` and **64** unsampled weather-day rows preserved explicitly as `"Not sampled"`).
   - *Returns (detailed)*: `inferred_class`, `year`, `site_label`, `dat`, `weather_value`, `weather_unit`, `field_id`, `ch4_flux`, `course_type`. Weather-day counts and methane observation counts are reported separately.
5. **CQ5 (Inferred negative flux anomalies) — Complete**
   - *Question*: Which observations are inferred as `NegativeFluxObservation` (`ch4_flux < 0`), and which plots, years, `DAT` values, and water states do they occur in?
   - *Query*: `queries/cq5_inferred_negative_flux.rq` (31 rows).
   - *Returns*: `field_id`, `year`, `dat`, `ch4_flux`, `course_type`, `water_management`.
6. **CQ6 (Data-quality audit) — Complete**
   - *Question*: Which plots are classified as `WaterLabelMismatchPlot`, and how does their Excel `water_management` label differ from their actual CSV daily `course_type` counts?
   - *Query*: `queries/cq6_inferred_water_label_mismatch.rq` (6 rows).
   - *Returns*: `field_id`, `year`, `excel_water_management`, `csv_flooding_days`, `csv_drainage_days`, `csv_awd_days`, `flag_note`.
7. **CQ7 (Provenance & site tracking) — Complete**
   - *Question*: Which research study, director, site coordinates, and experiment (`Exp 01` vs. `Exp 02`) produced each plot?
   - *Queries*:
     - Grouped experiment summary: `queries/cq7_provenance_and_sites.rq` (4 rows: `year`, `exp_code`, `study_label`, `director_label`, `lat`, `lon`, `plot_count`).
     - Plot-level query: `queries/cq7_per_plot_provenance.rq` (60 rows — every plot represented exactly once via inferred PROV-O superproperties `prov:wasDerivedFrom`, `prov:wasGeneratedBy`, `prov:wasAssociatedWith`).
   - *Returns (per plot)*: `field_id`, `year`, `exp_code`, `study_label`, `director_label`, `site_label`, `lat`, `lon`.
8. **CQ8 (Sampling coverage) — Complete**
   - *Question*: For each plot and year, how many `FieldDayRecord`s are classified as `MeasuredFieldDay` vs. unmeasured (blank `ch4_flux`)?
   - *Queries*:
     - Experiment-level aggregate: `queries/cq8_inferred_sampling_coverage.rq` (4 rows: `year`, `exp_code`, `total_plots`, `inferred_awd_managed_plots`, `total_field_days`, `inferred_measured_days`, `inferred_awd_days`).
     - Plot-level query: `queries/cq8_per_plot_sampling_coverage.rq` (60 rows — 1 row per plot; totals verified against pandas: `8,391` total field-days = `1,422` measured + `6,969` unmeasured; `measured + unmeasured = total` holds for every plot).
   - *Returns (per plot)*: `field_id`, `year`, `exp_code`, `water_management`, `total_field_days`, `measured_field_days`, `unmeasured_field_days`, `awd_field_days`.

---

## 5. Measurement Units & Provenance (Confirmed from Zenodo)
Dataset provenance confirmed from Zenodo record **DOI `10.5281/zenodo.17111992`** (<https://doi.org/10.5281/zenodo.17111992>):
- **Creator**: Hyoung Seok Lee, Rural Development Administration, Korea
- **License**: CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>)
- **Method / Version**: Static chambers; dataset version `v1`, published `2025-09-13`

All numeric measurement properties remain plain `xsd:decimal` in [rice_ch4.ttl](rice_ch4.ttl) so HermiT DL reasoning is unaffected; confirmed units are documented in `skos:definition` and `rdfs:comment`.

| Property | Source Column | Confirmed Unit / Status | Source |
| :--- | :--- | :--- | :--- |
| `rice:hasAverageTemperature` | CSV `tavg` | **degrees Celsius** (mean air temperature) — *Confirmed* | Zenodo DOI `10.5281/zenodo.17111992` |
| `rice:hasRainfall` | CSV `rain_mm` | **mm per day** — *Confirmed* | Zenodo DOI `10.5281/zenodo.17111992` |
| `rice:hasMethaneFlux` | CSV `ch4_flux` | **g CH4 m^-2 day^-1** (static chambers) — *Confirmed* | Unit from the Zenodo dataset description, DOI `10.5281/zenodo.17111992` |
| `rice:hasSeasonalCH4` | Excel `seasonal_ch4` | **kg CH4 ha^-1 season^-1** — *Confirmed* | Zenodo DOI `10.5281/zenodo.17111992` |
| `rice:hasGrainYield` | Excel `grain_yield` | **g m^-2** — *Confirmed* | Zenodo DOI `10.5281/zenodo.17111992` |
| `rice:hasLatitude` / `rice:hasLongitude` | Excel `LAT` / `LON` | **Assumed WGS84 decimal degrees (not stated in source)** — *Remaining assumption* | Not stated in source |

### Unit Scale Caveat (`ch4_flux` vs. `seasonal_ch4`)
> Units are taken from the Zenodo description (DOI `10.5281/zenodo.17111992`). A numerical check over all 60 plots (trapezoid integral of `ch4_flux` vs. `seasonal_ch4`, median ratio **1.006**, range `0.997–1.207`; see [05_units_check.py](../proof/05_units_check.py) and [05_units_check.txt](../proof/output/05_units_check.txt)) shows the two values on the same scale, which is inconsistent with the stated `g m^-2` vs. `kg ha^-1` units (factor 10). This is **not corrected here** — the Zenodo unit labels are preserved verbatim and documented in `skos:editorialNote` on both `rice:hasMethaneFlux` and `rice:hasSeasonalCH4`; the dataset creator should confirm.
