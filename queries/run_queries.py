"""
Phase 3: Run all curated SPARQL 1.1 queries (CQ1–CQ8) on
ontology/rice_ch4.ttl + output/data.ttl + output/inferred.ttl,
clearly labelling INFERRED results, cross-checking key aggregates
against independent pandas calculations, and saving output/sparql_results.txt.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import rdflib

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
INFERRED_PATH = PROJECT_ROOT / "output" / "inferred.ttl"
QUERIES_DIR = PROJECT_ROOT / "queries"
EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
OUT_TXT_PATH = PROJECT_ROOT / "output" / "sparql_results.txt"

QUERY_SPECS = [
    ("cq1_water_management_summary.rq", "CQ1: Seasonal CH4 & Grain Yield by Year and Water Management"),
    ("cq2_year_variety_comparison.rq", "CQ2: Year & Rice Variety Comparison"),
    ("cq3_daily_flux_by_water_state.rq", "CQ3: Daily Measured CH4 Flux by Water Course State"),
    ("cq4_inferred_hot_and_heavy_rain_days.rq", "CQ4 [INFERRED]: HotDay (tavg>=28) & HeavyRainDay (rain>=50) Summary"),
    ("cq5_inferred_negative_flux.rq", "CQ5 [INFERRED]: All 31 NegativeFluxObservation Instances (ch4_flux<0)"),
    ("cq6_inferred_water_label_mismatch.rq", "CQ6 [INFERRED]: All 6 WaterLabelMismatchPlot Instances"),
    ("cq7_provenance_and_sites.rq", "CQ7 [INFERRED PROV-O]: Study Provenance, Director, Sites & Experiments"),
    ("cq8_inferred_sampling_coverage.rq", "CQ8 [INFERRED]: MeasuredFieldDay, AWDFieldDay & AWDManagedPlot Coverage"),
]


def fmt_val(v) -> str:
    if v is None:
        return ""
    s = str(v)
    try:
        if "." in s and not s.startswith("http") and not s.startswith("["):
            f = float(s)
            return f"{f:.4f}"
    except ValueError:
        pass
    return s


def format_table(cols: list[str], rows: list[list[str]], max_col_width: int = 44) -> str:
    clipped = [[c[:max_col_width] + ("..." if len(c) > max_col_width else "") for c in r] for r in rows]
    widths = [max([len(col)] + [len(r[i]) for r in clipped]) for i, col in enumerate(cols)]
    header = "  ".join(col.ljust(widths[i]) for i, col in enumerate(cols))
    sep = "  ".join("-" * widths[i] for i in range(len(cols)))
    body = ["  ".join(r[i].ljust(widths[i]) for i in range(len(cols))) for r in clipped]
    return "\n".join([header, sep] + body)


def run_pandas_crosscheck(results_by_file: dict[str, tuple[list[str], list[dict[str, str]]]]) -> list[str]:
    meta = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")
    all_csv = []
    for _, row in meta.iterrows():
        fid = str(row["field_id"]).strip()
        df = pd.read_csv(CSV_DIR / f"{fid}.csv")
        df["field_id"] = fid
        df["year"] = int(row["year"])
        all_csv.append(df)
    cdf = pd.concat(all_csv, ignore_index=True)
    weather = cdf.drop_duplicates(subset=["year", "DAT"])

    checks = []

    # 1. CQ2 check: avg seasonal_ch4 & grain_yield per year
    cq2_rows = results_by_file["cq2_year_variety_comparison.rq"][1]
    for r in cq2_rows:
        y = int(r["year"])
        sub = meta[meta["year"] == y]
        diff_ch4 = abs(float(r["avg_seasonal_ch4"]) - float(sub["seasonal_ch4"].mean()))
        diff_yld = abs(float(r["avg_grain_yield"]) - float(sub["grain_yield"].mean()))
        ok = diff_ch4 < 1e-6 and diff_yld < 1e-6 and int(r["plot_count"]) == len(sub)
        checks.append(
            f"CQ2 year={y}: plots={r['plot_count']}/{len(sub)}, "
            f"|delta avg_ch4|={diff_ch4:.2e}, |delta avg_yield|={diff_yld:.2e} -> {'OK' if ok else 'DIFF'}"
        )

    # 2. CQ3 check: avg ch4_flux per course_type
    cq3_rows = results_by_file["cq3_daily_flux_by_water_state.rq"][1]
    measured = cdf[cdf["ch4_flux"].notna()]
    for r in cq3_rows:
        ct = r["course_type"]
        sub = measured[measured["course_type"] == ct]
        diff_flux = abs(float(r["avg_ch4_flux"]) - float(sub["ch4_flux"].mean()))
        ok = diff_flux < 1e-6 and int(r["measured_obs_count"]) == len(sub)
        checks.append(
            f"CQ3 course_type={ct:<8}: count={r['measured_obs_count']}/{len(sub)}, "
            f"|delta avg_flux|={diff_flux:.2e} -> {'OK' if ok else 'DIFF'}"
        )

    # 3. CQ4 check: inferred HotDay & HeavyRainDay totals
    cq4_rows = results_by_file["cq4_inferred_hot_and_heavy_rain_days.rq"][1]
    hot_sp = sum(int(r["inferred_weather_days"]) for r in cq4_rows if "HotDay" in r["inferred_class"])
    rain_sp = sum(int(r["inferred_weather_days"]) for r in cq4_rows if "HeavyRainDay" in r["inferred_class"])
    hot_pd = int((weather["tavg"] >= 28).sum())
    rain_pd = int((weather["rain_mm"] >= 50).sum())
    checks.append(f"CQ4 [INFERRED] HotDay total:       SPARQL={hot_sp}, pandas={hot_pd} -> {'OK' if hot_sp == hot_pd else 'DIFF'}")
    checks.append(f"CQ4 [INFERRED] HeavyRainDay total: SPARQL={rain_sp}, pandas={rain_pd} -> {'OK' if rain_sp == rain_pd else 'DIFF'}")

    # 4. CQ5 check: inferred NegativeFluxObservation count
    cq5_rows = results_by_file["cq5_inferred_negative_flux.rq"][1]
    neg_pd = int((cdf["ch4_flux"] < 0).sum())
    checks.append(f"CQ5 [INFERRED] NegativeFlux count: SPARQL={len(cq5_rows)}, pandas={neg_pd} -> {'OK' if len(cq5_rows) == neg_pd else 'DIFF'}")

    # 5. CQ6 check: inferred WaterLabelMismatchPlot count
    cq6_rows = results_by_file["cq6_inferred_water_label_mismatch.rq"][1]
    checks.append(f"CQ6 [INFERRED] MismatchPlot count: SPARQL={len(cq6_rows)}, expected=6 -> {'OK' if len(cq6_rows) == 6 else 'DIFF'}")

    # 6. CQ8 check: inferred MeasuredFieldDay, AWDFieldDay, AWDManagedPlot totals
    cq8_rows = results_by_file["cq8_inferred_sampling_coverage.rq"][1]
    mfd_sp = sum(int(r["inferred_measured_days"]) for r in cq8_rows)
    awdfd_sp = sum(int(r["inferred_awd_days"]) for r in cq8_rows)
    awdp_sp = sum(int(r["inferred_awd_managed_plots"]) for r in cq8_rows)
    checks.append(
        f"CQ8 [INFERRED] Totals: MeasuredFieldDay={mfd_sp}/{len(measured)}, "
        f"AWDFieldDay={awdfd_sp}/{int((cdf['course_type']=='awd').sum())}, "
        f"AWDManagedPlot={awdp_sp}/18 -> "
        f"{'OK' if (mfd_sp == len(measured) and awdfd_sp == 477 and awdp_sp == 18) else 'DIFF'}"
    )

    return checks


def main() -> None:
    g = rdflib.Graph()
    g.parse(str(ONTOLOGY_PATH), format="turtle")
    g.parse(str(DATA_PATH), format="turtle")
    g.parse(str(INFERRED_PATH), format="turtle")

    lines = []
    lines.append("=== Phase 3 SPARQL 1.1 Query Suite Results ===")
    lines.append(f"Loaded graph (ontology + data + inferred): {len(g):,} triples")
    lines.append("")

    results_by_file: dict[str, tuple[list[str], list[dict[str, str]]]] = {}

    for fname, title in QUERY_SPECS:
        qtext = (QUERIES_DIR / fname).read_text(encoding="utf-8")
        res = g.query(qtext)
        cols = [str(v) for v in res.vars]
        raw_rows = []
        dict_rows = []
        for row in res:
            raw_vals = [str(row[i]) if row[i] is not None else "" for i in range(len(cols))]
            dict_rows.append(dict(zip(cols, raw_vals)))
            raw_rows.append([fmt_val(row[i]) for i in range(len(cols))])

        results_by_file[fname] = (cols, dict_rows)
        lines.append(f"--- {title} ({fname}) — {len(raw_rows)} rows ---")
        if raw_rows:
            display_rows = raw_rows if len(raw_rows) <= 15 else raw_rows[:10] + [["..."] * len(cols)] + raw_rows[-3:]
            lines.append(format_table(cols, display_rows))
        else:
            lines.append("(0 rows)")
        lines.append("")

    lines.append("=== SPARQL vs Independent Pandas Cross-Check ===")
    for chk in run_pandas_crosscheck(results_by_file):
        lines.append("  " + chk)

    output_text = "\n".join(lines) + "\n"
    OUT_TXT_PATH.write_text(output_text, encoding="utf-8")
    print(output_text, end="")


if __name__ == "__main__":
    main()
