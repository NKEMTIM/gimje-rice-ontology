"""
Phase 4: FastAPI + rdflib Semantic Web Service for the Gimje Rice-Field Dataset.

Loads ontology/rice_ch4.ttl, output/data.ttl, and output/inferred.ttl ONCE at startup
into memory. Does NOT run a live DL reasoner at runtime; serves pre-materialized
inferred triples (owlrl + HermiT-verified datatype-facet materialization).

Run locally:
    uvicorn app:app --host 0.0.0.0 --port 8000
Or with PORT env var (e.g. Render):
    uvicorn app:app --host 0.0.0.0 --port $PORT
"""

from __future__ import annotations

import asyncio
import csv
import gc
import io
import json
import os
import re
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from urllib.parse import parse_qs

import rdflib
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from rdflib.namespace import DCTERMS, RDF, RDFS, SKOS

PROJECT_ROOT = Path(__file__).resolve().parent
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
INFERRED_PATH = PROJECT_ROOT / "output" / "inferred.ttl"
INFERENCE_SUMMARY_PATH = PROJECT_ROOT / "output" / "inference_summary.json"
QUERIES_DIR = PROJECT_ROOT / "queries"
TEMPLATES_DIR = PROJECT_ROOT / "templates"
STATIC_DIR = PROJECT_ROOT / "static"

RICE = rdflib.Namespace("http://example.org/gimje-rice-ch4/ontology#")

PROVENANCE = {
    "creator": "Hyoung Seok Lee, Rural Development Administration, Korea",
    "doi": "10.5281/zenodo.17111992",
    "doi_url": "https://doi.org/10.5281/zenodo.17111992",
    "license": "CC BY 4.0",
    "license_url": "https://creativecommons.org/licenses/by/4.0/",
    "method": "Static chambers",
    "version": "v1 (published 2025-09-13)",
}

PRESET_QUERIES = [
    {
        "id": "cq1",
        "short_label": "CQ1",
        "file": "cq1_water_management_summary.rq",
        "title": "CQ1 — Seasonal CH4 & Grain Yield (AVG, MIN, MAX) by Year and Water Treatment",
        "badge": "Asserted Data",
        "units_note": "seasonal_ch4: kg CH4 ha^-1 season^-1 (see unit caveat); grain_yield: g m^-2",
    },
    {
        "id": "cq2",
        "short_label": "CQ2",
        "file": "cq2_year_variety_comparison.rq",
        "title": "CQ2 — Year & Rice Variety Comparison",
        "badge": "Asserted Data",
        "units_note": "seasonal_ch4: kg CH4 ha^-1 season^-1; grain_yield: g m^-2",
    },
    {
        "id": "cq3",
        "short_label": "CQ3",
        "file": "cq3_daily_flux_by_water_state.rq",
        "title": "CQ3 — Measured Daily CH4 Flux, Distinct Calendar Days & Peak DAT(s) by Water State",
        "badge": "Asserted Data",
        "units_note": "ch4_flux: g CH4 m^-2 day^-1 (measured sampling days only); distinct_calendar_days = distinct site-year-DAT",
    },
    {
        "id": "cq4",
        "short_label": "CQ4",
        "file": "cq4_inferred_hot_and_heavy_rain_days.rq",
        "title": "CQ4 — Annual Summary of Inferred HotDay (>= 28 °C) & HeavyRainDay (>= 50 mm/day)",
        "badge": "inferred (HermiT-verified)",
        "units_note": "tavg: °C; rain_mm: mm per day; avg_ch4_flux: g CH4 m^-2 day^-1",
    },
    {
        "id": "cq4_detail",
        "short_label": "CQ4 detailed",
        "file": "cq4_detailed_weather_flux.rq",
        "title": "CQ4 detailed — Individual HotDay & HeavyRainDay Weather Days with Measured CH4 Flux",
        "badge": "inferred (HermiT-verified)",
        "units_note": "tavg: °C; rain_mm: mm per day; ch4_flux: g CH4 m^-2 day^-1 (unsampled weather days shown as 'Not sampled')",
    },
    {
        "id": "cq5",
        "short_label": "CQ5",
        "file": "cq5_inferred_negative_flux.rq",
        "title": "CQ5 — Inferred NegativeFluxObservation (ch4_flux < 0)",
        "badge": "inferred (HermiT-verified)",
        "units_note": "ch4_flux: g CH4 m^-2 day^-1",
    },
    {
        "id": "cq6",
        "short_label": "CQ6",
        "file": "cq6_inferred_water_label_mismatch.rq",
        "title": "CQ6 — Inferred WaterLabelMismatchPlot Audit (6 Plots in 2024)",
        "badge": "inferred (owlrl + HermiT)",
        "units_note": "Daily course_type counts in days per season",
    },
    {
        "id": "cq7",
        "short_label": "CQ7",
        "file": "cq7_provenance_and_sites.rq",
        "title": "CQ7 — Study Provenance, Director & Sites Grouped by Experiment (Inferred PROV-O)",
        "badge": "inferred (owlrl + HermiT)",
        "units_note": "LAT/LON: assumed WGS84 decimal degrees (not stated in source)",
    },
    {
        "id": "cq7_plot",
        "short_label": "CQ7 per plot",
        "file": "cq7_per_plot_provenance.rq",
        "title": "CQ7 per plot — Plot-Level Provenance, Director & Site Coordinates (All 60 Plots)",
        "badge": "inferred (owlrl + HermiT)",
        "units_note": "LAT/LON: assumed WGS84 decimal degrees (not stated in source); 1 row per plot",
    },
    {
        "id": "cq8",
        "short_label": "CQ8",
        "file": "cq8_inferred_sampling_coverage.rq",
        "title": "CQ8 — Experiment-Level Inferred MeasuredFieldDay, AWDFieldDay & AWDManagedPlot Coverage",
        "badge": "inferred (owlrl + HermiT)",
        "units_note": "Counts of plots and field-day records per experiment",
    },
    {
        "id": "cq8_plot",
        "short_label": "CQ8 per plot",
        "file": "cq8_per_plot_sampling_coverage.rq",
        "title": "CQ8 per plot — Per-Plot Measured vs. Unmeasured Field-Days (All 60 Plots)",
        "badge": "inferred (owlrl + HermiT)",
        "units_note": "Field-day counts per plot and year (measured + unmeasured = total)",
    },
]

