"""
Phase 5: Automated Evaluation Script -> writes evaluation_report.md

Read-only on original Excel/CSV files, ontology/, and output/.
Uses rdflib.Graph() and pandas to verify:
1. Re-parse of ontology, data, inferred, and combined graphs without errors.
2. Core entity and anomaly counts (60, 418, 8391, 1422, 6, 31).
3. Cardinality check: each of the 60 plots links to exactly 1 variety,
   season, site, and study.
4. 30 random RDF records (seed 42) compared raw against original Excel/CSV.
5. 3 SPARQL queries compared side-by-side against identical pandas calculations.
6. Table of all 7 inferred class counts next to independent pandas counts.
"""

from __future__ import annotations

import csv
import random
from decimal import Decimal
from pathlib import Path

import pandas as pd
import rdflib
from rdflib.namespace import RDF, RDFS, SKOS

PROJECT_ROOT = Path(__file__).resolve().parent
EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
INFERRED_PATH = PROJECT_ROOT / "output" / "inferred.ttl"
QUERIES_DIR = PROJECT_ROOT / "queries"
REPORT_PATH = PROJECT_ROOT / "evaluation_report.md"

RICE = rdflib.Namespace("http://example.org/gimje-rice-ch4/ontology#")

COURSE_URI_TO_STR = {
    RICE.CourseState_Flooding: "flooding",
    RICE.CourseState_Drainage: "drainage",
    RICE.CourseState_AWD: "awd",
}


def dec_eq(rdf_val, orig_str: str) -> bool:
    if rdf_val is None and orig_str == "":
        return True
    if rdf_val is None or orig_str == "":
        return False
    return Decimal(str(rdf_val)) == Decimal(orig_str)


def load_csv_lookup() -> tuple[dict[tuple[str, int], dict[str, str]], pd.DataFrame]:
    lookup: dict[tuple[str, int], dict[str, str]] = {}
    frames = []
    meta = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")
    year_by_fid = {str(r["field_id"]).strip(): int(r["year"]) for _, r in meta.iterrows()}

    for csv_path in sorted(CSV_DIR.glob("*.csv")):
        fid = csv_path.stem
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                dat = int(row["DAT"].strip())
                lookup[(fid, dat)] = {
                    "tavg": row["tavg"].strip(),
                    "rain_mm": row["rain_mm"].strip(),
                    "course_type": row["course_type"].strip(),
                    "ch4_flux": row["ch4_flux"].strip(),
                }
        df = pd.read_csv(csv_path)
        df["field_id"] = fid
        df["year"] = year_by_fid[fid]
        frames.append(df)

    return lookup, pd.concat(frames, ignore_index=True)


