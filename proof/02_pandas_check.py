"""
proof/02_pandas_check.py
Independent pandas verification on original Excel/CSV files (no RDF)
compared against HermiT inferred counts.
"""

from pathlib import Path
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
OUT_PATH = Path(__file__).resolve().parent / "output" / "02_pandas_check.txt"


def main() -> None:
    meta = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")

    all_rows = []
    mismatch_plots = 0

    for _, row in meta.iterrows():
        field_id = str(row["field_id"]).strip()
        year = int(row["year"])
        wm = str(row["water_management"]).strip()

        df = pd.read_csv(CSV_DIR / f"{field_id}.csv")
        df["field_id"] = field_id
        df["year"] = year
        all_rows.append(df)

        expects_awd = "+awd" in wm
        has_awd = (df["course_type"].astype(str).str.strip() == "awd").any()
        if expects_awd != has_awd:
            mismatch_plots += 1

    combined = pd.concat(all_rows, ignore_index=True)

    # Unique site-year-day weather records (one per year and DAT)
    weather = combined.drop_duplicates(subset=["year", "DAT"])

    pandas_counts = {
        "HotDay (tavg >= 28)": int((weather["tavg"] >= 28).sum()),
        "HeavyRainDay (rain_mm >= 50)": int((weather["rain_mm"] >= 50).sum()),
        "NegativeFlux (ch4_flux < 0)": int((combined["ch4_flux"] < 0).sum()),
        "MeasuredFieldDay (ch4_flux not blank)": int(combined["ch4_flux"].notna().sum()),
        "AWDFieldDay (course_type == awd)": int((combined["course_type"].astype(str).str.strip() == "awd").sum()),
        "AWDManagedPlot (water_management contains +awd)": int(
            meta["water_management"].astype(str).str.contains(r"\+awd", regex=True).sum()
        ),
        "WaterLabelMismatchPlot (label vs CSV awd)": int(mismatch_plots),
    }

    hermit_counts = {
        "HotDay (tavg >= 28)": 61,
        "HeavyRainDay (rain_mm >= 50)": 15,
        "NegativeFlux (ch4_flux < 0)": 31,
        "MeasuredFieldDay (ch4_flux not blank)": 1422,
        "AWDFieldDay (course_type == awd)": 477,
        "AWDManagedPlot (water_management contains +awd)": 18,
        "WaterLabelMismatchPlot (label vs CSV awd)": 6,
    }

    lines = []
    lines.append("proof/02_pandas_check.py — Independent Pandas Check vs HermiT")
    lines.append(f"Unique site-year-day weather rows: {len(weather)}")
    lines.append(f"Total field-day CSV rows:          {len(combined)}")
    lines.append(f"Total Excel plots:                 {len(meta)}")
    lines.append("")
    lines.append(f"{'Class / Check':<48} {'Pandas':>8} {'HermiT':>8} {'Status':>10}")
    lines.append("-" * 78)

    for label, p_val in pandas_counts.items():
        h_val = hermit_counts[label]
        status = "OK" if p_val == h_val else "DIFFERENT"
        lines.append(f"{label:<48} {p_val:>8} {h_val:>8} {status:>10}")

    output_text = "\n".join(lines) + "\n"
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(output_text, encoding="utf-8")
    print(output_text, end="")


if __name__ == "__main__":
    main()