SPARQL_DISPLAY_LIMIT = 50

FORBIDDEN_SPARQL_RE = re.compile(
    r"\b(INSERT|DELETE|LOAD|CLEAR|DROP|CREATE|COPY|MOVE|ADD)\b", re.IGNORECASE
)


class KnowledgeGraphStore:
    """In-memory RDF store loaded once at startup into a single merged Graph (low-RAM for Render 512 MB)."""

    DEFINED_CLASS_NAMES = (
        "HotDay",
        "HeavyRainDay",
        "NegativeFluxObservation",
        "MeasuredFieldDay",
        "AWDFieldDay",
        "AWDManagedPlot",
        "WaterLabelMismatchPlot",
    )

    def __init__(self) -> None:
        t0 = time.time()

        # Single merged graph in RAM — parse sequentially to avoid holding duplicate copies
        self.g_full = rdflib.Graph()

        # 1. Load ontology (TBox)
        self.g_full.parse(str(ONTOLOGY_PATH), format="turtle")
        ontology_triples = len(self.g_full)
        self._unit_caveat_note = str(self.g_full.value(RICE.hasSeasonalCH4, SKOS.editorialNote) or "")
        self._lat_note = str(self.g_full.value(RICE.hasLatitude, SKOS.definition) or "")
        time.sleep(0.01)

        # 2. Load asserted data (ABox)
        self.g_full.parse(str(DATA_PATH), format="turtle")
        data_triples = len(self.g_full) - ontology_triples
        self._asserted_defined_counts = {
            name: len(list(self.g_full.subjects(RDF.type, RICE[name])))
            for name in self.DEFINED_CLASS_NAMES
        }
        plots_cnt = len(list(self.g_full.subjects(RDF.type, RICE.FieldPlot)))
        weather_cnt = len(list(self.g_full.subjects(RDF.type, RICE.DailyWeatherRecord)))
        field_days_cnt = len(list(self.g_full.subjects(RDF.type, RICE.FieldDayRecord)))
        flux_obs_cnt = len(list(self.g_full.subjects(RDF.type, RICE.MethaneFluxObservation)))
        sites_cnt = len(list(self.g_full.subjects(RDF.type, RICE.ExperimentSite)))
        seasons_cnt = len(list(self.g_full.subjects(RDF.type, RICE.GrowingSeason)))
        time.sleep(0.01)

        # 3. Load pre-materialized inferred triples
        self.g_full.parse(str(INFERRED_PATH), format="turtle")
        total_triples = len(self.g_full)
        inferred_triples = total_triples - ontology_triples - data_triples
        self._inferred_defined_counts = {
            name: len(list(self.g_full.subjects(RDF.type, RICE[name]))) - self._asserted_defined_counts[name]
            for name in self.DEFINED_CLASS_NAMES
        }
        dq_flags_cnt = len(list(self.g_full.subjects(RDF.type, RICE.DataQualityFlag)))

        gc.collect()
        time.sleep(0.01)
        self.load_seconds = round(time.time() - t0, 2)

        # Load preset SPARQL texts from queries/*.rq
        self.presets: dict[str, dict[str, str]] = {}
        for item in PRESET_QUERIES:
            qpath = QUERIES_DIR / item["file"]
            entry = dict(item)
            entry["query"] = qpath.read_text(encoding="utf-8").strip()
            self.presets[item["id"]] = entry

        blank_days = field_days_cnt - flux_obs_cnt
        blank_pct = round((blank_days / field_days_cnt) * 100, 2) if field_days_cnt else 0.0
        self.stats: dict[str, Any] = {
            "ontology_triples": ontology_triples,
            "data_triples": data_triples,
            "inferred_triples": inferred_triples,
            "total_triples": total_triples,
            "plots": plots_cnt,
            "weather_records": weather_cnt,
            "field_days": field_days_cnt,
            "flux_observations": flux_obs_cnt,
            "blank_flux_days": blank_days,
            "blank_flux_pct": blank_pct,
            "data_quality_flags": dq_flags_cnt,
            "inferred_counts": dict(self._inferred_defined_counts),
            "sites": sites_cnt,
            "seasons": seasons_cnt,
            "load_seconds": self.load_seconds,
        }

        # Precompute structured summaries strictly from the single RDF graph
        self.year_summary = self._query_year_summary()
        self.plots = self._query_all_plots()
        self.plots_by_id = {p["field_id"]: p for p in self.plots}
        self.years = sorted({p["year"] for p in self.plots})
        self.water_treatments = sorted({p["water_management"] for p in self.plots})
        self.inferred_data = self._compute_inferred_views()
        self.quality_data = self._compute_quality_views()
        gc.collect()

    def _query_year_summary(self) -> list[dict[str, Any]]:
        q = """
        PREFIX rice: <http://example.org/gimje-rice-ch4/ontology#>
        PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        SELECT ?year ?variety ?lat ?lon
               (COUNT(?plot) AS ?plot_count)
               (AVG(?ch4) AS ?avg_ch4)
               (MIN(?ch4) AS ?min_ch4)
               (MAX(?ch4) AS ?max_ch4)
               (AVG(?yld) AS ?avg_yield)
        WHERE {
            ?plot a rice:FieldPlot ;
                  rice:inGrowingSeason/rice:hasYear ?year ;
                  rice:hasRiceVariety/skos:notation ?variety ;
                  rice:locatedAtSite ?site ;
                  rice:hasSeasonalCH4 ?ch4 ;
                  rice:hasGrainYield ?yld .
            ?site rice:hasLatitude ?lat ;
                  rice:hasLongitude ?lon .
        }
        GROUP BY ?year ?variety ?lat ?lon
        ORDER BY ?year
        """
        rows = []
        for r in self.g_full.query(q):
            rows.append({
                "year": int(r.year),
                "variety": str(r.variety),
                "lat": float(r.lat),
                "lon": float(r.lon),
                "plot_count": int(r.plot_count),
                "avg_ch4": round(float(r.avg_ch4), 2),
                "min_ch4": round(float(r.min_ch4), 2),
                "max_ch4": round(float(r.max_ch4), 2),
                "avg_yield": round(float(r.avg_yield), 1),
            })
        return rows

    def _query_all_plots(self) -> list[dict[str, Any]]:
        plots = []
        for plot_uri in sorted(self.g_full.subjects(RDF.type, RICE.FieldPlot), key=str):
            field_id = str(self.g_full.value(plot_uri, RICE.hasFieldId))
            season = self.g_full.value(plot_uri, RICE.inGrowingSeason)
            exp = self.g_full.value(plot_uri, RICE.belongsToExperiment)
            variety = self.g_full.value(plot_uri, RICE.hasRiceVariety)
            wm_uri = self.g_full.value(plot_uri, RICE.hasWaterManagement)
            site = self.g_full.value(plot_uri, RICE.locatedAtSite)
            study = self.g_full.value(plot_uri, RICE.reportedInStudy)

            # Use inferred inverse link rice:hasFieldDayRecord + inferred class rice:MeasuredFieldDay
            fds = list(self.g_full.objects(plot_uri, RICE.hasFieldDayRecord))
            measured_days = sum(1 for fd in fds if (fd, RDF.type, RICE.MeasuredFieldDay) in self.g_full)

            plots.append({
                "field_id": field_id,
                "plot_uri": str(plot_uri),
                "year": int(self.g_full.value(season, RICE.hasYear)),
                "exp_code": str(self.g_full.value(exp, RICE.hasExperimentCode)),
                "variety": str(self.g_full.value(variety, SKOS.notation)),
                "water_management": str(self.g_full.value(wm_uri, SKOS.notation)),
                "water_management_label": str(self.g_full.value(wm_uri, SKOS.prefLabel)),
                "seasonal_ch4": round(float(self.g_full.value(plot_uri, RICE.hasSeasonalCH4)), 4),
                "grain_yield": round(float(self.g_full.value(plot_uri, RICE.hasGrainYield)), 2),
                "planting_date": str(self.g_full.value(plot_uri, RICE.hasPlantingDate))[:10],
                "harvesting_date": str(self.g_full.value(plot_uri, RICE.hasHarvestingDate))[:10],
                "study": str(self.g_full.value(study, RDFS.label)),
                "lat": float(self.g_full.value(site, RICE.hasLatitude)),
                "lon": float(self.g_full.value(site, RICE.hasLongitude)),
                "total_days": len(fds),
                "measured_days": measured_days,
                "is_mismatch": (plot_uri, RDF.type, RICE.WaterLabelMismatchPlot) in self.g_full,
                "is_awd_plot": (plot_uri, RDF.type, RICE.AWDManagedPlot) in self.g_full,
            })
        plots.sort(key=lambda p: p["field_id"])
        return plots

    def get_plot_daily_series(self, field_id: str) -> dict[str, Any]:
        if field_id not in self.plots_by_id:
            raise KeyError(field_id)
        plot_meta = self.plots_by_id[field_id]
        plot_uri = rdflib.URIRef(plot_meta["plot_uri"])

        days = []
        for fd in self.g_full.objects(plot_uri, RICE.hasFieldDayRecord):
            dat = int(self.g_full.value(fd, RICE.hasDAT))
            weather = self.g_full.value(fd, RICE.hasDailyWeather)
            course_uri = self.g_full.value(fd, RICE.hasWaterCourseState)
            obs = self.g_full.value(fd, RICE.hasFieldDayFluxObservation)

            flux_val = None
            is_neg = False
            if obs is not None:
                flux_lit = self.g_full.value(obs, RICE.hasMethaneFlux)
                if flux_lit is not None:
                    flux_val = float(flux_lit)
                is_neg = (obs, RDF.type, RICE.NegativeFluxObservation) in self.g_full

            days.append({
                "dat": dat,
                "tavg": float(self.g_full.value(weather, RICE.hasAverageTemperature)),
                "rain_mm": float(self.g_full.value(weather, RICE.hasRainfall)),
                "course_type": str(self.g_full.value(course_uri, SKOS.notation)),
                "ch4_flux": flux_val,
                "is_hot_day": (weather, RDF.type, RICE.HotDay) in self.g_full,
                "is_heavy_rain_day": (weather, RDF.type, RICE.HeavyRainDay) in self.g_full,
                "is_negative_flux": is_neg,
            })

        days.sort(key=lambda d: d["dat"])
        return {
            "plot": plot_meta,
            "units": {
                "tavg": "°C (mean air temperature)",
                "rain_mm": "mm day^-1",
                "ch4_flux": "g CH4 m^-2 day^-1",
                "seasonal_ch4": "kg CH4 ha^-1 season^-1",
                "grain_yield": "g m^-2",
            },
            "days": days,
        }

    def _compute_inferred_views(self) -> dict[str, Any]:
        class_specs = [
            {
                "name": "HotDay",
                "uri": "rice:HotDay",
                "badge": "inferred (HermiT-verified)",
                "method": "Materialized offline from owl:withRestrictions in rice_ch4.ttl; verified by HermiT",
                "definition": "DailyWeatherRecord with hasAverageTemperature >= 28.0 °C",
                "unit": "°C",
            },
            {
                "name": "HeavyRainDay",
                "uri": "rice:HeavyRainDay",
                "badge": "inferred (HermiT-verified)",
                "method": "Materialized offline from owl:withRestrictions in rice_ch4.ttl; verified by HermiT",
                "definition": "DailyWeatherRecord with hasRainfall >= 50.0 mm day^-1",
                "unit": "mm day^-1",
            },
            {
                "name": "NegativeFluxObservation",
                "uri": "rice:NegativeFluxObservation",
                "badge": "inferred (HermiT-verified)",
                "method": "Materialized offline from owl:withRestrictions in rice_ch4.ttl; verified by HermiT",
                "definition": "MethaneFluxObservation with hasMethaneFlux < 0.0 g CH4 m^-2 day^-1",
                "unit": "g CH4 m^-2 day^-1",
            },
            {
                "name": "MeasuredFieldDay",
                "uri": "rice:MeasuredFieldDay",
                "badge": "inferred (owlrl + HermiT)",
                "method": "Inferred by owlrl (OWL 2 RL) and verified by HermiT",
                "definition": "FieldDayRecord linked to an actual MethaneFluxObservation (non-blank ch4_flux)",
                "unit": "days",
            },
            {
                "name": "AWDFieldDay",
                "uri": "rice:AWDFieldDay",
                "badge": "inferred (owlrl + HermiT)",
                "method": "Inferred by owlrl (OWL 2 RL) and verified by HermiT",
                "definition": "FieldDayRecord with hasWaterCourseState = rice:CourseState_AWD",
                "unit": "days",
            },
            {
                "name": "AWDManagedPlot",
                "uri": "rice:AWDManagedPlot",
                "badge": "inferred (owlrl + HermiT)",
                "method": "Inferred by owlrl (OWL 2 RL) and verified by HermiT",
                "definition": "FieldPlot assigned a MidSeasonDrainageWithAWDRegime (+awd)",
                "unit": "plots",
            },
            {
                "name": "WaterLabelMismatchPlot",
                "uri": "rice:WaterLabelMismatchPlot",
                "badge": "inferred (owlrl + HermiT)",
                "method": "Inferred by owlrl (OWL 2 RL) and verified by HermiT",
                "definition": "FieldPlot carrying a WaterLabelMismatchFlag (Excel label vs CSV course_type)",
                "unit": "plots",
            },
        ]

        summary_cards = []
        for spec in class_specs:
            card = dict(spec)
            card["asserted_count"] = self._asserted_defined_counts[spec["name"]]
            card["inferred_count"] = self._inferred_defined_counts[spec["name"]]
            summary_cards.append(card)

        # HotDays list (61)
        q_hot = """
        PREFIX rice: <http://example.org/gimje-rice-ch4/ontology#>
        SELECT ?year ?dat ?tavg ?rain
        WHERE {
            ?w a rice:HotDay ;
               rice:inGrowingSeason/rice:hasYear ?year ;
               rice:hasDAT ?dat ;
               rice:hasAverageTemperature ?tavg ;
               rice:hasRainfall ?rain .
        }
        ORDER BY ?year ?dat
        """
        hot_days = [
            {"year": int(r.year), "dat": int(r.dat), "tavg": float(r.tavg), "rain_mm": float(r.rain)}
            for r in self.g_full.query(q_hot)
        ]

        # HeavyRainDays list (15)
        q_rain = """
        PREFIX rice: <http://example.org/gimje-rice-ch4/ontology#>
        SELECT ?year ?dat ?rain ?tavg
        WHERE {
            ?w a rice:HeavyRainDay ;
               rice:inGrowingSeason/rice:hasYear ?year ;
               rice:hasDAT ?dat ;
               rice:hasRainfall ?rain ;
               rice:hasAverageTemperature ?tavg .
        }
        ORDER BY DESC(?rain) ?year ?dat
        """
        heavy_rain_days = [
            {"year": int(r.year), "dat": int(r.dat), "rain_mm": float(r.rain), "tavg": float(r.tavg)}
            for r in self.g_full.query(q_rain)
        ]

        # NegativeFluxObservations list (31)
        q_neg = """
        PREFIX rice: <http://example.org/gimje-rice-ch4/ontology#>
        PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
        SELECT ?field_id ?year ?dat ?flux ?course ?wm
        WHERE {
            ?obs a rice:NegativeFluxObservation ;
                 rice:hasMethaneFlux ?flux ;
                 rice:hasDAT ?dat ;
                 rice:observedPlot ?plot ;
                 rice:recordedOnFieldDay/rice:hasWaterCourseState/skos:notation ?course .
            ?plot rice:hasFieldId ?field_id ;
                  rice:inGrowingSeason/rice:hasYear ?year ;
                  rice:hasWaterManagement/skos:notation ?wm .
        }
        ORDER BY ?flux ?year ?field_id ?dat
        """
        negative_flux = [
            {
                "field_id": str(r.field_id),
                "year": int(r.year),
                "dat": int(r.dat),
                "ch4_flux": float(r.flux),
                "course_type": str(r.course),
                "water_management": str(r.wm),
            }
            for r in self.g_full.query(q_neg)
        ]

        # AWDManagedPlots (18)
        awd_plots = [p for p in self.plots if p["is_awd_plot"]]

        # Experiment coverage summary for MeasuredFieldDay & AWDFieldDay
        q_cov = self.presets["cq8"]["query"]
        coverage_rows = [
            {
                "year": int(r.year),
                "exp_code": str(r.exp_code),
                "total_plots": int(r.total_plots),
                "awd_managed_plots": int(r.inferred_awd_managed_plots),
                "total_field_days": int(r.total_field_days),
                "measured_days": int(r.inferred_measured_days),
                "awd_days": int(r.inferred_awd_days),
            }
            for r in self.g_full.query(q_cov)
        ]

        return {
            "summary_cards": summary_cards,
            "hot_days": hot_days,
            "heavy_rain_days": heavy_rain_days,
            "negative_flux": negative_flux,
            "awd_plots": awd_plots,
            "coverage_rows": coverage_rows,
        }

    def _compute_quality_views(self) -> dict[str, Any]:
        # Mismatch plots (6)
        q_mis = self.presets["cq6"]["query"]
        mismatch_plots = [
            {
                "field_id": str(r.field_id),
                "year": int(r.year),
                "excel_water_management": str(r.excel_water_management),
                "csv_flooding_days": int(r.csv_flooding_days),
                "csv_drainage_days": int(r.csv_drainage_days),
                "csv_awd_days": int(r.csv_awd_days),
                "flag_note": str(r.flag_note),
            }
            for r in self.g_full.query(q_mis)
        ]

        return {
            "mismatch_plots": mismatch_plots,
            "negative_flux": self.inferred_data["negative_flux"],
            "unit_caveat_note": self._unit_caveat_note,
            "lat_note": self._lat_note,
        }

    def run_sparql_select(self, query_text: str) -> dict[str, Any]:
        if FORBIDDEN_SPARQL_RE.search(query_text):
            raise ValueError("Only read-only SPARQL SELECT/ASK queries are allowed.")
        t0 = time.time()
        res = self.g_full.query(query_text)
        elapsed_ms = round((time.time() - t0) * 1000, 1)
        if res.type == "ASK":
            return {
                "columns": ["result"],
                "rows": [[str(bool(res.askAnswer))]],
                "row_count": 1,
                "elapsed_ms": elapsed_ms,
            }
        cols = [str(v) for v in res.vars]
        rows = []
        for row in res:
            formatted = []
            for i in range(len(cols)):
                val = row[i]
                if val is None:
                    formatted.append("")
                else:
                    s = str(val)
                    try:
                        if "." in s and not s.startswith("http") and not s.startswith("["):
                            formatted.append(f"{float(s):.4f}")
                        else:
                            formatted.append(s)
                    except ValueError:
                        formatted.append(s)
            rows.append(formatted)
        return {
            "columns": cols,
            "rows": rows,
            "row_count": len(rows),
            "elapsed_ms": elapsed_ms,
        }

    def get_serialized_rdf(self, graph_key: str, fmt: str) -> tuple[bytes, str, str]:
        """Serialize ontology, data, inferred, or full graph to Turtle or RDF/XML without keeping large copies in RAM."""
        if fmt == "turtle":
            media_type = "text/turtle; charset=utf-8"
            ext = "ttl"
        elif fmt == "xml":
            media_type = "application/rdf+xml; charset=utf-8"
            ext = "rdf"
        else:
            raise ValueError(f"Unsupported format: {fmt}")

        file_map: dict[str, tuple[str, Path | None]] = {
            "ontology": ("rice_ch4", ONTOLOGY_PATH),
            "data": ("data", DATA_PATH),
            "inferred": ("inferred", INFERRED_PATH),
            "full": ("gimje_rice_ch4_full", None),
        }
        if graph_key not in file_map:
            raise KeyError(graph_key)

        stem, disk_path = file_map[graph_key]
        filename = f"{stem}.{ext}"

        if fmt == "turtle" and disk_path is not None:
            return disk_path.read_bytes(), media_type, filename

        if disk_path is None:
            raw = self.g_full.serialize(format=fmt)
        else:
            tmp_g = rdflib.Graph()
            tmp_g.parse(str(disk_path), format="turtle")
            raw = tmp_g.serialize(format=fmt)
            del tmp_g
            gc.collect()

        data_bytes = raw.encode("utf-8") if isinstance(raw, str) else raw
        return data_bytes, media_type, filename