def main() -> None:
    sections: list[str] = []
    all_passed = True

    sections.append("# Evaluation Report — Gimje Rice-Field CH4 Knowledge Graph")
    sections.append("")
    sections.append(
        "Prepared by Mmoya Patience Nkem for Smart Convergence, Suncheon National University, December 2026. "
        "The author selected the dataset and scope, directed the ontology design and data modelling, "
        "reviewed the generated code, and ran the reasoner and evaluation checks. "
        "AI coding assistants (Antigravity, Claude) were used for implementation support."
    )
    sections.append("")
    sections.append("Generated directly from `evaluate.py` (raw unedited verification outputs; original data, `ontology/`, and `output/` untouched).")
    sections.append("")

    # ------------------------------------------------------------------
    # 1. Re-parse ontology + data + inferred without errors
    # ------------------------------------------------------------------
    g_ont = rdflib.Graph()
    g_ont.parse(str(ONTOLOGY_PATH), format="turtle")

    g_data = rdflib.Graph()
    g_data.parse(str(DATA_PATH), format="turtle")

    g_inf = rdflib.Graph()
    g_inf.parse(str(INFERRED_PATH), format="turtle")

    g_ont_data = rdflib.Graph()
    g_ont_data.parse(str(ONTOLOGY_PATH), format="turtle")
    g_ont_data.parse(str(DATA_PATH), format="turtle")

    g_full = rdflib.Graph()
    g_full.parse(str(ONTOLOGY_PATH), format="turtle")
    g_full.parse(str(DATA_PATH), format="turtle")
    g_full.parse(str(INFERRED_PATH), format="turtle")

    sections.append("## 1. Graph Re-Parse Verification (`rdflib.Graph`)")
    sections.append("")
    sections.append("```text")
    sections.append(f"ontology/rice_ch4.ttl:               {len(g_ont):>7,} triples  [PARSE OK]")
    sections.append(f"output/data.ttl:                     {len(g_data):>7,} triples  [PARSE OK]")
    sections.append(f"output/inferred.ttl:                 {len(g_inf):>7,} triples  [PARSE OK]")
    sections.append(f"ontology + data.ttl:                 {len(g_ont_data):>7,} triples  [PARSE OK]")
    sections.append(f"ontology + data.ttl + inferred.ttl:  {len(g_full):>7,} triples  [PARSE OK]")
    sections.append("```")
    sections.append("")

    # ------------------------------------------------------------------
    # 2. Core entity and anomaly counts
    # ------------------------------------------------------------------
    actual_counts = {
        "FieldPlot": (len(list(g_data.subjects(RDF.type, RICE.FieldPlot))), 60),
        "DailyWeatherRecord": (len(list(g_data.subjects(RDF.type, RICE.DailyWeatherRecord))), 418),
        "FieldDayRecord": (len(list(g_data.subjects(RDF.type, RICE.FieldDayRecord))), 8391),
        "MethaneFluxObservation": (len(list(g_data.subjects(RDF.type, RICE.MethaneFluxObservation))), 1422),
        "WaterLabelMismatchFlag (mismatch plots)": (len(list(g_data.subjects(RDF.type, RICE.WaterLabelMismatchFlag))), 6),
        "NegativeFluxFlag (negative fluxes)": (len(list(g_data.subjects(RDF.type, RICE.NegativeFluxFlag))), 31),
    }

    sections.append("## 2. Core Entity & Anomaly Counts (`output/data.ttl`)")
    sections.append("")
    sections.append("```text")
    sections.append(f"{'Entity / Anomaly':<42} {'Actual':>8} {'Expected':>10} {'Status':>8}")
    sections.append("-" * 72)
    for label, (act, exp) in actual_counts.items():
        ok = act == exp
        if not ok:
            all_passed = False
        sections.append(f"{label:<42} {act:>8} {exp:>10} {'OK' if ok else 'FAIL':>8}")
    sections.append("```")
    sections.append("")

    # ------------------------------------------------------------------
    # 3. Exactly-one cardinality check per plot (variety, season, site, study)
    # ------------------------------------------------------------------
    plots = sorted(g_data.subjects(RDF.type, RICE.FieldPlot), key=str)
    link_props = [
        ("rice:hasRiceVariety", RICE.hasRiceVariety),
        ("rice:inGrowingSeason", RICE.inGrowingSeason),
        ("rice:locatedAtSite", RICE.locatedAtSite),
        ("rice:reportedInStudy", RICE.reportedInStudy),
    ]
    sections.append("## 3. Plot Exactly-One Link Cardinality Check (All 60 Plots)")
    sections.append("")
    sections.append("```text")
    sections.append(f"{'Property':<26} {'Plots with == 1':>16} {'Violations':>12} {'Status':>8}")
    sections.append("-" * 66)
    for pname, puri in link_props:
        violations = []
        for p in plots:
            objs = list(g_data.objects(p, puri))
            if len(objs) != 1:
                violations.append((str(p), len(objs)))
        ok = len(violations) == 0 and len(plots) == 60
        if not ok:
            all_passed = False
        sections.append(f"{pname:<26} {len(plots) - len(violations):>12} / {len(plots):<2} {len(violations):>12} {'OK' if ok else 'FAIL':>8}")
    sections.append("```")
    sections.append("")

    # ------------------------------------------------------------------
    # 4. 30 random RDF records (seed 42) vs original Excel/CSV values
    # ------------------------------------------------------------------
    meta_df = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")
    meta_by_fid = {str(r["field_id"]).strip(): r for _, r in meta_df.iterrows()}
    csv_lookup, cdf = load_csv_lookup()

    rng = random.Random(42)
    sample_plots = rng.sample(plots, 10)
    field_days = sorted(g_data.subjects(RDF.type, RICE.FieldDayRecord), key=str)
    sample_fds = rng.sample(field_days, 10)
    flux_obs = sorted(g_data.subjects(RDF.type, RICE.MethaneFluxObservation), key=str)
    sample_obs = rng.sample(flux_obs, 10)

    sections.append("## 4. 30 Random RDF Records (seed=42) vs Original Excel/CSV Values")
    sections.append("")
    sections.append("```text")
    sections.append("Part A: 10 Random FieldPlot Records vs input_fields_meta.xlsx")
    sections.append(f"{'field_id':<14} {'yr':>4} {'variety':<12} {'wm':<14} {'rdf_ch4':>10} {'xls_ch4':>10} {'rdf_yld':>8} {'xls_yld':>8} {'Status':>8}")
    sections.append("-" * 96)

    total_checked = 0
    total_matched = 0

    for p in sample_plots:
        fid = str(g_full.value(p, RICE.hasFieldId))
        orig = meta_by_fid[fid]
        rdf_yr = int(g_full.value(g_full.value(p, RICE.inGrowingSeason), RICE.hasYear))
        rdf_var = str(g_full.value(g_full.value(p, RICE.hasRiceVariety), SKOS.notation))
        rdf_wm = str(g_full.value(g_full.value(p, RICE.hasWaterManagement), SKOS.notation))
        rdf_ch4 = g_full.value(p, RICE.hasSeasonalCH4)
        rdf_yld = g_full.value(p, RICE.hasGrainYield)
        site = g_full.value(p, RICE.locatedAtSite)
        rdf_lat = g_full.value(site, RICE.hasLatitude)
        rdf_lon = g_full.value(site, RICE.hasLongitude)
        rdf_plant = str(g_full.value(p, RICE.hasPlantingDate))[:10]
        rdf_harv = str(g_full.value(p, RICE.hasHarvestingDate))[:10]

        ok = (
            rdf_yr == int(orig["year"])
            and rdf_var == str(orig["rice_variety"]).strip()
            and rdf_wm == str(orig["water_management"]).strip()
            and dec_eq(rdf_ch4, str(orig["seasonal_ch4"]))
            and dec_eq(rdf_yld, str(orig["grain_yield"]))
            and dec_eq(rdf_lat, str(orig["LAT"]))
            and dec_eq(rdf_lon, str(orig["LON"]))
            and rdf_plant == pd.Timestamp(orig["planting_date"]).strftime("%Y-%m-%d")
            and rdf_harv == pd.Timestamp(orig["harvesting_date"]).strftime("%Y-%m-%d")
        )
        total_checked += 1
        if ok:
            total_matched += 1
        else:
            all_passed = False
        sections.append(
            f"{fid:<14} {rdf_yr:>4} {rdf_var:<12} {rdf_wm:<14} "
            f"{float(rdf_ch4):>10.4f} {float(orig['seasonal_ch4']):>10.4f} "
            f"{float(rdf_yld):>8.2f} {float(orig['grain_yield']):>8.2f} {'OK' if ok else 'DIFF':>8}"
        )

    sections.append("")
    sections.append("Part B: 10 Random FieldDayRecord Records vs ch4/ch4/<field_id>.csv")
    sections.append(f"{'field_id':<14} {'DAT':>4} {'rdf_tavg':>9} {'csv_tavg':>9} {'rdf_rain':>9} {'csv_rain':>9} {'course':<9} {'rdf_flux':>10} {'csv_flux':>10} {'Status':>7}")
    sections.append("-" * 100)

    for fd in sample_fds:
        plot = g_data.value(fd, RICE.forPlot)
        fid = str(g_data.value(plot, RICE.hasFieldId))
        dat = int(g_data.value(fd, RICE.hasDAT))
        w = g_data.value(fd, RICE.hasDailyWeather)
        rdf_tavg = g_data.value(w, RICE.hasAverageTemperature)
        rdf_rain = g_data.value(w, RICE.hasRainfall)
        rdf_course = COURSE_URI_TO_STR[g_data.value(fd, RICE.hasWaterCourseState)]
        obs = g_data.value(fd, RICE.hasFieldDayFluxObservation)
        rdf_flux = g_data.value(obs, RICE.hasMethaneFlux) if obs is not None else None
        orig = csv_lookup[(fid, dat)]

        ok = (
            dec_eq(rdf_tavg, orig["tavg"])
            and dec_eq(rdf_rain, orig["rain_mm"])
            and rdf_course == orig["course_type"]
            and dec_eq(rdf_flux, orig["ch4_flux"])
        )
        total_checked += 1
        if ok:
            total_matched += 1
        else:
            all_passed = False
        rf_str = f"{float(rdf_flux):.5f}" if rdf_flux is not None else "<blank>"
        cf_str = f"{float(orig['ch4_flux']):.5f}" if orig["ch4_flux"] != "" else "<blank>"
        sections.append(
            f"{fid:<14} {dat:>4} {float(rdf_tavg):>9.2f} {float(orig['tavg']):>9.2f} "
            f"{float(rdf_rain):>9.2f} {float(orig['rain_mm']):>9.2f} {rdf_course:<9} "
            f"{rf_str:>10} {cf_str:>10} {'OK' if ok else 'DIFF':>7}"
        )

    sections.append("")
    sections.append("Part C: 10 Random MethaneFluxObservation Records vs ch4/ch4/<field_id>.csv")
    sections.append(f"{'field_id':<14} {'DAT':>4} {'rdf_tavg':>9} {'csv_tavg':>9} {'rdf_rain':>9} {'csv_rain':>9} {'course':<9} {'rdf_flux':>10} {'csv_flux':>10} {'Status':>7}")
    sections.append("-" * 100)

    for obs in sample_obs:
        plot = g_data.value(obs, RICE.observedPlot)
        fid = str(g_data.value(plot, RICE.hasFieldId))
        dat = int(g_data.value(obs, RICE.hasDAT))
        rdf_flux = g_data.value(obs, RICE.hasMethaneFlux)
        fd = g_data.value(obs, RICE.recordedOnFieldDay)
        w = g_data.value(fd, RICE.hasDailyWeather)
        rdf_tavg = g_data.value(w, RICE.hasAverageTemperature)
        rdf_rain = g_data.value(w, RICE.hasRainfall)
        rdf_course = COURSE_URI_TO_STR[g_data.value(fd, RICE.hasWaterCourseState)]
        orig = csv_lookup[(fid, dat)]

        ok = (
            dec_eq(rdf_tavg, orig["tavg"])
            and dec_eq(rdf_rain, orig["rain_mm"])
            and rdf_course == orig["course_type"]
            and dec_eq(rdf_flux, orig["ch4_flux"])
        )
        total_checked += 1
        if ok:
            total_matched += 1
        else:
            all_passed = False
        sections.append(
            f"{fid:<14} {dat:>4} {float(rdf_tavg):>9.2f} {float(orig['tavg']):>9.2f} "
            f"{float(rdf_rain):>9.2f} {float(orig['rain_mm']):>9.2f} {rdf_course:<9} "
            f"{float(rdf_flux):>10.5f} {float(orig['ch4_flux']):>10.5f} {'OK' if ok else 'DIFF':>7}"
        )

    sections.append("")
    sections.append(f"Random Sample Summary (seed=42): {total_matched} / {total_checked} exact matches ({total_checked - total_matched} mismatches)")
    sections.append("```")
    sections.append("")

    # ------------------------------------------------------------------
    # 5. SPARQL 1.1 queries (CQ1–CQ8, incl. detailed/per-plot) vs pandas
    # ------------------------------------------------------------------
    sections.append("## 5. SPARQL 1.1 Queries vs Independent Pandas Calculations (CQ1–CQ8)")
    sections.append("")
    sections.append("```text")

    # Query 1: CQ1 — Year x Water Management (incl. AVG, MIN, MAX grain yield)
    q1 = (QUERIES_DIR / "cq1_water_management_summary.rq").read_text(encoding="utf-8")
    q1_res = list(g_full.query(q1))
    pd_q1 = (
        meta_df.groupby(["year", "water_management"])
        .agg(
            plot_count=("field_id", "count"),
            avg_ch4=("seasonal_ch4", "mean"),
            min_ch4=("seasonal_ch4", "min"),
            max_ch4=("seasonal_ch4", "max"),
            avg_yld=("grain_yield", "mean"),
            min_yld=("grain_yield", "min"),
            max_yld=("grain_yield", "max"),
        )
        .reset_index()
        .sort_values(["year", "water_management"])
    )
    pd_q1_map = {(int(r["year"]), str(r["water_management"])): r for _, r in pd_q1.iterrows()}

    sections.append("Query 1 (cq1_water_management_summary.rq) — Seasonal CH4 & Grain Yield (AVG, MIN, MAX) by Year x Water Management")
    sections.append(f"{'year':>4} {'water_mgmt':<14} {'n':>3} {'sp_ch4':>9} {'pd_ch4':>9} {'sp_avgY':>8} {'sp_minY':>8} {'pd_minY':>8} {'sp_maxY':>8} {'pd_maxY':>8} {'max_delta':>10} {'Status':>7}")
    sections.append("-" * 108)
    for row in q1_res:
        key = (int(row.year), str(row.water_management))
        pr = pd_q1_map[key]
        max_d = max(
            abs(float(row.avg_seasonal_ch4) - float(pr["avg_ch4"])),
            abs(float(row.min_seasonal_ch4) - float(pr["min_ch4"])),
            abs(float(row.max_seasonal_ch4) - float(pr["max_ch4"])),
            abs(float(row.avg_grain_yield) - float(pr["avg_yld"])),
            abs(float(row.min_grain_yield) - float(pr["min_yld"])),
            abs(float(row.max_grain_yield) - float(pr["max_yld"])),
        )
        ok = int(row.plot_count) == int(pr["plot_count"]) and max_d < 1e-6
        if not ok:
            all_passed = False
        sections.append(
            f"{key[0]:>4} {key[1]:<14} {int(row.plot_count):>3} "
            f"{float(row.avg_seasonal_ch4):>9.4f} {float(pr['avg_ch4']):>9.4f} "
            f"{float(row.avg_grain_yield):>8.2f} "
            f"{float(row.min_grain_yield):>8.2f} {float(pr['min_yld']):>8.2f} "
            f"{float(row.max_grain_yield):>8.2f} {float(pr['max_yld']):>8.2f} {max_d:>10.2e} {'OK' if ok else 'DIFF':>7}"
        )

    # Query 2: CQ2 — Year x Rice Variety
    q2 = (QUERIES_DIR / "cq2_year_variety_comparison.rq").read_text(encoding="utf-8")
    q2_res = list(g_full.query(q2))
    pd_q2 = (
        meta_df.groupby(["year", "rice_variety"])
        .agg(
            plot_count=("field_id", "count"),
            avg_ch4=("seasonal_ch4", "mean"),
            avg_yld=("grain_yield", "mean"),
        )
        .reset_index()
        .sort_values(["year"])
    )
    pd_q2_map = {(int(r["year"]), str(r["rice_variety"])): r for _, r in pd_q2.iterrows()}

    sections.append("")
    sections.append("Query 2 (cq2_year_variety_comparison.rq) — Seasonal CH4 & Grain Yield by Year x Rice Variety")
    sections.append(f"{'year':>4} {'variety':<13} {'sp_n':>4} {'pd_n':>4} {'sp_ch4':>10} {'pd_ch4':>10} {'sp_yld':>9} {'pd_yld':>9} {'max_delta':>10} {'Status':>7}")
    sections.append("-" * 91)
    for row in q2_res:
        key = (int(row.year), str(row.rice_variety))
        pr = pd_q2_map[key]
        d_ch4 = abs(float(row.avg_seasonal_ch4) - float(pr["avg_ch4"]))
        d_yld = abs(float(row.avg_grain_yield) - float(pr["avg_yld"]))
        max_d = max(d_ch4, d_yld)
        ok = int(row.plot_count) == int(pr["plot_count"]) and max_d < 1e-6
        if not ok:
            all_passed = False
        sections.append(
            f"{key[0]:>4} {key[1]:<13} {int(row.plot_count):>4} {int(pr['plot_count']):>4} "
            f"{float(row.avg_seasonal_ch4):>10.4f} {float(pr['avg_ch4']):>10.4f} "
            f"{float(row.avg_grain_yield):>9.3f} {float(pr['avg_yld']):>9.3f} {max_d:>10.2e} {'OK' if ok else 'DIFF':>7}"
        )

    # Query 3: CQ3 — Daily CH4 Flux by Water Course State + Distinct Calendar Days + Peak DAT(s)
    q3 = (QUERIES_DIR / "cq3_daily_flux_by_water_state.rq").read_text(encoding="utf-8")
    q3_res = list(g_full.query(q3))
    measured_df = cdf[cdf["ch4_flux"].notna()]

    sections.append("")
    sections.append("Query 3 (cq3_daily_flux_by_water_state.rq) — Measured Daily CH4 Flux, Distinct Calendar Days & Peak DAT(s)")
    sections.append(f"{'course':<10} {'sp_obs':>6} {'pd_obs':>6} {'sp_days':>7} {'pd_days':>7} {'sp_avg':>10} {'pd_avg':>10} {'sp_max':>10} {'peak_dats':<10} {'max_delta':>10} {'Status':>7}")
    sections.append("-" * 107)
    for row in q3_res:
        ct = str(row.course_type)
        sub = measured_df[measured_df["course_type"] == ct]
        pd_obs = len(sub)
        pd_days = sub[["year", "DAT"]].drop_duplicates().shape[0]
        pd_avg = float(sub["ch4_flux"].mean())
        pd_min = float(sub["ch4_flux"].min())
        pd_max = float(sub["ch4_flux"].max())
        pd_peaks = sorted({str(int(d)) for d in sub[sub["ch4_flux"] == pd_max]["DAT"]})
        sp_peaks = sorted({x.strip() for x in str(row.peak_flux_dats).split(",") if x.strip()})
        max_d = max(
            abs(float(row.avg_ch4_flux) - pd_avg),
            abs(float(row.min_ch4_flux) - pd_min),
            abs(float(row.max_ch4_flux) - pd_max),
        )
        ok = (
            int(row.measured_obs_count) == pd_obs
            and int(row.distinct_calendar_days) == pd_days
            and sp_peaks == pd_peaks
            and max_d < 1e-6
        )
        if not ok:
            all_passed = False
        sections.append(
            f"{ct:<10} {int(row.measured_obs_count):>6} {pd_obs:>6} "
            f"{int(row.distinct_calendar_days):>7} {pd_days:>7} "
            f"{float(row.avg_ch4_flux):>10.6f} {pd_avg:>10.6f} "
            f"{float(row.max_ch4_flux):>10.6f} {','.join(sp_peaks):<10} {max_d:>10.2e} {'OK' if ok else 'DIFF':>7}"
        )

    # Query 4 detailed, Query 7 per plot, Query 8 per plot checks
    weather_unique = cdf.drop_duplicates(subset=["year", "DAT"])
    hot_w = weather_unique[weather_unique["tavg"] >= 28]
    rain_w = weather_unique[weather_unique["rain_mm"] >= 50]

    q4d_res = list(g_full.query((QUERIES_DIR / "cq4_detailed_weather_flux.rq").read_text(encoding="utf-8")))
    q4d_wdays = len({(str(r.inferred_class), int(r.year), int(r.dat)) for r in q4d_res})
    q4d_obs = sum(1 for r in q4d_res if str(r.ch4_flux) != "Not sampled")
    q4d_ns = sum(1 for r in q4d_res if str(r.ch4_flux) == "Not sampled")
    pd_hot_m = measured_df.merge(hot_w[["year", "DAT"]], on=["year", "DAT"])
    pd_rain_m = measured_df.merge(rain_w[["year", "DAT"]], on=["year", "DAT"])
    pd_q4d_obs = len(pd_hot_m) + len(pd_rain_m)
    pd_q4d_ns = (len(hot_w) - pd_hot_m[["year", "DAT"]].drop_duplicates().shape[0]) + (
        len(rain_w) - pd_rain_m[["year", "DAT"]].drop_duplicates().shape[0]
    )
    q4d_ok = (
        q4d_wdays == len(hot_w) + len(rain_w)
        and q4d_obs == pd_q4d_obs
        and q4d_ns == pd_q4d_ns
        and len(q4d_res) == pd_q4d_obs + pd_q4d_ns
    )
    if not q4d_ok:
        all_passed = False

    q7p_res = list(g_full.query((QUERIES_DIR / "cq7_per_plot_provenance.rq").read_text(encoding="utf-8")))
    q7p_ids = {str(r.field_id) for r in q7p_res}
    q7p_ok = len(q7p_res) == len(q7p_ids) == len(meta_df) and q7p_ids == set(meta_df["field_id"].astype(str).str.strip())
    if not q7p_ok:
        all_passed = False

    q8p_res = list(g_full.query((QUERIES_DIR / "cq8_per_plot_sampling_coverage.rq").read_text(encoding="utf-8")))
    q8p_tot = sum(int(r.total_field_days) for r in q8p_res)
    q8p_meas = sum(int(r.measured_field_days) for r in q8p_res)
    q8p_unmeas = sum(int(r.unmeasured_field_days) for r in q8p_res)
    q8p_add_ok = all(
        int(r.measured_field_days) + int(r.unmeasured_field_days) == int(r.total_field_days)
        for r in q8p_res
    )
    q8p_ok = (
        len(q8p_res) == len(meta_df)
        and q8p_add_ok
        and q8p_tot == len(cdf)
        and q8p_meas == len(measured_df)
        and q8p_unmeas == len(cdf) - len(measured_df)
    )
    if not q8p_ok:
        all_passed = False

    sections.append("")
    sections.append("Detailed / Per-Plot Competency Queries (CQ4 detailed, CQ7 per plot, CQ8 per plot) vs Pandas")
    sections.append(
        f"  CQ4 detailed (cq4_detailed_weather_flux.rq):       rows={len(q4d_res)}/{pd_q4d_obs + pd_q4d_ns}, "
        f"weather_days={q4d_wdays}/{len(hot_w) + len(rain_w)}, obs={q4d_obs}/{pd_q4d_obs}, "
        f"Not_sampled={q4d_ns}/{pd_q4d_ns} -> {'OK' if q4d_ok else 'DIFF'}"
    )
    sections.append(
        f"  CQ7 per plot (cq7_per_plot_provenance.rq):         rows={len(q7p_res)} (unique={len(q7p_ids)}) / {len(meta_df)} -> {'OK' if q7p_ok else 'DIFF'}"
    )
    sections.append(
        f"  CQ8 per plot (cq8_per_plot_sampling_coverage.rq):  plots={len(q8p_res)}/{len(meta_df)}, "
        f"total={q8p_tot:,}/{len(cdf):,}, measured={q8p_meas:,}/{len(measured_df):,}, "
        f"unmeasured={q8p_unmeas:,}/{len(cdf) - len(measured_df):,}, additivity={q8p_add_ok} -> {'OK' if q8p_ok else 'DIFF'}"
    )
    sections.append("```")
    sections.append("")

    # ------------------------------------------------------------------
    # 6. Table of the 7 inferred class counts next to pandas counts
    # ------------------------------------------------------------------
    mismatch_pd = 0
    for _, r in meta_df.iterrows():
        fid = str(r["field_id"]).strip()
        wm = str(r["water_management"]).strip()
        sub = cdf[cdf["field_id"] == fid]
        if ("+awd" in wm) != (sub["course_type"] == "awd").any():
            mismatch_pd += 1

    inferred_vs_pandas = [
        ("HotDay", "script + HermiT (Owlready2)", int((weather_unique["tavg"] >= 28).sum())),
        ("HeavyRainDay", "script + HermiT (Owlready2)", int((weather_unique["rain_mm"] >= 50).sum())),
        ("NegativeFluxObservation", "script + HermiT (Owlready2)", int((cdf["ch4_flux"] < 0).sum())),
        ("MeasuredFieldDay", "owlrl + HermiT (Owlready2)", int(cdf["ch4_flux"].notna().sum())),
        ("AWDFieldDay", "owlrl + HermiT (Owlready2)", int((cdf["course_type"] == "awd").sum())),
        ("AWDManagedPlot", "owlrl + HermiT (Owlready2)", int(meta_df["water_management"].str.contains(r"\+awd", regex=True).sum())),
        ("WaterLabelMismatchPlot", "owlrl + HermiT (Owlready2)", mismatch_pd),
    ]

    sections.append("## 6. Seven Inferred Classes (RDF `inferred.ttl`) vs Independent Pandas Counts")
    sections.append("")
    sections.append("```text")
    sections.append(f"{'Defined Class':<26} {'Asserted':>8} {'Inferred':>9} {'Pandas':>8} {'Reasoner':<28} {'Status':>7}")
    sections.append("-" * 92)
    for cls_name, src, pd_cnt in inferred_vs_pandas:
        ass_cnt = len(list(g_data.subjects(RDF.type, RICE[cls_name])))
        inf_cnt = len(list(g_inf.subjects(RDF.type, RICE[cls_name])))
        ok = ass_cnt == 0 and inf_cnt == pd_cnt
        if not ok:
            all_passed = False
        sections.append(f"rice:{cls_name:<21} {ass_cnt:>8} {inf_cnt:>9} {pd_cnt:>8} {src:<28} {'OK' if ok else 'DIFF':>7}")
    sections.append("```")
    sections.append("")
    sections.append(f"**Overall Evaluation Status:** `{'ALL CHECKS PASSED' if all_passed else 'FAILURES DETECTED'}`")
    sections.append("")

    report_text = "\n".join(sections)
    REPORT_PATH.write_text(report_text, encoding="utf-8")
    print(report_text)

    if not all_passed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
