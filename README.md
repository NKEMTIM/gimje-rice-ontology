# Gimje Rice-Field Methane (CH4) Semantic Web Service

> Prepared by Mmoya Patience Nkem for Smart Convergence, Suncheon National University, December 2026. The author selected the dataset and scope, directed the ontology design and data modelling, reviewed the generated code, and ran the reasoner and evaluation checks. AI coding assistants (Antigravity, Claude) were used for implementation support.

An ontology-based Semantic Web service and RDF Knowledge Graph for the **Gimje Rice-Field Methane (CH4) & Water Management Dataset (2022–2024)**.

The project combines:
- a self-contained **OWL 2 DL** ontology reusing W3C **SOSA/SSN**, **PROV-O**, **SKOS**, and **Dublin Core Terms (`dcterms`)**,
- a read-only ETL pipeline converting the Excel metadata and 60 daily CSV files into asserted RDF (`output/data.ttl`) validated with **SHACL**,
- pre-materialized **OWL reasoning** (`output/inferred.ttl`) classifying 7 defined classes plus SOSA/PROV-O/inverse entailments,
- a **FastAPI + `rdflib`** web application with interactive filtering, local vendored Chart.js visualizations, preset SPARQL 1.1 queries, Turtle & RDF/XML downloads, and transparent data-quality reporting,
- an automated evaluation script (`evaluate.py` → `evaluation_report.md`) and full `pytest` suite (`22` tests).

---

## Ontology Diagram

![Gimje Rice-Field CH4 OWL 2 DL Ontology Diagram](docs/ontology_diagram.svg)

---

## How to Run Locally

### 1. Start the Semantic Web Service
From the project root (`Rice_Field_Project`):

```powershell
uvicorn app:app --host 0.0.0.0 --port 8000
```

Or using the `PORT` environment variable (same pattern used for cloud deployment):

```powershell
$env:PORT = "8000"
uvicorn app:app --host 0.0.0.0 --port $env:PORT
```

Open **<http://localhost:8000>** in your browser.
- The service loads `ontology/rice_ch4.ttl` (893 triples), `output/data.ttl` (67,146 triples), and `output/inferred.ttl` (26,526 triples) **once at startup** (`94,565` triples total).
- It does **not** read raw Excel/CSV files at runtime and does **not** run a live DL reasoner on web requests.

### 2. Run the Evaluation & Automated Tests

```powershell
python evaluate.py
python -m pytest -v
```

### 3. Optional: Regenerate RDF / SHACL / Reasoning Outputs (Read-Only on Raw Data)

```powershell
python etl/build_kg.py
python shacl/validate.py
python reasoning/run_reasoning.py
python queries/run_queries.py
```

---

## Project Layout

```text
Rice_Field_Project/
├── app.py                              # FastAPI + rdflib Semantic Web service (uses PORT env var)
├── evaluate.py                         # Phase 5 automated evaluation script
├── evaluation_report.md                # Raw unedited evaluation output from evaluate.py
├── README.md                           # Project documentation
├── docs/
│   └── ontology_diagram.svg            # Vector ontology diagram (classes, properties, 7 defined classes)
├── ontology/
│   ├── rice_ch4.ttl                    # Self-contained OWL 2 DL ontology (893 triples; opens in Protégé)
│   └── competency_questions.md         # Competency questions (CQ1–CQ8), DL axioms, units & reasoning notes
├── etl/
│   └── build_kg.py                     # Read-only Excel/CSV -> RDF ETL pipeline
├── shacl/
│   ├── shapes.ttl                      # Compact SHACL shapes (cardinalities + anomaly warnings)
│   └── validate.py                     # pyshacl validation runner (0 Violations, 37 Warnings)
├── reasoning/
│   └── run_reasoning.py                # Materializes output/inferred.ttl (owlrl + ontology facet script)
├── queries/
│   ├── cq1_*.rq .. cq8_*.rq            # 8 curated SPARQL 1.1 competency-question queries
│   └── run_queries.py                  # Executes CQ1–CQ8 and cross-checks against pandas
├── output/
│   ├── data.ttl                        # Asserted instance graph (67,146 triples; separate from ontology)
│   ├── inferred.ttl                    # Pre-materialized inferred ABox triples (26,526 triples)
│   ├── inference_summary.json          # Reasoning provenance and inferred class summary
│   └── sparql_results.txt              # Saved SPARQL 1.1 query outputs
├── templates/                          # Jinja2 HTML templates (home, explore, inferred, sparql, downloads, quality)
├── static/
│   ├── style.css                       # Stylesheet
│   ├── chart.umd.min.js                # Local vendored Chart.js v4.4.4 (no external CDN)
│   └── favicon.svg                     # Favicon
├── tests/
│   ├── test_etl_shacl.py               # ETL counts, plot cardinalities, inferred counts, SHACL 0 violations
│   ├── test_explore.py                 # /explore response length, nav bar, local Chart.js, daily API, favicon
│   └── test_web_service.py             # All web routes, 8 SPARQL presets, APIs, Turtle & RDF/XML downloads
├── proof/                              # Independent verification scripts (pandas, round-trip, trapezoid units)
├── input_fields_meta.xlsx              # Original metadata (read-only, never modified)
└── ch4/ch4/*.csv                       # Original 60 daily plot CSVs (read-only, never modified)
```

