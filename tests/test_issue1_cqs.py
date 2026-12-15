"""
Issue 1 regression tests:
- CQ1 AVG/MIN/MAX grain yield (no duplicate columns, no duplicate counting)
- CQ3 measured-vs-distinct-calendar-day counts + multi-DAT peak tie handling (synthetic & real)
- CQ4 detailed "Not sampled" rows & separate weather-days vs. observations counts
- CQ7 per-plot 60 unique plots
- CQ8 per-plot totals (computed dynamically from CSVs) & per-plot measured + unmeasured = total
- /sparql HTML display truncation, new presets, and full CSV download (GET & POST + write guard)
"""

from __future__ import annotations

import csv
import io
import sys
import time
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest
import rdflib
from fastapi.testclient import TestClient
from rdflib import Literal, Namespace
from rdflib.namespace import RDF, SKOS, XSD

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import app as web_app

EXCEL_PATH = PROJECT_ROOT / "input_fields_meta.xlsx"
CSV_DIR = PROJECT_ROOT / "ch4" / "ch4"
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
INFERRED_PATH = PROJECT_ROOT / "output" / "inferred.ttl"
QUERIES_DIR = PROJECT_ROOT / "queries"
RICE = Namespace("http://example.org/gimje-rice-ch4/ontology#")


@pytest.fixture(scope="module")
def raw_pandas():
    meta = pd.read_excel(EXCEL_PATH, sheet_name="input_fields_meta")
    meta["field_id"] = meta["field_id"].astype(str).str.strip()
    meta["water_management"] = meta["water_management"].astype(str).str.strip()
    frames = []
    for _, r in meta.iterrows():
        fid = r["field_id"]
        df = pd.read_csv(CSV_DIR / f"{fid}.csv")
        df["field_id"] = fid
        df["year"] = int(r["year"])
        df["course_type"] = df["course_type"].astype(str).str.strip()
        frames.append(df)
    cdf = pd.concat(frames, ignore_index=True)
    return meta, cdf


@pytest.fixture(scope="module")
def kg_full():
    g = rdflib.Graph()
    g.parse(str(ONTOLOGY_PATH), format="turtle")
    g.parse(str(DATA_PATH), format="turtle")
    g.parse(str(INFERRED_PATH), format="turtle")
    return g


@pytest.fixture(scope="module")
def web_client():
    with TestClient(web_app.app) as c:
        deadline = time.time() + 60.0
        while time.time() < deadline:
            if c.get("/health").json().get("status") == "ok":
                break
            time.sleep(0.2)
        else:
            raise TimeoutError("Timed out waiting for /health == ok")
        yield c


def test_cq1_min_max_grain_yield_and_no_duplicates(kg_full, raw_pandas):
    meta, _ = raw_pandas
    q = (QUERIES_DIR / "cq1_water_management_summary.rq").read_text(encoding="utf-8")
    res = kg_full.query(q)
    cols = [str(v) for v in res.vars]
    assert len(cols) == len(set(cols)), f"Duplicate column names in CQ1: {cols}"
    for expected_col in (
        "year",
        "water_management",
        "plot_count",
        "avg_seasonal_ch4",
        "min_seasonal_ch4",
        "max_seasonal_ch4",
        "avg_grain_yield",
        "min_grain_yield",
        "max_grain_yield",
    ):
        assert expected_col in cols

    rows = list(res)
    pd_grp = meta.groupby(["year", "water_management"]).agg(
        plot_count=("field_id", "count"),
        avg_yld=("grain_yield", "mean"),
        min_yld=("grain_yield", "min"),
        max_yld=("grain_yield", "max"),
    )
    assert len(rows) == len(pd_grp)
    assert sum(int(r.plot_count) for r in rows) == len(meta)
    for r in rows:
        pr = pd_grp.loc[(int(r.year), str(r.water_management))]
        assert int(r.plot_count) == int(pr["plot_count"])
        assert abs(float(r.avg_grain_yield) - float(pr["avg_yld"])) < 1e-6
        assert abs(float(r.min_grain_yield) - float(pr["min_yld"])) < 1e-6
        assert abs(float(r.max_grain_yield) - float(pr["max_yld"])) < 1e-6


