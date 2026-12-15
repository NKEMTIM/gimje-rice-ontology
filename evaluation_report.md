# Evaluation Report — Gimje Rice-Field CH4 Knowledge Graph

Prepared by Mmoya Patience Nkem for Smart Convergence, Suncheon National University, December 2026. The author selected the dataset and scope, directed the ontology design and data modelling, reviewed the generated code, and ran the reasoner and evaluation checks. AI coding assistants (Antigravity, Claude) were used for implementation support.

Generated directly from `evaluate.py` (raw unedited verification outputs; original data, `ontology/`, and `output/` untouched).

## 1. Graph Re-Parse Verification (`rdflib.Graph`)

```text
ontology/rice_ch4.ttl:                   893 triples  [PARSE OK]
output/data.ttl:                      67,146 triples  [PARSE OK]
output/inferred.ttl:                  26,526 triples  [PARSE OK]
ontology + data.ttl:                  68,039 triples  [PARSE OK]
ontology + data.ttl + inferred.ttl:   94,565 triples  [PARSE OK]
```

## 2. Core Entity & Anomaly Counts (`output/data.ttl`)

```text
Entity / Anomaly                             Actual   Expected   Status
------------------------------------------------------------------------
FieldPlot                                        60         60       OK
DailyWeatherRecord                              418        418       OK
FieldDayRecord                                 8391       8391       OK
MethaneFluxObservation                         1422       1422       OK
WaterLabelMismatchFlag (mismatch plots)           6          6       OK
NegativeFluxFlag (negative fluxes)               31         31       OK
```

## 3. Plot Exactly-One Link Cardinality Check (All 60 Plots)

```text
Property                    Plots with == 1   Violations   Status
------------------------------------------------------------------
rice:hasRiceVariety                  60 / 60            0       OK
rice:inGrowingSeason                 60 / 60            0       OK
rice:locatedAtSite                   60 / 60            0       OK
rice:reportedInStudy                 60 / 60            0       OK
```

## 4. 30 Random RDF Records (seed=42) vs Original Excel/CSV Values

```text
Part A: 10 Random FieldPlot Records vs input_fields_meta.xlsx
field_id         yr variety      wm                rdf_ch4    xls_ch4  rdf_yld  xls_yld   Status
------------------------------------------------------------------------------------------------
GJ2024010132   2024 sindongjin   cf                44.2868    44.2868   697.90   697.90       OK
GJ2022010132   2022 dongjinchal  md_21days         37.7583    37.7583   757.12   757.12       OK
GJ2022010112   2022 dongjinchal  cf                42.2271    42.2271   829.90   829.90       OK
GJ2024010153   2024 sindongjin   md_14days+awd     28.7958    28.7958   809.70   809.70       OK
GJ2022010163   2022 dongjinchal  md_28days+awd     12.4752    12.4752   617.50   617.50       OK
GJ2022010161   2022 dongjinchal  md_28days+awd      6.7357     6.7357   650.90   650.90       OK
GJ2022010153   2022 dongjinchal  md_14days+awd     57.6681    57.6681   730.80   730.80       OK
GJ2022010133   2022 dongjinchal  md_21days         32.9729    32.9729   784.80   784.80       OK
GJ2024010233   2024 sindongjin   cf                45.3946    45.3946   714.50   714.50       OK
GJ2022010131   2022 dongjinchal  md_21days         68.0620    68.0620   778.60   778.60       OK

Part B: 10 Random FieldDayRecord Records vs ch4/ch4/<field_id>.csv
field_id        DAT  rdf_tavg  csv_tavg  rdf_rain  csv_rain course      rdf_flux   csv_flux  Status
----------------------------------------------------------------------------------------------------
GJ2022010142     35     24.80     24.80     38.50     38.50 drainage     <blank>    <blank>      OK
GJ2024010212     84     29.80     29.80      0.00      0.00 flooding     <blank>    <blank>      OK
GJ2022010121    104     21.60     21.60      2.50      2.50 flooding     <blank>    <blank>      OK
GJ2022010121     72     28.00     28.00      0.00      0.00 flooding     <blank>    <blank>      OK
GJ2022010143      7     18.00     18.00      1.00      1.00 flooding     <blank>    <blank>      OK
GJ2023010132    122     20.20     20.20      0.00      0.00 drainage     <blank>    <blank>      OK
GJ2023010141     77     23.10     23.10    115.00    115.00 flooding     <blank>    <blank>      OK
GJ2024010243     31     23.50     23.50      0.00      0.00 flooding     <blank>    <blank>      OK
GJ2022010121     18     19.00     19.00      0.00      0.00 flooding     <blank>    <blank>      OK
GJ2023010123     71     29.80     29.80      0.00      0.00 flooding     <blank>    <blank>      OK

Part C: 10 Random MethaneFluxObservation Records vs ch4/ch4/<field_id>.csv
field_id        DAT  rdf_tavg  csv_tavg  rdf_rain  csv_rain course      rdf_flux   csv_flux  Status
----------------------------------------------------------------------------------------------------
GJ2024010231    126     21.90     21.90      0.00      0.00 drainage     0.01339    0.01339      OK
GJ2024010142     64     28.20     28.20      0.00      0.00 flooding     0.33401    0.33401      OK
GJ2023010151    117     23.50     23.50      0.00      0.00 awd          0.10319    0.10319      OK
GJ2022010153     22     21.70     21.70      0.00      0.00 flooding     0.16903    0.16903      OK
GJ2024010111     88     27.40     27.40      0.00      0.00 flooding     0.15310    0.15310      OK
GJ2024010211      9     19.80     19.80      0.00      0.00 flooding     0.00250    0.00250      OK
GJ2022010163    103     21.00     21.00      3.50      3.50 awd          0.05152    0.05152      OK
GJ2022010111     61     24.90     24.90      1.00      1.00 flooding     0.57970    0.57970      OK
GJ2022010142     36     24.30     24.30     63.50     63.50 drainage     0.16995    0.16995      OK
GJ2023010152     28     21.90     21.90      0.00      0.00 flooding     0.26534    0.26534      OK

Random Sample Summary (seed=42): 30 / 30 exact matches (0 mismatches)
```