def _load_store_in_background(fastapi_app: FastAPI) -> None:
    """Build KnowledgeGraphStore in a single daemon thread so uvicorn binds $PORT immediately."""
    try:
        store = KnowledgeGraphStore()
        fastapi_app.state.store = store
        fastapi_app.state.ready = True
    except Exception as exc:
        fastapi_app.state.load_error = str(exc)
    finally:
        fastapi_app.state.load_event.set()


def _render_loading_html(elapsed_seconds: float) -> HTMLResponse:
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <meta http-equiv="refresh" content="5">
    <title>Loading — Gimje Rice-Field CH4 Semantic Web Service</title>
    <link rel="icon" href="/static/favicon.svg" type="image/svg+xml">
    <link rel="stylesheet" href="/static/style.css">
</head>
<body>
    <header class="topbar">
        <div class="topbar-inner">
            <a class="brand" href="/">
                Gimje Rice-Field CH<sub>4</sub> KG
                <span>OWL 2 DL &middot; SOSA/SSN &middot; PROV-O</span>
            </a>
        </div>
    </header>
    <main class="container">
        <div class="card" style="max-width:680px; margin:2rem auto;">
            <h1>Knowledge Graph Is Loading&hellip;</h1>
            <p class="lead">
                The service has started and is loading the OWL 2 DL ontology, asserted RDF graph,
                and pre-materialized inferences into memory ({elapsed_seconds:.1f}s elapsed).
                Please refresh in a few seconds &mdash; this page refreshes automatically every 5 seconds.
            </p>
            <p class="kpi-sub">
                Check live status at <a href="/health"><code>/health</code></a>.
            </p>
        </div>
    </main>
    <footer class="provenance-footer">
        <div class="footer-inner">
            <div>
                <strong>Service built by Mmoya Patience Nkem</strong> &middot;
                <strong>Dataset Provenance:</strong> {PROVENANCE['creator']} &middot;
                <strong>DOI:</strong> <a href="{PROVENANCE['doi_url']}" target="_blank" rel="noopener">{PROVENANCE['doi']}</a> &middot;
                <strong>License:</strong> <a href="{PROVENANCE['license_url']}" target="_blank" rel="noopener">{PROVENANCE['license']}</a>
            </div>
            <div>
                {PROVENANCE['method']} &middot; {PROVENANCE['version']} &middot; Loading RDF graph&hellip;
            </div>
        </div>
    </footer>