def test_cq3_distinct_days_and_real_peaks(kg_full, raw_pandas):
    _, cdf = raw_pandas
    measured = cdf[cdf["ch4_flux"].notna()]
    q = (QUERIES_DIR / "cq3_daily_flux_by_water_state.rq").read_text(encoding="utf-8")
    rows = list(kg_full.query(q))
    assert len(rows) == measured["course_type"].nunique()
    assert sum(int(r.measured_obs_count) for r in rows) == len(measured)

    for r in rows:
        ct = str(r.course_type)
        sub = measured[measured["course_type"] == ct]
        pd_days = sub[["year", "DAT"]].drop_duplicates().shape[0]
        pd_max = float(sub["ch4_flux"].max())
        pd_peaks = sorted({str(int(d)) for d in sub[sub["ch4_flux"] == pd_max]["DAT"]})
        sp_peaks = sorted({x.strip() for x in str(r.peak_flux_dats).split(",") if x.strip()})
        assert int(r.measured_obs_count) == len(sub)
        assert int(r.distinct_calendar_days) == pd_days
        assert int(r.measured_obs_count) > int(r.distinct_calendar_days)
        assert sp_peaks == pd_peaks


def test_cq3_returns_all_tied_peak_dats_without_duplicate_counting():
    """Synthetic in-memory graph proving CQ3 returns ALL tied DATs and does not double-count."""
    g = rdflib.Graph()
    res_ns = Namespace("http://example.org/test/")

    g.add((RICE.CourseState_Flooding, SKOS.notation, Literal("flooding")))
    g.add((res_ns.Season2024, RICE.hasYear, Literal(2024, datatype=XSD.integer)))
    g.add((res_ns.Plot1, RICE.hasFieldId, Literal("TEST_P1")))
    g.add((res_ns.Plot1, RICE.inGrowingSeason, res_ns.Season2024))
    g.add((res_ns.Plot2, RICE.hasFieldId, Literal("TEST_P2")))
    g.add((res_ns.Plot2, RICE.inGrowingSeason, res_ns.Season2024))

    # 3 measured observations across 2 distinct calendar days (DAT 12 on 2 plots + DAT 45 on 1 plot),
    # with an exact tie for peak flux (0.999) on DAT 12 (Plot1) AND DAT 45 (Plot2).
    entries = [
        ("Obs1", "FD1", "W12", res_ns.Plot1, 12, "0.999"),
        ("Obs2", "FD2", "W12", res_ns.Plot2, 12, "0.200"),
        ("Obs3", "FD3", "W45", res_ns.Plot2, 45, "0.999"),
    ]
    for obs_id, fd_id, w_id, plot_uri, dat, flux_s in entries:
        obs, fd, w = res_ns[obs_id], res_ns[fd_id], res_ns[w_id]
        g.add((obs, RDF.type, RICE.MethaneFluxObservation))
        g.add((obs, RICE.hasMethaneFlux, Literal(Decimal(flux_s), datatype=XSD.decimal)))
        g.add((obs, RICE.hasDAT, Literal(dat, datatype=XSD.integer)))
        g.add((obs, RICE.observedPlot, plot_uri))
        g.add((obs, RICE.recordedOnFieldDay, fd))
        g.add((fd, RICE.hasWaterCourseState, RICE.CourseState_Flooding))
        g.add((fd, RICE.hasDailyWeather, w))

    q = (QUERIES_DIR / "cq3_daily_flux_by_water_state.rq").read_text(encoding="utf-8")
    rows = list(g.query(q))
    assert len(rows) == 1
    r = rows[0]
    assert int(r.measured_obs_count) == 3, "Subquery must prevent join duplication on ties"
    assert int(r.distinct_calendar_days) == 2
    tied_dats = sorted({x.strip() for x in str(r.peak_flux_dats).split(",")})
    assert tied_dats == ["12", "45"]


def test_cq4_detailed_not_sampled_and_separate_counts(kg_full, raw_pandas):
    _, cdf = raw_pandas
    weather = cdf.drop_duplicates(subset=["year", "DAT"])
    measured = cdf[cdf["ch4_flux"].notna()]
    hot_w = weather[weather["tavg"] >= 28]
    rain_w = weather[weather["rain_mm"] >= 50]

    q = (QUERIES_DIR / "cq4_detailed_weather_flux.rq").read_text(encoding="utf-8")
    rows = list(kg_full.query(q))

    keys = [(str(r.inferred_class), int(r.year), int(r.dat), str(r.field_id)) for r in rows]
    assert len(keys) == len(set(keys)), "Duplicate rows detected in CQ4 detailed"

    hot_wdays = {(int(r.year), int(r.dat)) for r in rows if "HotDay" in str(r.inferred_class)}
    rain_wdays = {(int(r.year), int(r.dat)) for r in rows if "HeavyRainDay" in str(r.inferred_class)}
    assert len(hot_wdays) == len(hot_w)
    assert len(rain_wdays) == len(rain_w)

    obs_rows = [r for r in rows if str(r.ch4_flux) != "Not sampled"]
    ns_rows = [r for r in rows if str(r.ch4_flux) == "Not sampled"]

    pd_hot_m = measured.merge(hot_w[["year", "DAT"]], on=["year", "DAT"])
    pd_rain_m = measured.merge(rain_w[["year", "DAT"]], on=["year", "DAT"])
    assert len(obs_rows) == len(pd_hot_m) + len(pd_rain_m)
    assert len(ns_rows) == (
        (len(hot_w) - pd_hot_m[["year", "DAT"]].drop_duplicates().shape[0])
        + (len(rain_w) - pd_rain_m[["year", "DAT"]].drop_duplicates().shape[0])
    )
    assert len(ns_rows) > 0
    for r in ns_rows:
        assert str(r.field_id) == "Not sampled"
        assert str(r.ch4_flux) == "Not sampled"
        assert str(r.course_type) == "Not sampled"