## 5. SPARQL 1.1 Queries vs Independent Pandas Calculations (CQ1–CQ8)

```text
Query 1 (cq1_water_management_summary.rq) — Seasonal CH4 & Grain Yield (AVG, MIN, MAX) by Year x Water Management
year water_mgmt       n    sp_ch4    pd_ch4  sp_avgY  sp_minY  pd_minY  sp_maxY  pd_maxY  max_delta  Status
------------------------------------------------------------------------------------------------------------
2022 cf               3   41.7012   41.7012   806.70   753.20   753.20   837.00   837.00   1.14e-13      OK
2022 md_14days        3   30.0677   30.0677   664.57   585.70   585.70   714.40   714.40   0.00e+00      OK
2022 md_14days+awd    3   57.6385   57.6385   790.69   730.80   730.80   851.80   851.80   1.14e-13      OK
2022 md_21days        3   46.2644   46.2644   773.51   757.12   757.12   784.80   784.80   0.00e+00      OK
2022 md_28days        3   29.1571   29.1571   722.43   643.80   643.80   826.10   826.10   0.00e+00      OK
2022 md_28days+awd    3   10.0411   10.0411   625.19   607.18   607.18   650.90   650.90   1.14e-13      OK
2023 cf               3   52.9699   52.9699   810.40   777.20   777.20   870.00   870.00   7.11e-15      OK
2023 md_14days        3   12.0161   12.0161   664.83   550.70   550.70   745.80   745.80   1.78e-15      OK
2023 md_14days+awd    3   23.4611   23.4611   781.50   746.10   746.10   822.70   822.70   0.00e+00      OK
2023 md_21days        3   22.9132   22.9132   726.40   706.30   706.30   747.70   747.70   3.55e-15      OK
2023 md_21days+awd    3   47.7476   47.7476   915.33   890.70   890.70   950.50   950.50   7.11e-15      OK
2024 cf              15   31.7394   31.7394   729.67   619.70   619.70   851.70   851.70   0.00e+00      OK
2024 md_14days        3   32.5931   32.5931   842.30   794.40   794.40   912.90   912.90   1.14e-13      OK
2024 md_14days+awd    3   28.2691   28.2691   712.33   647.80   647.80   809.70   809.70   0.00e+00      OK
2024 md_21days        3   24.3405   24.3405   717.67   655.90   655.90   771.30   771.30   3.55e-15      OK
2024 md_21days+awd    3   10.7937   10.7937   792.47   768.70   768.70   837.70   837.70   0.00e+00      OK

Query 2 (cq2_year_variety_comparison.rq) — Seasonal CH4 & Grain Yield by Year x Rice Variety
year variety       sp_n pd_n     sp_ch4     pd_ch4    sp_yld    pd_yld  max_delta  Status
-------------------------------------------------------------------------------------------
2022 dongjinchal     18   18    35.8117    35.8117   730.514   730.514   1.14e-13      OK
2023 chamdongjin     15   15    31.8216    31.8216   779.693   779.693   1.14e-13      OK
2024 sindongjin      27   27    28.2993    28.2993   745.900   745.900   0.00e+00      OK

Query 3 (cq3_daily_flux_by_water_state.rq) — Measured Daily CH4 Flux, Distinct Calendar Days & Peak DAT(s)
course     sp_obs pd_obs sp_days pd_days     sp_avg     pd_avg     sp_max peak_dats   max_delta  Status
-----------------------------------------------------------------------------------------------------------
flooding      990    990      66      66   0.265793   0.265793   1.080715 92           5.55e-17      OK
awd            90     90      15      15   0.255119   0.255119   0.798991 94           0.00e+00      OK
drainage      342    342      27      27   0.229083   0.229083   1.608960 41           2.78e-17      OK

Detailed / Per-Plot Competency Queries (CQ4 detailed, CQ7 per plot, CQ8 per plot) vs Pandas
  CQ4 detailed (cq4_detailed_weather_flux.rq):       rows=298/298, weather_days=76/76, obs=234/234, Not_sampled=64/64 -> OK
  CQ7 per plot (cq7_per_plot_provenance.rq):         rows=60 (unique=60) / 60 -> OK
  CQ8 per plot (cq8_per_plot_sampling_coverage.rq):  plots=60/60, total=8,391/8,391, measured=1,422/1,422, unmeasured=6,969/6,969, additivity=True -> OK
```

## 6. Seven Inferred Classes (RDF `inferred.ttl`) vs Independent Pandas Counts

```text
Defined Class              Asserted  Inferred   Pandas Reasoner                      Status
--------------------------------------------------------------------------------------------
rice:HotDay                       0        61       61 script + HermiT (Owlready2)       OK
rice:HeavyRainDay                 0        15       15 script + HermiT (Owlready2)       OK
rice:NegativeFluxObservation        0        31       31 script + HermiT (Owlready2)       OK
rice:MeasuredFieldDay             0      1422     1422 owlrl + HermiT (Owlready2)        OK
rice:AWDFieldDay                  0       477      477 owlrl + HermiT (Owlready2)        OK
rice:AWDManagedPlot               0        18       18 owlrl + HermiT (Owlready2)        OK
rice:WaterLabelMismatchPlot        0         6        6 owlrl + HermiT (Owlready2)        OK
```

**Overall Evaluation Status:** `ALL CHECKS PASSED`