---

## Dataset Provenance & License

- **Creator**: Hyoung Seok Lee, Rural Development Administration, Korea
- **DOI**: `10.5281/zenodo.17111992` (<https://doi.org/10.5281/zenodo.17111992>)
- **License**: CC BY 4.0 (<https://creativecommons.org/licenses/by/4.0/>)
- **Method & Version**: Static chambers; dataset version `v1`, published `2025-09-13`
- **Coverage**: 60 experimental rice-field plots across 3 growing seasons (`2022`, `2023`, `2024`), 2 geographic sites, 418 unique site-year daily weather records, 8,391 field-day records, and 1,422 measured `ch4_flux` observations (6,969 blank cells treated as *not measured*, never converted to `0`).

Original source files (`input_fields_meta.xlsx` and `ch4/ch4/*.csv`) are strictly read-only and never modified.

---

## Reasoning Approach & Inferred Classes

The ontology defines **7 equivalent (defined) classes** (`owl:equivalentClass`) that have **0 asserted instances** in `output/data.ttl` and are classified purely by inference into `output/inferred.ttl`:

1. **Inferred by `owlrl` (OWL 2 RL — `OWLRL_Semantics`)** — 4 defined classes + RDFS/OWL subclass, SOSA/PROV-O subproperty, and `owl:inverseOf` entailments:
   - `rice:MeasuredFieldDay` (**1,422**)
   - `rice:AWDFieldDay` (**477**)
   - `rice:AWDManagedPlot` (**18**)
   - `rice:WaterLabelMismatchPlot` (**6**)
2. **Materialized by custom ontology-driven script & independently verified with HermiT** — 3 datatype-facet classes:
   - Because OWL 2 RL does not evaluate XSD datatype facet restrictions (`owl:withRestrictions`), the three datatype-facet classes were materialized offline by `reasoning/run_reasoning.py`, which reads the ontology's own `owl:equivalentClass` / `owl:withRestrictions` axioms directly from `ontology/rice_ch4.ttl`:
     - `rice:HotDay` (`tavg >= 28.0 °C`) — **61**
     - `rice:HeavyRainDay` (`rain_mm >= 50.0 mm per day`) — **15**
     - `rice:NegativeFluxObservation` (`ch4_flux < 0.0 g CH4 m^-2 day^-1`) — **31**
3. **Independent OWL 2 DL Verification**:
   - The full ontology plus asserted data (`ontology/rice_ch4.ttl` + `output/data.ttl`) was independently verified with the **HermiT** reasoner (run via **Owlready2** in Python: consistent, 0 unsatisfiable classes, all 7 inferred counts matched). All 7 counts also match independent pandas checks (`evaluate.py` and `proof/02_pandas_check.py`).
   - `ontology/rice_ch4.ttl` is self-contained OWL 2 DL and can also be opened directly in Protégé.

---

## Measurement Units & Scale Caveat

All measurement properties are stored as plain `xsd:decimal` with units documented in `skos:definition` / `rdfs:comment` from Zenodo DOI `10.5281/zenodo.17111992`:
- `rice:hasAverageTemperature`: degrees Celsius (mean air temperature)
- `rice:hasRainfall`: mm per day
- `rice:hasMethaneFlux`: `g CH4 m^-2 day^-1`
- `rice:hasSeasonalCH4`: `kg CH4 ha^-1 season^-1`
- `rice:hasGrainYield`: `g m^-2`
- `rice:hasLatitude` / `rice:hasLongitude`: assumed WGS84 decimal degrees (not stated in source)

### Unit Caveat (`ch4_flux` vs. `seasonal_ch4`)
Units are taken from the Zenodo description (DOI `10.5281/zenodo.17111992`). A numerical check over all 60 plots (trapezoid integral of `ch4_flux` vs. `seasonal_ch4`, median ratio **1.006**, range `0.997–1.207`; see `proof/05_units_check.py` and `proof/output/05_units_check.txt`) shows the two values on the same scale, which is inconsistent with the stated `g m^-2` vs. `kg ha^-1` units (factor 10). This is **not corrected here**; both properties carry an explicit `skos:editorialNote` in `ontology/rice_ch4.ttl`, and the dataset creator should confirm.
