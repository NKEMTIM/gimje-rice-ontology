"""
proof/03_roundtrip.py
Load output/data.ttl with rdflib.Graph(), sample 50 FieldDayRecords and
30 MethaneFluxObservations (random seed 42), and verify exact round-trip
equality against original CSV files (tavg, rain_mm, course_type, ch4_flux).
"""

import csv
import random
from decimal import Decimal
from pathlib import Path
import rdflib

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_TTL_PATH = PROJECT_ROOT / "output" / "data.ttl"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
OUT_PATH = Path(__file__).resolve().parent / "output" / "03_roundtrip.txt"

RICE = rdflib.Namespace("http://example.org/gimje-rice-ch4/ontology#")
RDF = rdflib.RDF

COURSE_URI_TO_STR = {
    RICE.CourseState_Flooding: "flooding",
    RICE.CourseState_Drainage: "drainage",
    RICE.CourseState_AWD: "awd",
}


def load_csv_lookup(csv_dir: Path) -> dict[tuple[str, int], dict[str, str]]:
    lookup: dict[tuple[str, int], dict[str, str]] = {}
    for csv_path in sorted(csv_dir.glob("*.csv")):
        field_id = csv_path.stem
        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                dat = int(row["DAT"].strip())
                lookup[(field_id, dat)] = {
                    "tavg": row["tavg"].strip(),
                    "rain_mm": row["rain_mm"].strip(),
                    "course_type": row["course_type"].strip(),
                    "ch4_flux": row["ch4_flux"].strip(),
                }
    return lookup


def compare_decimal(rdf_val, csv_str: str) -> bool:
    if rdf_val is None and csv_str == "":
        return True
    if rdf_val is None or csv_str == "":
        return False
    return Decimal(str(rdf_val)) == Decimal(csv_str)


def main() -> None:
    g = rdflib.Graph()
    g.parse(str(DATA_TTL_PATH), format="turtle")

    csv_lookup = load_csv_lookup(CSV_DIR)

    field_days = sorted(g.subjects(RDF.type, RICE.FieldDayRecord), key=str)
    flux_obs = sorted(g.subjects(RDF.type, RICE.MethaneFluxObservation), key=str)

    rng = random.Random(42)
    sampled_field_days = rng.sample(field_days, 50)
    sampled_flux_obs = rng.sample(flux_obs, 30)

    lines = []
    lines.append("proof/03_roundtrip.py — RDF Round-Trip Verification (seed=42)")
    lines.append(f"Loaded triples from data.ttl: {len(g)}")
    lines.append(f"Total FieldDayRecords in RDF:         {len(field_days)} (sampled 50)")
    lines.append(f"Total MethaneFluxObservations in RDF: {len(flux_obs)} (sampled 30)")
    lines.append("")

    fd_matches = 0
    fd_mismatches = []

    for fd in sampled_field_days:
        plot = g.value(fd, RICE.forPlot)
        field_id = str(g.value(plot, RICE.hasFieldId))
        dat = int(g.value(fd, RICE.hasDAT))
        weather = g.value(fd, RICE.hasDailyWeather)
        rdf_tavg = g.value(weather, RICE.hasAverageTemperature)
        rdf_rain = g.value(weather, RICE.hasRainfall)
        rdf_course = COURSE_URI_TO_STR.get(g.value(fd, RICE.hasWaterCourseState), str(g.value(fd, RICE.hasWaterCourseState)))
        obs = g.value(fd, RICE.hasFieldDayFluxObservation)
        rdf_flux = g.value(obs, RICE.hasMethaneFlux) if obs is not None else None

        orig = csv_lookup.get((field_id, dat))
        if orig is None:
            fd_mismatches.append(f"[FieldDay] {fd}: ({field_id}, DAT={dat}) NOT FOUND in CSV")
            continue

        diffs = []
        if not compare_decimal(rdf_tavg, orig["tavg"]):
            diffs.append(f"tavg RDF={rdf_tavg} vs CSV={orig['tavg']}")
        if not compare_decimal(rdf_rain, orig["rain_mm"]):
            diffs.append(f"rain_mm RDF={rdf_rain} vs CSV={orig['rain_mm']}")
        if rdf_course != orig["course_type"]:
            diffs.append(f"course_type RDF={rdf_course} vs CSV={orig['course_type']}")
        if not compare_decimal(rdf_flux, orig["ch4_flux"]):
            diffs.append(f"ch4_flux RDF={rdf_flux} vs CSV={orig['ch4_flux']!r}")

        if diffs:
            fd_mismatches.append(f"[FieldDay] {field_id} DAT={dat}: " + "; ".join(diffs))
        else:
            fd_matches += 1

    obs_matches = 0
    obs_mismatches = []

    for obs in sampled_flux_obs:
        plot = g.value(obs, RICE.observedPlot)
        field_id = str(g.value(plot, RICE.hasFieldId))
        dat = int(g.value(obs, RICE.hasDAT))
        rdf_flux = g.value(obs, RICE.hasMethaneFlux)
        fd = g.value(obs, RICE.recordedOnFieldDay)
        weather = g.value(fd, RICE.hasDailyWeather)
        rdf_tavg = g.value(weather, RICE.hasAverageTemperature)
        rdf_rain = g.value(weather, RICE.hasRainfall)
        rdf_course = COURSE_URI_TO_STR.get(g.value(fd, RICE.hasWaterCourseState), str(g.value(fd, RICE.hasWaterCourseState)))

        orig = csv_lookup.get((field_id, dat))
        if orig is None:
            obs_mismatches.append(f"[FluxObs] {obs}: ({field_id}, DAT={dat}) NOT FOUND in CSV")
            continue

        diffs = []
        if not compare_decimal(rdf_tavg, orig["tavg"]):
            diffs.append(f"tavg RDF={rdf_tavg} vs CSV={orig['tavg']}")
        if not compare_decimal(rdf_rain, orig["rain_mm"]):
            diffs.append(f"rain_mm RDF={rdf_rain} vs CSV={orig['rain_mm']}")
        if rdf_course != orig["course_type"]:
            diffs.append(f"course_type RDF={rdf_course} vs CSV={orig['course_type']}")
        if not compare_decimal(rdf_flux, orig["ch4_flux"]):
            diffs.append(f"ch4_flux RDF={rdf_flux} vs CSV={orig['ch4_flux']!r}")

        if diffs:
            obs_mismatches.append(f"[FluxObs] {field_id} DAT={dat}: " + "; ".join(diffs))
        else:
            obs_matches += 1

    lines.append("Mismatches:")
    all_mismatches = fd_mismatches + obs_mismatches
    if not all_mismatches:
        lines.append("  None (0 mismatches)")
    else:
        for m in all_mismatches:
            lines.append(f"  {m}")

    lines.append("")
    lines.append("Summary:")
    lines.append(f"  FieldDayRecord matches:        {fd_matches} / 50")
    lines.append(f"  MethaneFluxObservation matches:{obs_matches} / 30")
    lines.append(f"  Total matches:                 {fd_matches + obs_matches} / 80")
    lines.append(f"  Total mismatches:              {len(all_mismatches)}")

    output_text = "\n".join(lines) + "\n"
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(output_text, encoding="utf-8")
    print(output_text, end="")


if __name__ == "__main__":
    main()
