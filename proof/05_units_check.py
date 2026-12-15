"""
proof/05_units_check.py
For each of the 60 plots, integrate daily ch4_flux over the season using the
trapezoid rule on measured DAT days only. Print per plot:
- integral in g m^-2
- integral converted to kg ha^-1 (x10)
- seasonal_ch4 from Excel
- ratio (seasonal_ch4 / integral_g_m2)
- ratio (seasonal_ch4 / integral_kg_ha)
Then print median, min, and max of each ratio.
"""

from pathlib import Path
import statistics
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
OUT_PATH = Path(__file__).resolve().parent / "output" / "05_units_check.txt"


def trapezoid_integral(xs: list[float], ys: list[float]) -> float:
    total = 0.0
    for i in range(len(xs) - 1):
        total += 0.5 * (ys[i] + ys[i + 1]) * (xs[i + 1] - xs[i])
    return total


def main() -> None:
    meta = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")

    lines = []
    lines.append("proof/05_units_check.py — Trapezoid Integration vs Excel seasonal_ch4 (60 plots)")
    lines.append("")
    header = (
        f"{'field_id':<14} {'int_g_m2':>12} {'int_kg_ha':>12} "
        f"{'seasonal_ch4':>14} {'ratio_g_m2':>12} {'ratio_kg_ha':>12}"
    )
    lines.append(header)
    lines.append("-" * len(header))

    ratios_g_m2 = []
    ratios_kg_ha = []

    for _, row in meta.iterrows():
        field_id = str(row["field_id"]).strip()
        seasonal_ch4 = float(row["seasonal_ch4"])

        df = pd.read_csv(CSV_DIR / f"{field_id}.csv")
        measured = df[df["ch4_flux"].notna()].sort_values("DAT")

        xs = measured["DAT"].astype(float).tolist()
        ys = measured["ch4_flux"].astype(float).tolist()

        int_g_m2 = trapezoid_integral(xs, ys)
        int_kg_ha = int_g_m2 * 10.0
        ratio_g_m2 = seasonal_ch4 / int_g_m2
        ratio_kg_ha = seasonal_ch4 / int_kg_ha

        ratios_g_m2.append(ratio_g_m2)
        ratios_kg_ha.append(ratio_kg_ha)

        lines.append(
            f"{field_id:<14} {int_g_m2:>12.6f} {int_kg_ha:>12.6f} "
            f"{seasonal_ch4:>14.6f} {ratio_g_m2:>12.6f} {ratio_kg_ha:>12.6f}"
        )

    lines.append("-" * len(header))
    lines.append("")
    lines.append("Ratio Summary (seasonal_ch4 / integral_g_m2):")
    lines.append(f"  median: {statistics.median(ratios_g_m2):.6f}")
    lines.append(f"  min:    {min(ratios_g_m2):.6f}")
    lines.append(f"  max:    {max(ratios_g_m2):.6f}")
    lines.append("")
    lines.append("Ratio Summary (seasonal_ch4 / integral_kg_ha):")
    lines.append(f"  median: {statistics.median(ratios_kg_ha):.6f}")
    lines.append(f"  min:    {min(ratios_kg_ha):.6f}")
    lines.append(f"  max:    {max(ratios_kg_ha):.6f}")

    output_text = "\n".join(lines) + "\n"
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(output_text, encoding="utf-8")
    print(output_text, end="")


if __name__ == "__main__":
    main()