def test_cq7_per_plot_all_60_plots_once(kg_full, raw_pandas):
    meta, _ = raw_pandas
    q = (QUERIES_DIR / "cq7_per_plot_provenance.rq").read_text(encoding="utf-8")
    rows = list(kg_full.query(q))
    fids = [str(r.field_id) for r in rows]
    assert len(rows) == len(meta) == 60
    assert len(set(fids)) == 60
    assert set(fids) == set(meta["field_id"])


def test_cq8_per_plot_totals_and_additivity(kg_full, raw_pandas):
    meta, cdf = raw_pandas
    measured = cdf[cdf["ch4_flux"].notna()]
    q = (QUERIES_DIR / "cq8_per_plot_sampling_coverage.rq").read_text(encoding="utf-8")
    rows = list(kg_full.query(q))
    assert len(rows) == len(meta) == 60
    assert len({str(r.field_id) for r in rows}) == 60

    tot_fd = 0
    tot_meas = 0
    tot_unmeas = 0
    for r in rows:
        t, m, u = int(r.total_field_days), int(r.measured_field_days), int(r.unmeasured_field_days)
        assert m + u == t, f"Additivity failed for {r.field_id}: {m} + {u} != {t}"
        tot_fd += t
        tot_meas += m
        tot_unmeas += u

    assert tot_fd == len(cdf) == 8391
    assert tot_meas == len(measured) == 1422
    assert tot_unmeas == len(cdf) - len(measured) == 6969


def test_sparql_ui_new_presets_truncation_and_csv_download(web_client):
    # 1. CQ4 detailed: truncated HTML view + separate counts banner + full CSV download (298 rows)
    r_html = web_client.get("/sparql?preset=cq4_detail")
    assert r_html.status_code == 200
    assert "Showing first 50 of <strong>298</strong> rows" in r_html.text
    assert "Distinct extreme weather days: 76 (HotDay: 61, HeavyRainDay: 15)" in r_html.text
    assert "Measured CH4 observations: 234" in r_html.text
    assert "Download Full Results (CSV" in r_html.text

    r_csv = web_client.get("/sparql/export.csv?preset=cq4_detail")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.headers["content-type"]
    parsed = list(csv.reader(io.StringIO(r_csv.text)))
    assert len(parsed) == 299  # 1 header + 298 rows
    assert any("Not sampled" in row for row in parsed[1:])

    # 2. CQ7 per plot & CQ8 per plot HTML + CSV download (60 rows each)
    for preset_id in ("cq7_plot", "cq8_plot"):
        rh = web_client.get(f"/sparql?preset={preset_id}")
        assert rh.status_code == 200
        assert "Showing first 50 of <strong>60</strong> rows" in rh.text

        rc = web_client.get(f"/sparql/export.csv?preset={preset_id}")
        assert rc.status_code == 200
        rows_csv = list(csv.reader(io.StringIO(rc.text)))
        assert len(rows_csv) == 61  # 1 header + 60 rows

    # 3. POST /sparql/export.csv works for SELECT and blocks write queries
    q_sel = "PREFIX rice: <http://example.org/gimje-rice-ch4/ontology#> SELECT (COUNT(?p) AS ?n) WHERE { ?p a rice:FieldPlot }"
    rp = web_client.post("/sparql/export.csv", data={"query_text": q_sel, "preset_id": "custom"})
    assert rp.status_code == 200
    assert list(csv.reader(io.StringIO(rp.text))) == [["n"], ["60"]]

    rp_bad = web_client.post("/sparql/export.csv", data={"query_text": "DELETE WHERE { ?s ?p ?o }", "preset_id": "custom"})
    assert rp_bad.status_code == 400