</body>
</html>
"""
    return HTMLResponse(content=html, status_code=503, headers={"Retry-After": "5"})


def _require_store(request: Request, wants_json: bool = False) -> tuple[KnowledgeGraphStore | None, Response | None]:
    """Return (store, None) when ready, or (None, 503/500 Response) while loading or on failure."""
    if getattr(request.app.state, "ready", False) and request.app.state.store is not None:
        return request.app.state.store, None

    load_error = getattr(request.app.state, "load_error", None)
    if load_error:
        if wants_json:
            return None, JSONResponse({"status": "error", "detail": load_error}, status_code=500)
        return None, HTMLResponse(f"<h1>Startup Error</h1><p>{load_error}</p>", status_code=500)

    elapsed = round(time.time() - getattr(request.app.state, "started_at", time.time()), 1)
    if wants_json:
        return None, JSONResponse(
            {
                "status": "loading",
                "elapsed_seconds": elapsed,
                "message": "Knowledge graph is loading, please refresh in a few seconds.",
            },
            status_code=503,
            headers={"Retry-After": "5"},
        )
    return None, _render_loading_html(elapsed)


@asynccontextmanager
async def lifespan(fastapi_app: FastAPI):
    fastapi_app.state.store = None
    fastapi_app.state.ready = False
    fastapi_app.state.load_error = None
    fastapi_app.state.started_at = time.time()
    fastapi_app.state.load_event = threading.Event()

    loader = threading.Thread(target=_load_store_in_background, args=(fastapi_app,), daemon=True)
    # Schedule start just after lifespan yields so uvicorn binds $PORT immediately without GIL contention
    asyncio.get_running_loop().call_later(0.25, loader.start)
    yield


app = FastAPI(
    title="Gimje Rice-Field Methane (CH4) Semantic Web Service",
    description="Ontology-based Semantic Web service backed by OWL 2 DL (rice_ch4.ttl), asserted RDF (data.ttl), and pre-materialized inferences (inferred.ttl).",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def base_ctx(request: Request, active_nav: str, page_title: str) -> dict[str, Any]:
    return {
        "request": request,
        "active_nav": active_nav,
        "page_title": page_title,
        "provenance": PROVENANCE,
        "stats": request.app.state.store.stats,
    }


@app.get("/", response_class=HTMLResponse)
async def home_page(request: Request):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    ctx = base_ctx(request, "home", "Home — Gimje Rice-Field CH4 Semantic Web Service")
    ctx["year_summary"] = store.year_summary
    ctx["inferred_cards"] = store.inferred_data["summary_cards"]
    return templates.TemplateResponse(request, "home.html", ctx)


@app.get("/explore", response_class=HTMLResponse)
async def explore_page(
    request: Request,
    year: str = Query(default="all"),
    water_management: str = Query(default="all"),
    plot_id: str = Query(default=""),
):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    filtered = store.plots
    if year != "all":
        try:
            y_int = int(year)
            filtered = [p for p in filtered if p["year"] == y_int]
        except ValueError:
            pass
    if water_management != "all":
        filtered = [p for p in filtered if p["water_management"] == water_management]

    selected_plot_id = plot_id if (plot_id and plot_id in {p["field_id"] for p in filtered}) else (
        filtered[0]["field_id"] if filtered else ""
    )

    # Pass compact plot summary dicts only; Jinja's `tojson` filter serializes them safely.
    # Daily time-series data is loaded on demand from /api/plot/<field_id>/daily.
    ctx = base_ctx(request, "explore", "Explore Plots & Daily Data")
    ctx["years"] = store.years
    ctx["water_treatments"] = store.water_treatments
    ctx["selected_year"] = year
    ctx["selected_wm"] = water_management
    ctx["filtered_plots"] = filtered
    ctx["selected_plot_id"] = selected_plot_id
    ctx["selected_plot"] = store.plots_by_id.get(selected_plot_id) if selected_plot_id else None
    return templates.TemplateResponse(request, "explore.html", ctx)


@app.get("/api/plots")
async def api_plots(
    request: Request,
    year: str = Query(default="all"),
    water_management: str = Query(default="all"),
):
    store, loading_resp = _require_store(request, wants_json=True)
    if loading_resp is not None:
        return loading_resp
    filtered = store.plots
    if year != "all":
        try:
            filtered = [p for p in filtered if p["year"] == int(year)]
        except ValueError:
            pass
    if water_management != "all":
        filtered = [p for p in filtered if p["water_management"] == water_management]
    return JSONResponse({"count": len(filtered), "plots": filtered})


@app.get("/api/plot/{field_id}/daily")
async def api_plot_daily(request: Request, field_id: str):
    store, loading_resp = _require_store(request, wants_json=True)
    if loading_resp is not None:
        return loading_resp
    try:
        data = store.get_plot_daily_series(field_id)
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Plot '{field_id}' not found")
    return JSONResponse(data)


@app.get("/inferred", response_class=HTMLResponse)
async def inferred_page(request: Request):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    ctx = base_ctx(request, "inferred", "Inferred Results (Pre-Materialized)")
    ctx["inferred"] = store.inferred_data
    return templates.TemplateResponse(request, "inferred.html", ctx)


def _prepare_sparql_display(result: dict[str, Any], limit: int = SPARQL_DISPLAY_LIMIT) -> dict[str, Any]:
    """Attach display slicing metadata and (for CQ4 detailed) separate weather-day vs observation counts."""
    total = result["row_count"]
    out = dict(result)
    out["display_rows"] = result["rows"][:limit]
    out["display_count"] = len(out["display_rows"])
    out["truncated"] = total > limit
    out["display_limit"] = limit

    # If the result has CQ4 detailed columns, report weather days separately from methane observations
    cols = result["columns"]
    if {"inferred_class", "year", "dat", "ch4_flux"}.issubset(set(cols)):
        ic_i, yr_i, dat_i, fl_i = (
            cols.index("inferred_class"),
            cols.index("year"),
            cols.index("dat"),
            cols.index("ch4_flux"),
        )
        distinct_weather = {(r[ic_i], r[yr_i], r[dat_i]) for r in result["rows"]}
        hot_days = {(r[yr_i], r[dat_i]) for r in result["rows"] if "HotDay" in r[ic_i]}
        rain_days = {(r[yr_i], r[dat_i]) for r in result["rows"] if "HeavyRainDay" in r[ic_i]}
        obs_cnt = sum(1 for r in result["rows"] if r[fl_i] != "Not sampled" and r[fl_i] != "")
        not_sampled_cnt = sum(1 for r in result["rows"] if r[fl_i] == "Not sampled")
        out["extra_summary"] = (
            f"Distinct extreme weather days: {len(distinct_weather)} "
            f"(HotDay: {len(hot_days)}, HeavyRainDay: {len(rain_days)}) | "
            f"Measured CH4 observations: {obs_cnt} | "
            f"'Not sampled' weather-day rows: {not_sampled_cnt}"
        )
    else:
        out["extra_summary"] = None
    return out


def _result_to_csv_bytes(result: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(result["columns"])
    for row in result["rows"]:
        writer.writerow(row)
    return buf.getvalue().encode("utf-8")


@app.get("/sparql", response_class=HTMLResponse)
async def sparql_get(request: Request, preset: str = Query(default="cq1")):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    preset_id = preset if preset in store.presets else "cq1"
    preset_obj = store.presets[preset_id]
    result = _prepare_sparql_display(store.run_sparql_select(preset_obj["query"]))
    ctx = base_ctx(request, "sparql", "Preset SPARQL Queries")
    ctx["presets"] = list(store.presets.values())
    ctx["selected_preset"] = preset_obj
    ctx["query_text"] = preset_obj["query"]
    ctx["result"] = result
    ctx["error"] = None
    return templates.TemplateResponse(request, "sparql.html", ctx)


@app.post("/sparql", response_class=HTMLResponse)
async def sparql_post(request: Request):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    raw_body = (await request.body()).decode("utf-8")
    form_data = parse_qs(raw_body, keep_blank_values=True)
    query_text = form_data.get("query_text", [""])[0]
    preset_id = form_data.get("preset_id", ["custom"])[0]
    preset_obj = store.presets.get(preset_id)
    result = None
    error = None
    try:
        result = _prepare_sparql_display(store.run_sparql_select(query_text))
    except Exception as exc:
        error = str(exc)

    ctx = base_ctx(request, "sparql", "Preset SPARQL Queries")
    ctx["presets"] = list(store.presets.values())
    ctx["selected_preset"] = preset_obj or {
        "id": "custom",
        "short_label": "Custom",
        "title": "Custom Read-Only SPARQL Query",
        "badge": "Custom Query",
        "units_note": "Flux: g CH4 m^-2 day^-1 | Seasonal CH4: kg CH4 ha^-1 season^-1 | Yield: g m^-2 | Temp: °C | Rain: mm per day",
    }
    ctx["query_text"] = query_text
    ctx["result"] = result
    ctx["error"] = error
    return templates.TemplateResponse(request, "sparql.html", ctx)


@app.get("/sparql/export.csv")
async def sparql_export_csv_get(request: Request, preset: str = Query(default="cq1")):
    store, loading_resp = _require_store(request, wants_json=True)
    if loading_resp is not None:
        return loading_resp
    if preset not in store.presets:
        raise HTTPException(status_code=404, detail=f"Unknown preset '{preset}'")
    result = store.run_sparql_select(store.presets[preset]["query"])
    csv_bytes = _result_to_csv_bytes(result)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="sparql_{preset}.csv"'},
    )


@app.post("/sparql/export.csv")
async def sparql_export_csv_post(request: Request):
    store, loading_resp = _require_store(request, wants_json=True)
    if loading_resp is not None:
        return loading_resp
    raw_body = (await request.body()).decode("utf-8")
    form_data = parse_qs(raw_body, keep_blank_values=True)
    query_text = form_data.get("query_text", [""])[0]
    preset_id = re.sub(r"[^a-zA-Z0-9_-]", "", form_data.get("preset_id", ["custom"])[0]) or "custom"
    try:
        result = store.run_sparql_select(query_text)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    csv_bytes = _result_to_csv_bytes(result)
    return Response(
        content=csv_bytes,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="sparql_{preset_id}.csv"'},
    )


@app.get("/downloads", response_class=HTMLResponse)
async def downloads_page(request: Request):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    ctx = base_ctx(request, "downloads", "RDF Downloads (Turtle & RDF/XML)")
    ctx["download_items"] = [
        {
            "key": "ontology",
            "title": "OWL 2 DL Ontology (TBox + SKOS Vocabulary)",
            "description": "Self-contained OWL 2 DL schema with SOSA/SSN, PROV-O, SKOS, dcterms, cardinality/disjointness axioms, and 7 defined classes.",
            "triples": store.stats["ontology_triples"],
        },
        {
            "key": "data",
            "title": "Asserted Instance Graph (ABox)",
            "description": (
                f"{store.stats['plots']} plots, {store.stats['weather_records']} unique site-year weather records, "
                f"{store.stats['field_days']:,} field-day records, {store.stats['flux_observations']:,} measured CH4 observations, "
                f"and {store.stats['data_quality_flags']} data-quality flags. No pre-asserted defined classes."
            ),
            "triples": store.stats["data_triples"],
        },
        {
            "key": "inferred",
            "title": "Pre-Materialized Inferred Triples Only",
            "description": (
                f"{store.stats['inferred_triples']:,} newly inferred ABox triples: 4 defined classes + SOSA/PROV-O/inverse "
                "entailments from owlrl, plus 3 datatype-facet classes materialized from ontology axioms and "
                "independently verified with the HermiT reasoner (run via Owlready2 in Python)."
            ),
            "triples": store.stats["inferred_triples"],
        },
        {
            "key": "full",
            "title": "Full Merged Knowledge Graph (Ontology + Data + Inferred)",
            "description": "Complete merged graph loaded by this Semantic Web service.",
            "triples": store.stats["total_triples"],
        },
    ]
    return templates.TemplateResponse(request, "downloads.html", ctx)


@app.get("/download/{graph_key}.{ext}")
async def download_rdf(request: Request, graph_key: str, ext: str):
    store, loading_resp = _require_store(request, wants_json=True)
    if loading_resp is not None:
        return loading_resp
    fmt_map = {"ttl": "turtle", "rdf": "xml", "owl": "xml"}
    if ext not in fmt_map:
        raise HTTPException(status_code=400, detail="Supported extensions: .ttl (Turtle), .rdf (RDF/XML)")
    try:
        payload, media_type, filename = store.get_serialized_rdf(graph_key, fmt_map[ext])
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Unknown graph '{graph_key}'")
    return Response(
        content=payload,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/quality", response_class=HTMLResponse)
async def quality_page(request: Request):
    store, loading_resp = _require_store(request, wants_json=False)
    if loading_resp is not None:
        return loading_resp
    ctx = base_ctx(request, "quality", "Data Quality & Unit Caveats")
    ctx["quality"] = store.quality_data
    return templates.TemplateResponse(request, "quality.html", ctx)


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    svg_path = STATIC_DIR / "favicon.svg"
    return Response(content=svg_path.read_bytes(), media_type="image/svg+xml")


@app.get("/health")
async def health_check(request: Request):
    load_error = getattr(request.app.state, "load_error", None)
    if load_error:
        return JSONResponse({"status": "error", "detail": load_error}, status_code=500)
    if not getattr(request.app.state, "ready", False) or request.app.state.store is None:
        elapsed = round(time.time() - getattr(request.app.state, "started_at", time.time()), 1)
        return JSONResponse({"status": "loading", "elapsed_seconds": elapsed}, status_code=200)
    store: KnowledgeGraphStore = request.app.state.store
    return {"status": "ok", "triples": store.stats["total_triples"], "plots": store.stats["plots"]}


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
