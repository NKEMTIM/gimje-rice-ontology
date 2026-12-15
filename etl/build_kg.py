"""
Read-only ETL pipeline: Gimje Rice-Field Dataset -> RDF Knowledge Graph (output/data.ttl).

Original files (input_fields_meta.xlsx and ch4/ch4/*.csv) are NEVER modified.
Ontology TBox lives separately in ontology/rice_ch4.ttl.
"""

from __future__ import annotations

import csv
import os
from decimal import Decimal
from pathlib import Path

import openpyxl
import pandas as pd
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, PROV, RDF, RDFS, SKOS, SOSA, XSD

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
OUTPUT_DIR = PROJECT_ROOT / "output"
DATA_TTL_PATH = OUTPUT_DIR / "data.ttl"

RICE = Namespace("http://example.org/gimje-rice-ch4/ontology#")
RES = Namespace("http://example.org/gimje-rice-ch4/resource/")

VARIETY_MAP = {
    "dongjinchal": RICE.Variety_Dongjinchal,
    "chamdongjin": RICE.Variety_Chamdongjin,
    "sindongjin": RICE.Variety_Sindongjin,
}

WATER_MGMT_MAP = {
    "cf": RICE.WM_CF,
    "md_14days": RICE.WM_MD14,
    "md_21days": RICE.WM_MD21,
    "md_28days": RICE.WM_MD28,
    "md_14days+awd": RICE.WM_MD14_AWD,
    "md_21days+awd": RICE.WM_MD21_AWD,
    "md_28days+awd": RICE.WM_MD28_AWD,
}

COURSE_STATE_MAP = {
    "flooding": RICE.CourseState_Flooding,
    "drainage": RICE.CourseState_Drainage,
    "awd": RICE.CourseState_AWD,
}

SOIL_MAP = {
    "silty_clay_loam": RICE.Soil_SiltyClayLoam,
}

STUDY_URI_MAP = {
    "Lee et al., 2024": RES.Study_Lee_2024,
    "Kim et al., 2023": RES.Study_Kim_2023,
    "Kim et al., 2024": RES.Study_Kim_2024,
}


def to_decimal_literal(raw_val: object) -> Literal:
    """Convert a numeric value or string cleanly into an exact xsd:decimal Literal."""
    if isinstance(raw_val, str):
        text = raw_val.strip()
        # Normalize scientific notation if ever present, keeping exact decimal representation
        dec = Decimal(text)
    else:
        dec = Decimal(str(raw_val))
    return Literal(format(dec, "f"), datatype=XSD.decimal)


def load_reference_citations(excel_path: Path) -> dict[str, str]:
    """Read full citations from the headerless 'reference' sheet without modifying the workbook."""
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb["reference"]
    citations_raw = [
        str(row[0]).strip()
        for row in ws.iter_rows(values_only=True)
        if row and row[0] is not None and str(row[0]).strip()
    ]
    wb.close()

    matched: dict[str, str] = {}
    for cit in citations_raw:
        if "Lee SI" in cit and "(2024)" in cit:
            matched["Lee et al., 2024"] = cit
        elif "Kim GW" in cit and "(2023)" in cit:
            matched["Kim et al., 2023"] = cit
        elif "Kim GW" in cit and "(2024)" in cit:
            matched["Kim et al., 2024"] = cit
    return matched


