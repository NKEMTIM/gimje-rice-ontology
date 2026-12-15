"""
Independent SPARQL vs. Pandas Verification for ALL 8 Competency Questions (CQ1–CQ8),
covering all 11 SPARQL queries (8 existing/updated + 3 new detailed/per-plot queries).

Rules enforced:
- Read-only on original Excel/CSV files, ontology/, and output/.
- Expected values are computed dynamically from input_fields_meta.xlsx and ch4/ch4/*.csv
  with pandas (never hardcoded as the source of expected values).
- Checks for duplicate counting caused by joins on every multi-table query.
- Reports exact row counts, maximum numeric differences, and any discrepancies honestly.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import rdflib
from rdflib.namespace import RDF

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
INFERRED_PATH = PROJECT_ROOT / "output" / "inferred.ttl"
QUERIES_DIR = PROJECT_ROOT / "queries"

RICE = rdflib.Namespace("http://example.org/gimje-rice-ch4/ontology#")


def load_pandas_raw() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    meta = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")
    meta["field_id"] = meta["field_id"].astype(str).str.strip()
    meta["exp_code"] = meta["field_id"].str[8:10]
    meta["water_management"] = meta["water_management"].astype(str).str.strip()
    meta["rice_variety"] = meta["rice_variety"].astype(str).str.strip()
    meta["reference"] = meta["reference"].astype(str).str.strip()
    meta["director"] = meta["director"].astype(str).str.strip()

    frames = []
    for _, row in meta.iterrows():
        fid = row["field_id"]
        df = pd.read_csv(CSV_DIR / f"{fid}.csv")
        df["field_id"] = fid
        df["year"] = int(row["year"])
        df["exp_code"] = row["exp_code"]
        df["water_management"] = row["water_management"]
        df["course_type"] = df["course_type"].astype(str).str.strip()
        frames.append(df)

    cdf = pd.concat(frames, ignore_index=True)
    weather = cdf.drop_duplicates(subset=["year", "DAT"]).copy()
    return meta, cdf, weather


def load_rdf_graph() -> tuple[rdflib.Graph, rdflib.Graph]:
    g_inf = rdflib.Graph()
    g_inf.parse(str(INFERRED_PATH), format="turtle")

    g_full = rdflib.Graph()
    g_full.parse(str(ONTOLOGY_PATH), format="turtle")
    g_full.parse(str(DATA_PATH), format="turtle")
    g_full.parse(str(INFERRED_PATH), format="turtle")
    return g_full, g_inf


def run_q(g: rdflib.Graph, filename: str) -> tuple[list[str], list[dict[str, str]]]:
    qtext = (QUERIES_DIR / filename).read_text(encoding="utf-8")
    res = g.query(qtext)
    cols = [str(v) for v in res.vars]
    rows = []
    for r in res:
        rows.append({cols[i]: (str(r[i]) if r[i] is not None else "") for i in range(len(cols))})
    return cols, rows


def main() -> None:
    meta, cdf, weather = load_pandas_raw()
    g_full, g_inf = load_rdf_graph()
    measured = cdf[cdf["ch4_flux"].notna()].copy()

    all_ok = True
    summary_rows: list[tuple[str, str, int, int, str, str]] = []

    print("=== Independent SPARQL vs. Pandas Verification (ALL 8 CQs / 11 Queries) ===")
    print(f"Loaded RDF graph: {len(g_full):,} triples | Pandas raw: {len(meta)} plots, {len(weather)} weather days, {len(cdf):,} field-days, {len(measured):,} measured flux obs")
    print("")

    # ------------------------------------------------------------------
    # CQ1: Year x Water Management (incl. MIN/MAX grain yield)
    # ------------------------------------------------------------------
    _, sp_cq1 = run_q(g_full, "cq1_water_management_summary.rq")
    pd_cq1 = (
        meta.groupby(["year", "water_management"])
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
    pd_cq1_map = {(int(r["year"]), r["water_management"]): r for _, r in pd_cq1.iterrows()}
    cq1_max_delta = 0.0
    cq1_ok = len(sp_cq1) == len(pd_cq1)
    print("--- CQ1: Seasonal CH4 & Grain Yield (AVG, MIN, MAX) by Year x Water Management ---")
    print(f"{'yr':>4} {'water_mgmt':<14} {'n':>3} {'sp_avgY':>8} {'pd_avgY':>8} {'sp_minY':>8} {'pd_minY':>8} {'sp_maxY':>8} {'pd_maxY':>8} {'max_d':>9} {'Status':>6}")
    for r in sp_cq1:
        k = (int(r["year"]), r["water_management"])
        pr = pd_cq1_map[k]
        deltas = [
            abs(float(r["avg_seasonal_ch4"]) - float(pr["avg_ch4"])),
            abs(float(r["min_seasonal_ch4"]) - float(pr["min_ch4"])),
            abs(float(r["max_seasonal_ch4"]) - float(pr["max_ch4"])),
            abs(float(r["avg_grain_yield"]) - float(pr["avg_yld"])),
            abs(float(r["min_grain_yield"]) - float(pr["min_yld"])),
            abs(float(r["max_grain_yield"]) - float(pr["max_yld"])),
        ]
        md = max(deltas)
        cq1_max_delta = max(cq1_max_delta, md)
        row_ok = int(r["plot_count"]) == int(pr["plot_count"]) and md < 1e-6
        cq1_ok = cq1_ok and row_ok
        print(
            f"{k[0]:>4} {k[1]:<14} {int(r['plot_count']):>3} "
            f"{float(r['avg_grain_yield']):>8.2f} {float(pr['avg_yld']):>8.2f} "
            f"{float(r['min_grain_yield']):>8.2f} {float(pr['min_yld']):>8.2f} "
            f"{float(r['max_grain_yield']):>8.2f} {float(pr['max_yld']):>8.2f} {md:>9.2e} {'OK' if row_ok else 'DIFF':>6}"
        )
    sp_cq1_plots = sum(int(r["plot_count"]) for r in sp_cq1)
    cq1_ok = cq1_ok and sp_cq1_plots == len(meta)
    print(f"CQ1 total plots summed={sp_cq1_plots} (pandas={len(meta)}, no duplicate counting) | max_delta={cq1_max_delta:.2e} -> {'PASS' if cq1_ok else 'FAIL'}\n")
    summary_rows.append(("CQ1", "cq1_water_management_summary.rq", len(sp_cq1), len(pd_cq1), f"{cq1_max_delta:.2e}", "PASS" if cq1_ok else "FAIL"))
    all_ok = all_ok and cq1_ok

    # ------------------------------------------------------------------
    # CQ2 (unchanged): Year x Rice Variety
    # ------------------------------------------------------------------
    _, sp_cq2 = run_q(g_full, "cq2_year_variety_comparison.rq")
    pd_cq2 = (
        meta.groupby(["year", "rice_variety"])
        .agg(
            plot_count=("field_id", "count"),
            avg_ch4=("seasonal_ch4", "mean"),
            avg_yld=("grain_yield", "mean"),
            min_ch4=("seasonal_ch4", "min"),
            max_ch4=("seasonal_ch4", "max"),
        )
        .reset_index()
        .sort_values("year")
    )
    pd_cq2_map = {(int(r["year"]), r["rice_variety"]): r for _, r in pd_cq2.iterrows()}
    cq2_max_delta = 0.0
    cq2_ok = len(sp_cq2) == len(pd_cq2)
    print("--- CQ2 (unchanged): Year & Rice Variety Comparison ---")
    for r in sp_cq2:
        k = (int(r["year"]), r["rice_variety"])
        pr = pd_cq2_map[k]
        md = max(
            abs(float(r["avg_seasonal_ch4"]) - float(pr["avg_ch4"])),
            abs(float(r["avg_grain_yield"]) - float(pr["avg_yld"])),
            abs(float(r["min_seasonal_ch4"]) - float(pr["min_ch4"])),
            abs(float(r["max_seasonal_ch4"]) - float(pr["max_ch4"])),
        )
        cq2_max_delta = max(cq2_max_delta, md)
        row_ok = int(r["plot_count"]) == int(pr["plot_count"]) and md < 1e-6
        cq2_ok = cq2_ok and row_ok
        print(f"  year={k[0]} variety={k[1]:<12} sp_n={r['plot_count']} pd_n={pr['plot_count']} max_delta={md:.2e} -> {'OK' if row_ok else 'DIFF'}")
    print(f"CQ2 -> {'PASS' if cq2_ok else 'FAIL'}\n")
    summary_rows.append(("CQ2", "cq2_year_variety_comparison.rq", len(sp_cq2), len(pd_cq2), f"{cq2_max_delta:.2e}", "PASS" if cq2_ok else "FAIL"))
    all_ok = all_ok and cq2_ok

    # ------------------------------------------------------------------
    # CQ3 (updated): Daily CH4 Flux by Water Course State + distinct calendar days + peak DATs
    # ------------------------------------------------------------------
    _, sp_cq3 = run_q(g_full, "cq3_daily_flux_by_water_state.rq")
    cq3_max_delta = 0.0
    cq3_ok = len(sp_cq3) == measured["course_type"].nunique()
    print("--- CQ3 (updated): Daily Measured CH4 Flux by Course State + Distinct Calendar Days + Peak DAT(s) ---")
    print(f"{'course':<9} {'sp_obs':>6} {'pd_obs':>6} {'sp_days':>7} {'pd_days':>7} {'sp_max':>10} {'pd_max':>10} {'sp_peak_dats':<12} {'pd_peak_dats':<12} {'max_d':>9} {'Status':>6}")
    for r in sp_cq3:
        ct = r["course_type"]
        sub = measured[measured["course_type"] == ct]
        pd_obs = len(sub)
        pd_days = sub[["year", "DAT"]].drop_duplicates().shape[0]
        pd_avg = float(sub["ch4_flux"].mean())
        pd_min = float(sub["ch4_flux"].min())
        pd_max = float(sub["ch4_flux"].max())
        pd_peak_dats = sorted({str(int(d)) for d in sub[sub["ch4_flux"] == pd_max]["DAT"]})
        sp_peak_dats = sorted({x.strip() for x in r["peak_flux_dats"].split(",") if x.strip()})
        md = max(
            abs(float(r["avg_ch4_flux"]) - pd_avg),
            abs(float(r["min_ch4_flux"]) - pd_min),
            abs(float(r["max_ch4_flux"]) - pd_max),
        )
        cq3_max_delta = max(cq3_max_delta, md)
        row_ok = (
            int(r["measured_obs_count"]) == pd_obs
            and int(r["distinct_calendar_days"]) == pd_days
            and sp_peak_dats == pd_peak_dats
            and md < 1e-6
        )
        cq3_ok = cq3_ok and row_ok
        print(
            f"{ct:<9} {int(r['measured_obs_count']):>6} {pd_obs:>6} "
            f"{int(r['distinct_calendar_days']):>7} {pd_days:>7} "
            f"{float(r['max_ch4_flux']):>10.6f} {pd_max:>10.6f} "
            f"{','.join(sp_peak_dats):<12} {','.join(pd_peak_dats):<12} {md:>9.2e} {'OK' if row_ok else 'DIFF':>6}"
        )
    sp_cq3_obs_sum = sum(int(r["measured_obs_count"]) for r in sp_cq3)
    cq3_ok = cq3_ok and sp_cq3_obs_sum == len(measured)
    print(f"CQ3 measured obs sum={sp_cq3_obs_sum} (pandas={len(measured)}, no duplicate counting) | max_delta={cq3_max_delta:.2e} -> {'PASS' if cq3_ok else 'FAIL'}\n")
    summary_rows.append(("CQ3", "cq3_daily_flux_by_water_state.rq", len(sp_cq3), int(measured["course_type"].nunique()), f"{cq3_max_delta:.2e}", "PASS" if cq3_ok else "FAIL"))
    all_ok = all_ok and cq3_ok

    # ------------------------------------------------------------------
    # CQ4 Summary (unchanged) + CQ4 Detailed (new)
    # ------------------------------------------------------------------
    _, sp_cq4 = run_q(g_full, "cq4_inferred_hot_and_heavy_rain_days.rq")
    hot_w = weather[weather["tavg"] >= 28].copy()
    rain_w = weather[weather["rain_mm"] >= 50].copy()

    pd_cq4_map = {}
    for cls_lbl, wdf in [("[INFERRED] rice:HotDay", hot_w), ("[INFERRED] rice:HeavyRainDay", rain_w)]:
        for yr, wgrp in wdf.groupby("year"):
            m_join = measured.merge(wgrp[["year", "DAT"]], on=["year", "DAT"])
            pd_cq4_map[(cls_lbl, int(yr))] = {
                "weather_days": len(wgrp),
                "obs_count": len(m_join),
                "avg_flux": float(m_join["ch4_flux"].mean()) if len(m_join) > 0 else None,
            }

    cq4_max_delta = 0.0
    cq4_ok = len(sp_cq4) == len(pd_cq4_map)
    print("--- CQ4 Summary (unchanged): Annual Inferred HotDay & HeavyRainDay Summary ---")
    for r in sp_cq4:
        k = (r["inferred_class"], int(r["year"]))
        pr = pd_cq4_map[k]
        if pr["avg_flux"] is None:
            md = 0.0
            flux_ok = r["avg_ch4_flux_on_days"] == "not sampled"
        else:
            md = abs(float(r["avg_ch4_flux_on_days"]) - pr["avg_flux"])
            flux_ok = md < 1e-6
        cq4_max_delta = max(cq4_max_delta, md)
        row_ok = (
            int(r["inferred_weather_days"]) == pr["weather_days"]
            and int(r["measured_flux_obs_on_days"]) == pr["obs_count"]
            and flux_ok
        )
        cq4_ok = cq4_ok and row_ok
        print(f"  {k[0]:<29} yr={k[1]} w_days={r['inferred_weather_days']}/{pr['weather_days']} obs={r['measured_flux_obs_on_days']}/{pr['obs_count']} delta={md:.2e} -> {'OK' if row_ok else 'DIFF'}")
    print(f"CQ4 summary -> {'PASS' if cq4_ok else 'FAIL'}\n")
    summary_rows.append(("CQ4 (summary)", "cq4_inferred_hot_and_heavy_rain_days.rq", len(sp_cq4), len(pd_cq4_map), f"{cq4_max_delta:.2e}", "PASS" if cq4_ok else "FAIL"))
    all_ok = all_ok and cq4_ok

    # CQ4 Detailed
    _, sp_cq4d = run_q(g_full, "cq4_detailed_weather_flux.rq")
    pd_cq4d_rows = []
    for cls_lbl, wdf, col_name in [
        ("[INFERRED] rice:HotDay", hot_w, "tavg"),
        ("[INFERRED] rice:HeavyRainDay", rain_w, "rain_mm"),
    ]:
        for _, wr in wdf.sort_values(["year", "DAT"]).iterrows():
            yr, dat = int(wr["year"]), int(wr["DAT"])
            m_sub = measured[(measured["year"] == yr) & (measured["DAT"] == dat)].sort_values("field_id")
            if len(m_sub) == 0:
                pd_cq4d_rows.append((cls_lbl, yr, dat, float(wr[col_name]), "Not sampled", None, "Not sampled"))
            else:
                for _, mr in m_sub.iterrows():
                    pd_cq4d_rows.append((cls_lbl, yr, dat, float(wr[col_name]), mr["field_id"], float(mr["ch4_flux"]), mr["course_type"]))

    sp_cq4d_keys = {(r["inferred_class"], int(r["year"]), int(r["dat"]), r["field_id"]): r for r in sp_cq4d}
    pd_cq4d_keys = {(x[0], x[1], x[2], x[4]): x for x in pd_cq4d_rows}
    cq4d_max_delta = 0.0
    cq4d_ok = len(sp_cq4d) == len(sp_cq4d_keys) == len(pd_cq4d_rows) and set(sp_cq4d_keys) == set(pd_cq4d_keys)
    if cq4d_ok:
        for k, sr in sp_cq4d_keys.items():
            pr = pd_cq4d_keys[k]
            d_w = abs(float(sr["weather_value"]) - pr[3])
            if pr[5] is None:
                f_ok = sr["ch4_flux"] == "Not sampled" and sr["course_type"] == "Not sampled"
                d_f = 0.0
            else:
                d_f = abs(float(sr["ch4_flux"]) - pr[5])
                f_ok = d_f < 1e-6 and sr["course_type"] == pr[6]
            cq4d_max_delta = max(cq4d_max_delta, d_w, d_f)
            if not (d_w < 1e-6 and f_ok):
                cq4d_ok = False

    sp_hot_wdays = len({(int(r["year"]), int(r["dat"])) for r in sp_cq4d if "HotDay" in r["inferred_class"]})
    sp_rain_wdays = len({(int(r["year"]), int(r["dat"])) for r in sp_cq4d if "HeavyRainDay" in r["inferred_class"]})
    sp_not_sampled = sum(1 for r in sp_cq4d if r["ch4_flux"] == "Not sampled")
    sp_obs_rows = sum(1 for r in sp_cq4d if r["ch4_flux"] != "Not sampled")
    pd_not_sampled = sum(1 for x in pd_cq4d_rows if x[5] is None)
    pd_obs_rows = sum(1 for x in pd_cq4d_rows if x[5] is not None)
    print("--- CQ4 Detailed (new): Individual HotDay & HeavyRainDay Weather Days + CH4 Flux ---")
    print(f"  Total rows:          SPARQL={len(sp_cq4d)} vs Pandas={len(pd_cq4d_rows)} (unique keys={len(sp_cq4d_keys)}, no duplicates)")
    print(f"  Distinct weather days: HotDay={sp_hot_wdays}/{len(hot_w)}, HeavyRainDay={sp_rain_wdays}/{len(rain_w)} (total={sp_hot_wdays+sp_rain_wdays}/{len(hot_w)+len(rain_w)})")
    print(f"  Measured obs rows:   SPARQL={sp_obs_rows} vs Pandas={pd_obs_rows}")
    print(f"  'Not sampled' rows:  SPARQL={sp_not_sampled} vs Pandas={pd_not_sampled}")
    print(f"  Max numeric delta:   {cq4d_max_delta:.2e} -> {'PASS' if cq4d_ok else 'FAIL'}\n")
    summary_rows.append(("CQ4 (detailed)", "cq4_detailed_weather_flux.rq", len(sp_cq4d), len(pd_cq4d_rows), f"{cq4d_max_delta:.2e}", "PASS" if cq4d_ok else "FAIL"))
    all_ok = all_ok and cq4d_ok

    # ------------------------------------------------------------------
    # CQ5 (unchanged): All NegativeFluxObservation instances
    # ------------------------------------------------------------------
    _, sp_cq5 = run_q(g_full, "cq5_inferred_negative_flux.rq")
    pd_cq5 = measured[measured["ch4_flux"] < 0].copy()
    sp_cq5_map = {(r["field_id"], int(r["dat"])): r for r in sp_cq5}
    pd_cq5_map = {(r["field_id"], int(r["DAT"])): r for _, r in pd_cq5.iterrows()}
    cq5_max_delta = 0.0
    cq5_ok = len(sp_cq5) == len(sp_cq5_map) == len(pd_cq5) and set(sp_cq5_map) == set(pd_cq5_map)
    if cq5_ok:
        for k, sr in sp_cq5_map.items():
            pr = pd_cq5_map[k]
            d = abs(float(sr["ch4_flux"]) - float(pr["ch4_flux"]))
            cq5_max_delta = max(cq5_max_delta, d)
            if not (d < 1e-9 and int(sr["year"]) == int(pr["year"]) and sr["course_type"] == pr["course_type"] and sr["water_management"] == pr["water_management"]):
                cq5_ok = False
    print("--- CQ5 (unchanged): Inferred NegativeFluxObservation (ch4_flux < 0) ---")
    print(f"  Rows: SPARQL={len(sp_cq5)} vs Pandas={len(pd_cq5)} | max_delta={cq5_max_delta:.2e} -> {'PASS' if cq5_ok else 'FAIL'}\n")
    summary_rows.append(("CQ5", "cq5_inferred_negative_flux.rq", len(sp_cq5), len(pd_cq5), f"{cq5_max_delta:.2e}", "PASS" if cq5_ok else "FAIL"))
    all_ok = all_ok and cq5_ok

    # ------------------------------------------------------------------
    # CQ6 (unchanged): All WaterLabelMismatchPlot instances
    # ------------------------------------------------------------------
    _, sp_cq6 = run_q(g_full, "cq6_inferred_water_label_mismatch.rq")
    pd_cq6_map = {}
    for _, mr in meta.iterrows():
        fid = mr["field_id"]
        sub = cdf[cdf["field_id"] == fid]
        vc = sub["course_type"].value_counts().to_dict()
        expects_awd = "+awd" in mr["water_management"]
        has_awd = vc.get("awd", 0) > 0
        if expects_awd != has_awd:
            pd_cq6_map[fid] = {
                "year": int(mr["year"]),
                "wm": mr["water_management"],
                "flooding": vc.get("flooding", 0),
                "drainage": vc.get("drainage", 0),
                "awd": vc.get("awd", 0),
            }
    sp_cq6_map = {r["field_id"]: r for r in sp_cq6}
    cq6_ok = len(sp_cq6) == len(sp_cq6_map) == len(pd_cq6_map) and set(sp_cq6_map) == set(pd_cq6_map)
    if cq6_ok:
        for fid, sr in sp_cq6_map.items():
            pr = pd_cq6_map[fid]
            if not (
                int(sr["year"]) == pr["year"]
                and sr["excel_water_management"] == pr["wm"]
                and int(sr["csv_flooding_days"]) == pr["flooding"]
                and int(sr["csv_drainage_days"]) == pr["drainage"]
                and int(sr["csv_awd_days"]) == pr["awd"]
            ):
                cq6_ok = False
    print("--- CQ6 (unchanged): Inferred WaterLabelMismatchPlot Audit ---")
    print(f"  Rows: SPARQL={len(sp_cq6)} vs Pandas={len(pd_cq6_map)} | exact day-count match -> {'PASS' if cq6_ok else 'FAIL'}\n")
    summary_rows.append(("CQ6", "cq6_inferred_water_label_mismatch.rq", len(sp_cq6), len(pd_cq6_map), "0.00e+00", "PASS" if cq6_ok else "FAIL"))
    all_ok = all_ok and cq6_ok

    # ------------------------------------------------------------------
    # CQ7 Summary (unchanged) + CQ7 Per Plot (new)
    # ------------------------------------------------------------------
    _, sp_cq7 = run_q(g_full, "cq7_provenance_and_sites.rq")
    pd_cq7 = (
        meta.groupby(["year", "exp_code", "reference", "director", "LAT", "LON"])
        .size()
        .reset_index(name="plot_count")
        .sort_values(["year", "exp_code"])
    )
    pd_cq7_map = {(int(r["year"]), r["exp_code"]): r for _, r in pd_cq7.iterrows()}
    cq7_max_delta = 0.0
    cq7_ok = len(sp_cq7) == len(pd_cq7)
    print("--- CQ7 Summary (unchanged): Provenance & Sites Grouped by Experiment ---")
    for r in sp_cq7:
        k = (int(r["year"]), r["exp_code"])
        pr = pd_cq7_map[k]
        md = max(abs(float(r["lat"]) - float(pr["LAT"])), abs(float(r["lon"]) - float(pr["LON"])))
        cq7_max_delta = max(cq7_max_delta, md)
        row_ok = (
            r["study_label"] == pr["reference"]
            and r["director_label"] == pr["director"]
            and int(r["plot_count"]) == int(pr["plot_count"])
            and md < 1e-6
        )
        cq7_ok = cq7_ok and row_ok
        print(f"  year={k[0]} exp={k[1]} study={r['study_label']:<16} plots={r['plot_count']}/{pr['plot_count']} max_delta={md:.2e} -> {'OK' if row_ok else 'DIFF'}")
    print(f"CQ7 summary -> {'PASS' if cq7_ok else 'FAIL'}\n")
    summary_rows.append(("CQ7 (summary)", "cq7_provenance_and_sites.rq", len(sp_cq7), len(pd_cq7), f"{cq7_max_delta:.2e}", "PASS" if cq7_ok else "FAIL"))
    all_ok = all_ok and cq7_ok

    # CQ7 Per Plot
    _, sp_cq7p = run_q(g_full, "cq7_per_plot_provenance.rq")
    sp_cq7p_map = {r["field_id"]: r for r in sp_cq7p}
    pd_cq7p_map = {r["field_id"]: r for _, r in meta.iterrows()}
    cq7p_max_delta = 0.0
    cq7p_ok = len(sp_cq7p) == len(sp_cq7p_map) == len(meta) and set(sp_cq7p_map) == set(pd_cq7p_map)
    if cq7p_ok:
        for fid, sr in sp_cq7p_map.items():
            pr = pd_cq7p_map[fid]
            md = max(abs(float(sr["lat"]) - float(pr["LAT"])), abs(float(sr["lon"]) - float(pr["LON"])))
            cq7p_max_delta = max(cq7p_max_delta, md)
            if not (
                int(sr["year"]) == int(pr["year"])
                and sr["exp_code"] == pr["exp_code"]
                and sr["study_label"] == pr["reference"]
                and sr["director_label"] == pr["director"]
                and md < 1e-6
            ):
                cq7p_ok = False
    print("--- CQ7 Per Plot (new): Plot-Level Provenance (All 60 Plots Represented Exactly Once) ---")
    print(f"  Rows: SPARQL={len(sp_cq7p)} (unique field_ids={len(sp_cq7p_map)}) vs Pandas={len(meta)} | max_delta={cq7p_max_delta:.2e} -> {'PASS' if cq7p_ok else 'FAIL'}\n")
    summary_rows.append(("CQ7 (per plot)", "cq7_per_plot_provenance.rq", len(sp_cq7p), len(meta), f"{cq7p_max_delta:.2e}", "PASS" if cq7p_ok else "FAIL"))
    all_ok = all_ok and cq7p_ok

    # ------------------------------------------------------------------
    # CQ8 Summary (unchanged) + CQ8 Per Plot (new)
    # ------------------------------------------------------------------
    _, sp_cq8 = run_q(g_full, "cq8_inferred_sampling_coverage.rq")
    pd_cq8_map = {}
    for (yr, exp), pgrp in meta.groupby(["year", "exp_code"]):
        cgrp = cdf[(cdf["year"] == yr) & (cdf["exp_code"] == exp)]
        pd_cq8_map[(int(yr), exp)] = {
            "total_plots": len(pgrp),
            "awd_plots": int(pgrp["water_management"].str.contains(r"\+awd", regex=True).sum()),
            "total_fd": len(cgrp),
            "measured_fd": int(cgrp["ch4_flux"].notna().sum()),
            "awd_fd": int((cgrp["course_type"] == "awd").sum()),
        }
    cq8_ok = len(sp_cq8) == len(pd_cq8_map)
    print("--- CQ8 Summary (unchanged): Experiment-Level Sampling Coverage ---")
    for r in sp_cq8:
        k = (int(r["year"]), r["exp_code"])
        pr = pd_cq8_map[k]
        row_ok = (
            int(r["total_plots"]) == pr["total_plots"]
            and int(r["inferred_awd_managed_plots"]) == pr["awd_plots"]
            and int(r["total_field_days"]) == pr["total_fd"]
            and int(r["inferred_measured_days"]) == pr["measured_fd"]
            and int(r["inferred_awd_days"]) == pr["awd_fd"]
        )
        cq8_ok = cq8_ok and row_ok
        print(f"  year={k[0]} exp={k[1]} fd={r['total_field_days']}/{pr['total_fd']} meas={r['inferred_measured_days']}/{pr['measured_fd']} awd={r['inferred_awd_days']}/{pr['awd_fd']} -> {'OK' if row_ok else 'DIFF'}")
    print(f"CQ8 summary -> {'PASS' if cq8_ok else 'FAIL'}\n")
    summary_rows.append(("CQ8 (summary)", "cq8_inferred_sampling_coverage.rq", len(sp_cq8), len(pd_cq8_map), "0.00e+00", "PASS" if cq8_ok else "FAIL"))
    all_ok = all_ok and cq8_ok

    # CQ8 Per Plot
    _, sp_cq8p = run_q(g_full, "cq8_per_plot_sampling_coverage.rq")
    sp_cq8p_map = {r["field_id"]: r for r in sp_cq8p}
    pd_cq8p_map = {}
    for _, mr in meta.iterrows():
        fid = mr["field_id"]
        sub = cdf[cdf["field_id"] == fid]
        tot = len(sub)
        meas = int(sub["ch4_flux"].notna().sum())
        pd_cq8p_map[fid] = {
            "year": int(mr["year"]),
            "exp_code": mr["exp_code"],
            "wm": mr["water_management"],
            "total": tot,
            "measured": meas,
            "unmeasured": tot - meas,
            "awd": int((sub["course_type"] == "awd").sum()),
        }
    cq8p_ok = len(sp_cq8p) == len(sp_cq8p_map) == len(meta) and set(sp_cq8p_map) == set(pd_cq8p_map)
    additivity_ok = True
    for fid, sr in sp_cq8p_map.items():
        pr = pd_cq8p_map[fid]
        t_sp, m_sp, u_sp, a_sp = (
            int(sr["total_field_days"]),
            int(sr["measured_field_days"]),
            int(sr["unmeasured_field_days"]),
            int(sr["awd_field_days"]),
        )
        if m_sp + u_sp != t_sp:
            additivity_ok = False
        if not (
            int(sr["year"]) == pr["year"]
            and sr["exp_code"] == pr["exp_code"]
            and sr["water_management"] == pr["wm"]
            and t_sp == pr["total"]
            and m_sp == pr["measured"]
            and u_sp == pr["unmeasured"]
            and a_sp == pr["awd"]
        ):
            cq8p_ok = False

    sp_tot_fd = sum(int(r["total_field_days"]) for r in sp_cq8p)
    sp_tot_meas = sum(int(r["measured_field_days"]) for r in sp_cq8p)
    sp_tot_unmeas = sum(int(r["unmeasured_field_days"]) for r in sp_cq8p)
    pd_tot_fd = len(cdf)
    pd_tot_meas = len(measured)
    pd_tot_unmeas = pd_tot_fd - pd_tot_meas
    # Sanity check against known dataset totals (computed dynamically from pandas, cross-checked against 8391/1422/6969)
    cq8p_ok = (
        cq8p_ok
        and additivity_ok
        and sp_tot_fd == pd_tot_fd == 8391
        and sp_tot_meas == pd_tot_meas == 1422
        and sp_tot_unmeas == pd_tot_unmeas == 6969
    )
    print("--- CQ8 Per Plot (new): Per-Plot Measured vs. Unmeasured Field-Days (All 60 Plots) ---")
    print(f"  Rows: SPARQL={len(sp_cq8p)} (unique plots={len(sp_cq8p_map)}) vs Pandas={len(meta)}")
    print(f"  Sum total_field_days:      SPARQL={sp_tot_fd:,} vs Pandas={pd_tot_fd:,}")
    print(f"  Sum measured_field_days:   SPARQL={sp_tot_meas:,} vs Pandas={pd_tot_meas:,}")
    print(f"  Sum unmeasured_field_days: SPARQL={sp_tot_unmeas:,} vs Pandas={pd_tot_unmeas:,}")
    print(f"  Per-plot measured + unmeasured == total (all 60 plots): {additivity_ok}")
    print(f"CQ8 per plot -> {'PASS' if cq8p_ok else 'FAIL'}\n")
    summary_rows.append(("CQ8 (per plot)", "cq8_per_plot_sampling_coverage.rq", len(sp_cq8p), len(meta), "0.00e+00", "PASS" if cq8p_ok else "FAIL"))
    all_ok = all_ok and cq8p_ok

    # ------------------------------------------------------------------
    # Verify the 7 inferred counts are completely unchanged (61, 15, 31, 1422, 477, 18, 6)
    # ------------------------------------------------------------------
    pd_inferred = {
        "HotDay": len(hot_w),
        "HeavyRainDay": len(rain_w),
        "NegativeFluxObservation": len(pd_cq5),
        "MeasuredFieldDay": len(measured),
        "AWDFieldDay": int((cdf["course_type"] == "awd").sum()),
        "AWDManagedPlot": int(meta["water_management"].str.contains(r"\+awd", regex=True).sum()),
        "WaterLabelMismatchPlot": len(pd_cq6_map),
    }
    print("--- 7 Inferred Class Counts Stability Check (RDF inferred.ttl vs Pandas) ---")
    for cls_name, pd_val in pd_inferred.items():
        rdf_val = len(list(g_inf.subjects(RDF.type, RICE[cls_name])))
        ok = rdf_val == pd_val
        all_ok = all_ok and ok
        print(f"  rice:{cls_name:<24} RDF={rdf_val:>5}  Pandas={pd_val:>5}  -> {'OK' if ok else 'DIFF'}")

    print("\n=== SIDE-BY-SIDE SUMMARY TABLE (ALL 8 CQs / 11 QUERIES) ===")
    print(f"{'CQ':<16} {'Query File':<42} {'SPARQL Rows':>11} {'Pandas Rows':>11} {'Max Delta':>11} {'Status':>8}")
    print("-" * 105)
    for cq, qf, sr, pr, md, st in summary_rows:
        print(f"{cq:<16} {qf:<42} {sr:>11} {pr:>11} {md:>11} {st:>8}")
    print("-" * 105)
    print(f"OVERALL CQ1–CQ8 INDEPENDENT VERIFICATION: {'ALL 11 QUERIES PASSED' if all_ok else 'FAILED'}")

    if not all_ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