def build_data_graph() -> tuple[Graph, dict[str, int], list[str]]:
    g = Graph()
    g.bind("rice", RICE)
    g.bind("res", RES)
    g.bind("owl", OWL)
    g.bind("rdf", RDF)
    g.bind("rdfs", RDFS)
    g.bind("xsd", XSD)
    g.bind("sosa", SOSA)
    g.bind("prov", PROV)
    g.bind("dcterms", DCTERMS)
    g.bind("skos", SKOS)

    warnings_list: list[str] = []

    # Dataset-level provenance & license entity (kept as prov:Entity so merging with owl:Ontology is HermiT-safe)
    dataset_uri = URIRef("http://example.org/gimje-rice-ch4/dataset")
    g.add((dataset_uri, RDF.type, OWL.NamedIndividual))
    g.add((dataset_uri, RDF.type, PROV.Entity))
    g.add((dataset_uri, DCTERMS.title, Literal("Gimje Rice-Field Methane (CH4) & Water Management RDF Dataset (2022–2024)", lang="en")))
    g.add((dataset_uri, DCTERMS.creator, Literal("Hyoung Seok Lee, Rural Development Administration, Korea", lang="en")))
    g.add((dataset_uri, DCTERMS.identifier, Literal("doi:10.5281/zenodo.17111992")))
    g.add((dataset_uri, DCTERMS.source, URIRef("https://doi.org/10.5281/zenodo.17111992")))
    g.add((dataset_uri, DCTERMS.license, URIRef("https://creativecommons.org/licenses/by/4.0/")))
    g.add((dataset_uri, DCTERMS.issued, Literal("2025-09-13")))
    g.add((dataset_uri, DCTERMS.description, Literal(
        "RDF instance graph generated read-only from input_fields_meta.xlsx and 60 daily CSV files "
        "(static chamber method; Zenodo dataset v1, published 2025-09-13; CC BY 4.0). "
        "Does not assert OWL defined classes (HotDay, HeavyRainDay, NegativeFluxObservation, etc.), "
        "which are inferred by a DL reasoner in Phase 3.",
        lang="en",
    )))

    # Load Excel metadata read-only
    meta_df = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")
    citations = load_reference_citations(EXCEL_PATH)

    # Track created shared entities
    sites_by_coords: dict[tuple[str, str], URIRef] = {}
    seasons_by_year: dict[int, URIRef] = {}
    researchers_by_name: dict[str, URIRef] = {}
    studies_created: set[str] = set()
    experiments_created: set[tuple[int, str]] = set()
    weather_cache: dict[tuple[int, int], tuple[str, str, URIRef]] = {}

    counts = {
        "sites": 0,
        "seasons": 0,
        "experiments": 0,
        "studies": 0,
        "plots": 0,
        "weather_records": 0,
        "field_day_records": 0,
        "methane_observations": 0,
        "blank_flux_days": 0,
        "mismatch_plots": 0,
        "negative_flux": 0,
        "zero_flux": 0,
    }

    for _, row in meta_df.iterrows():
        field_id = str(row["field_id"]).strip()
        year = int(row["year"])
        ref_short = str(row["reference"]).strip()
        director = str(row["director"]).strip()
        lat_str = str(row["LAT"]).strip()
        lon_str = str(row["LON"]).strip()
        variety_key = str(row["rice_variety"]).strip()
        soil_key = str(row["soil_texture"]).strip()
        wm_key = str(row["water_management"]).strip()

        planting_dt = pd.Timestamp(row["planting_date"]).strftime("%Y-%m-%dT00:00:00")
        harvesting_dt = pd.Timestamp(row["harvesting_date"]).strftime("%Y-%m-%dT00:00:00")

        exp_code = field_id[8:10]
        trt_code = int(field_id[10:11])
        rep_num = int(field_id[11:12])

        # 1. ExperimentSite (deduplicated by LAT/LON)
        coord_key = (lat_str, lon_str)
        if coord_key not in sites_by_coords:
            site_idx = len(sites_by_coords) + 1
            site_uri = RES[f"Site_Gimje_{site_idx}"]
            sites_by_coords[coord_key] = site_uri
            g.add((site_uri, RDF.type, OWL.NamedIndividual))
            g.add((site_uri, RDF.type, RICE.ExperimentSite))
            g.add((site_uri, RDFS.label, Literal(f"Gimje Experiment Site {site_idx} ({lat_str}, {lon_str})", lang="en")))
            g.add((site_uri, RICE.hasLatitude, to_decimal_literal(lat_str)))
            g.add((site_uri, RICE.hasLongitude, to_decimal_literal(lon_str)))
            counts["sites"] += 1
        site_uri = sites_by_coords[coord_key]

        # 2. GrowingSeason (deduplicated by year — 2022/2023 on Site 1, 2024 on Site 2)
        if year not in seasons_by_year:
            season_uri = RES[f"Season_{year}"]
            seasons_by_year[year] = season_uri
            g.add((season_uri, RDF.type, OWL.NamedIndividual))
            g.add((season_uri, RDF.type, RICE.GrowingSeason))
            g.add((season_uri, RDFS.label, Literal(f"Gimje Growing Season {year}", lang="en")))
            g.add((season_uri, RICE.hasYear, Literal(year, datatype=XSD.integer)))
            g.add((season_uri, RICE.atSite, site_uri))
            counts["seasons"] += 1
        season_uri = seasons_by_year[year]

        # 3. Researcher
        if director not in researchers_by_name:
            res_uri = RES[f"Researcher_{director}"]
            researchers_by_name[director] = res_uri
            g.add((res_uri, RDF.type, OWL.NamedIndividual))
            g.add((res_uri, RDF.type, RICE.Researcher))
            g.add((res_uri, RDFS.label, Literal(director, lang="en")))
        researcher_uri = researchers_by_name[director]

        # 4. ResearchStudy
        study_uri = STUDY_URI_MAP[ref_short]
        if ref_short not in studies_created:
            studies_created.add(ref_short)
            g.add((study_uri, RDF.type, OWL.NamedIndividual))
            g.add((study_uri, RDF.type, RICE.ResearchStudy))
            g.add((study_uri, RDFS.label, Literal(ref_short, lang="en")))
            g.add((study_uri, PROV.wasAttributedTo, researcher_uri))
            if ref_short in citations:
                g.add((study_uri, DCTERMS.bibliographicCitation, Literal(citations[ref_short], lang="en")))
            counts["studies"] += 1

        # 5. FieldExperiment
        exp_key = (year, exp_code)
        exp_uri = RES[f"Exp_{year}_{exp_code}"]
        if exp_key not in experiments_created:
            experiments_created.add(exp_key)
            g.add((exp_uri, RDF.type, OWL.NamedIndividual))
            g.add((exp_uri, RDF.type, RICE.FieldExperiment))
            g.add((exp_uri, RDFS.label, Literal(f"Gimje Field Experiment {year}-{exp_code}", lang="en")))
            g.add((exp_uri, RICE.inGrowingSeason, season_uri))
            g.add((exp_uri, RICE.directedBy, researcher_uri))
            g.add((exp_uri, RICE.hasExperimentCode, Literal(exp_code, datatype=XSD.string)))
            counts["experiments"] += 1

        # 6. FieldPlot
        plot_uri = RES[f"Plot_{field_id}"]
        g.add((plot_uri, RDF.type, OWL.NamedIndividual))
        g.add((plot_uri, RDF.type, RICE.FieldPlot))
        g.add((plot_uri, RDFS.label, Literal(f"Field Plot {field_id}", lang="en")))
        g.add((plot_uri, RICE.hasFieldId, Literal(field_id, datatype=XSD.string)))
        g.add((plot_uri, RICE.hasRiceVariety, VARIETY_MAP[variety_key]))
        g.add((plot_uri, RICE.hasWaterManagement, WATER_MGMT_MAP[wm_key]))
        g.add((plot_uri, RICE.hasSoilTexture, SOIL_MAP[soil_key]))
        g.add((plot_uri, RICE.locatedAtSite, site_uri))
        g.add((plot_uri, RICE.belongsToExperiment, exp_uri))
        g.add((plot_uri, RICE.inGrowingSeason, season_uri))
        g.add((plot_uri, RICE.reportedInStudy, study_uri))
        g.add((plot_uri, RICE.hasTreatmentCode, Literal(trt_code, datatype=XSD.integer)))
        g.add((plot_uri, RICE.hasReplicateNumber, Literal(rep_num, datatype=XSD.integer)))
        g.add((plot_uri, RICE.hasPlantingDate, Literal(planting_dt, datatype=XSD.dateTime)))
        g.add((plot_uri, RICE.hasHarvestingDate, Literal(harvesting_dt, datatype=XSD.dateTime)))
        g.add((plot_uri, RICE.hasGrainYield, to_decimal_literal(row["grain_yield"])))
        g.add((plot_uri, RICE.hasSeasonalCH4, to_decimal_literal(row["seasonal_ch4"])))
        counts["plots"] += 1

        # 7. Read corresponding daily CSV file (read-only)
        csv_path = CSV_DIR / f"{field_id}.csv"
        if not csv_path.exists():
            raise FileNotFoundError(f"Expected CSV file not found: {csv_path}")

        course_counts = {"flooding": 0, "drainage": 0, "awd": 0}

        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            for csv_row in reader:
                dat = int(csv_row["DAT"].strip())
                tavg_raw = csv_row["tavg"].strip()
                rain_raw = csv_row["rain_mm"].strip()
                course_raw = csv_row["course_type"].strip()
                flux_raw = csv_row["ch4_flux"].strip()

                course_counts[course_raw] = course_counts.get(course_raw, 0) + 1

                # 7a. DailyWeatherRecord — created ONCE per site/year/day
                w_key = (year, dat)
                if w_key not in weather_cache:
                    w_uri = RES[f"Weather_{year}_DAT{dat:03d}"]
                    weather_cache[w_key] = (tavg_raw, rain_raw, w_uri)
                    g.add((w_uri, RDF.type, OWL.NamedIndividual))
                    g.add((w_uri, RDF.type, RICE.DailyWeatherRecord))
                    g.add((w_uri, RDFS.label, Literal(f"Daily Weather {year} DAT {dat}", lang="en")))
                    g.add((w_uri, RICE.inGrowingSeason, season_uri))
                    g.add((w_uri, RICE.observedAtSite, site_uri))
                    g.add((w_uri, RICE.hasDAT, Literal(dat, datatype=XSD.integer)))
                    g.add((w_uri, RICE.hasAverageTemperature, to_decimal_literal(tavg_raw)))
                    g.add((w_uri, RICE.hasRainfall, to_decimal_literal(rain_raw)))
                    g.add((w_uri, SOSA.observedProperty, RICE.Prop_AverageTemperature))
                    g.add((w_uri, SOSA.observedProperty, RICE.Prop_DailyRainfall))
                    counts["weather_records"] += 1
                else:
                    cached_tavg, cached_rain, w_uri = weather_cache[w_key]
                    if Decimal(cached_tavg) != Decimal(tavg_raw) or Decimal(cached_rain) != Decimal(rain_raw):
                        warnings_list.append(
                            f"Weather mismatch on {field_id} DAT {dat}: "
                            f"({tavg_raw}, {rain_raw}) vs ({cached_tavg}, {cached_rain})"
                        )

                # 7b. FieldDayRecord
                fd_uri = RES[f"FieldDay_{field_id}_DAT{dat:03d}"]
                g.add((fd_uri, RDF.type, OWL.NamedIndividual))
                g.add((fd_uri, RDF.type, RICE.FieldDayRecord))
                g.add((fd_uri, RICE.forPlot, plot_uri))
                g.add((fd_uri, RICE.hasDAT, Literal(dat, datatype=XSD.integer)))
                g.add((fd_uri, RICE.hasDailyWeather, w_uri))
                g.add((fd_uri, RICE.hasWaterCourseState, COURSE_STATE_MAP[course_raw]))
                counts["field_day_records"] += 1

                # 7c. MethaneFluxObservation — ONLY when ch4_flux is non-blank
                if flux_raw == "":
                    counts["blank_flux_days"] += 1
                else:
                    flux_dec = Decimal(flux_raw)
                    obs_uri = RES[f"FluxObs_{field_id}_DAT{dat:03d}"]
                    g.add((obs_uri, RDF.type, OWL.NamedIndividual))
                    g.add((obs_uri, RDF.type, RICE.MethaneFluxObservation))
                    g.add((obs_uri, RICE.observedPlot, plot_uri))
                    g.add((obs_uri, RICE.recordedOnFieldDay, fd_uri))
                    g.add((obs_uri, RICE.hasDAT, Literal(dat, datatype=XSD.integer)))
                    g.add((obs_uri, RICE.hasMethaneFlux, to_decimal_literal(flux_raw)))
                    g.add((obs_uri, SOSA.observedProperty, RICE.Prop_MethaneFlux))
                    g.add((fd_uri, RICE.hasFieldDayFluxObservation, obs_uri))
                    counts["methane_observations"] += 1

                    if flux_dec == 0:
                        counts["zero_flux"] += 1
                    elif flux_dec < 0:
                        flag_uri = RES[f"Flag_NegFlux_{field_id}_DAT{dat:03d}"]
                        g.add((flag_uri, RDF.type, OWL.NamedIndividual))
                        g.add((flag_uri, RDF.type, RICE.NegativeFluxFlag))
                        g.add((flag_uri, RICE.hasFlagNote, Literal(
                            f"Measured ch4_flux on {field_id} DAT {dat} is negative ({flux_raw} g CH4 m^-2 day^-1); preserved unchanged.",
                            datatype=XSD.string,
                        )))
                        g.add((obs_uri, RICE.hasDataQualityFlag, flag_uri))
                        counts["negative_flux"] += 1

        # 8. Check Excel water_management label vs CSV daily course_type schedule
        expects_awd = "+awd" in wm_key
        has_awd = course_counts.get("awd", 0) > 0
        if expects_awd != has_awd:
            flag_uri = RES[f"Flag_Mismatch_{field_id}"]
            g.add((flag_uri, RDF.type, OWL.NamedIndividual))
            g.add((flag_uri, RDF.type, RICE.WaterLabelMismatchFlag))
            note = (
                f"Excel water_management='{wm_key}' disagrees with CSV course_type counts "
                f"(flooding={course_counts['flooding']}, drainage={course_counts['drainage']}, awd={course_counts['awd']}). "
                f"Both original label and daily course_type are preserved unchanged."
            )
            g.add((flag_uri, RICE.hasFlagNote, Literal(note, datatype=XSD.string)))
            g.add((plot_uri, RICE.hasDataQualityFlag, flag_uri))
            counts["mismatch_plots"] += 1

    counts["total_triples"] = len(g)
    return g, counts, warnings_list


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    g, counts, warnings_list = build_data_graph()
    g.serialize(destination=str(DATA_TTL_PATH), format="turtle")

    print("=== Phase 2 ETL Count Summary ===")
    print(f"  Sites:                {counts['sites']}")
    print(f"  Growing Seasons:      {counts['seasons']}")
    print(f"  Field Experiments:    {counts['experiments']}")
    print(f"  Research Studies:     {counts['studies']}")
    print(f"  Field Plots:          {counts['plots']} (expected 60)")
    print(f"  Weather Records:      {counts['weather_records']} (expected 418)")
    print(f"  Field-Day Records:    {counts['field_day_records']} (expected 8,391)")
    print(f"  Methane Observations: {counts['methane_observations']} (expected 1,422)")
    print(f"  Blank Flux Days:      {counts['blank_flux_days']} (expected 6,969 — omitted, not zeroed)")
    print(f"  Mismatch Plots:       {counts['mismatch_plots']} (expected 6)")
    print(f"  Negative Flux Obs:    {counts['negative_flux']} (expected 31)")
    print(f"  Zero Flux Obs:        {counts['zero_flux']} (preserved unchanged)")
    print(f"  Total Triples (data): {counts['total_triples']:,}")
    print(f"  Output written to:    {DATA_TTL_PATH}")

    if warnings_list:
        print("\nWarnings:")
        for w in warnings_list:
            print("  [WARN]", w)
    else:
        print("\nETL Warnings: 0")

    # Verification: re-parse data.ttl AND load ontology + data together in rdflib
    g_reload = Graph()
    g_reload.parse(str(DATA_TTL_PATH), format="turtle")
    assert len(g_reload) == counts["total_triples"], "Triple count mismatch on data.ttl re-parse!"

    g_combined = Graph()
    g_combined.parse(str(ONTOLOGY_PATH), format="turtle")
    g_combined.parse(str(DATA_TTL_PATH), format="turtle")
    print(f"\nReload check OK: data.ttl = {len(g_reload):,} triples; ontology + data.ttl = {len(g_combined):,} triples.")


if __name__ == "__main__":
    main()
