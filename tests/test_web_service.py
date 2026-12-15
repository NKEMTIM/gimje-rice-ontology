"""
Automated pytest suite covering every FastAPI web route, preset SPARQL
queries, JSON APIs, and Turtle / RDF/XML download endpoints.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest
import rdflib
from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import app as web_app


@pytest.fixture(scope="module")
def client():
    with TestClient(web_app.app) as c:
        deadline = time.time() + 60.0
        while time.time() < deadline:
            r = c.get("/health")
            assert r.status_code == 200
            if r.json().get("status") == "ok":
                break
            time.sleep(0.2)
        else:
            raise TimeoutError("Timed out waiting for /health status == 'ok'")
        yield c


def _assert_provenance_footer(html: str) -> None:
    assert "Hyoung Seok Lee" in html
    assert "10.5281/zenodo.17111992" in html
    assert "CC BY 4.0" in html


def test_health_and_favicon(client):
    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["plots"] == 60
    assert body["triples"] == 94565

    r_fav = client.get("/favicon.ico")
    assert r_fav.status_code == 200
    assert len(r_fav.content) > 0


def test_home_page(client):
    r = client.get("/")
    assert r.status_code == 200
    html = r.text
    _assert_provenance_footer(html)
    assert "893" in html
    assert "67,146" in html
    assert "26,526" in html
    assert "94,565" in html
    assert "891" not in html
    assert "94,563" not in html


def test_inferred_page(client):
    r = client.get("/inferred")
    assert r.status_code == 200
    html = r.text
    _assert_provenance_footer(html)
    assert "inferred (HermiT-verified)" in html
    assert "Owlready2" in html
    assert "Protégé with HermiT" not in html
    assert "Prot&eacute;g&eacute; with HermiT" not in html
    for cls in (
        "HotDay",
        "HeavyRainDay",
        "NegativeFluxObservation",
        "MeasuredFieldDay",
        "AWDFieldDay",
        "AWDManagedPlot",
        "WaterLabelMismatchPlot",
    ):
        assert f"rice:{cls}" in html


@pytest.mark.parametrize("preset", ["cq1", "cq2", "cq3", "cq4", "cq5", "cq6", "cq7", "cq8"])
def test_sparql_presets(client, preset):
    r = client.get(f"/sparql?preset={preset}")
    assert r.status_code == 200
    html = r.text
    _assert_provenance_footer(html)
    assert "Query Results" in html
    assert "Query Error" not in html


def test_sparql_post_custom_and_write_guard(client):
    q_ok = "PREFIX rice: <http://example.org/gimje-rice-ch4/ontology#> SELECT (COUNT(?p) AS ?n) WHERE { ?p a rice:FieldPlot }"
    r_ok = client.post("/sparql", data={"query_text": q_ok, "preset_id": "custom"})
    assert r_ok.status_code == 200
    assert ">60<" in r_ok.text.replace(" ", "").replace("\n", "")

    r_block = client.post("/sparql", data={"query_text": "DELETE WHERE { ?s ?p ?o }", "preset_id": "custom"})
    assert r_block.status_code == 200
    assert "Only read-only" in r_block.text


def test_downloads_page_and_endpoints(client):
    r_page = client.get("/downloads")
    assert r_page.status_code == 200
    _assert_provenance_footer(r_page.text)
    assert "893" in r_page.text
    assert "94,565" in r_page.text
    assert "Protégé with HermiT" not in r_page.text
    assert "Prot&eacute;g&eacute; with HermiT" not in r_page.text

    for key in ("ontology", "data", "inferred", "full"):
        for ext, expected_ct in (("ttl", "text/turtle"), ("rdf", "application/rdf+xml")):
            resp = client.get(f"/download/{key}.{ext}")
            assert resp.status_code == 200
            assert expected_ct in resp.headers["content-type"]
            assert len(resp.content) > 1000
            if key == "ontology":
                g = rdflib.Graph()
                g.parse(data=resp.content, format="turtle" if ext == "ttl" else "xml")
                assert len(g) == 893


def test_quality_page(client):
    r = client.get("/quality")
    assert r.status_code == 200
    html = r.text
    _assert_provenance_footer(html)
    assert "GJ2024010121" in html
    assert "GJ2024010153" in html
    assert "-0.141773" in html
    assert "1.006" in html
    assert "factor 10" in html


def test_api_endpoints(client):
    r_all = client.get("/api/plots")
    assert r_all.status_code == 200
    assert r_all.json()["count"] == 60

    r_filt = client.get("/api/plots?year=2024&water_management=cf")
    assert r_filt.status_code == 200
    assert r_filt.json()["count"] == 15

    r_daily = client.get("/api/plot/GJ2024010142/daily")
    assert r_daily.status_code == 200
    body = r_daily.json()
    assert len(body["days"]) == 142
    assert sum(1 for d in body["days"] if d["ch4_flux"] is not None) == 20
    assert sum(1 for d in body["days"] if d["is_negative_flux"]) == 2

    r_404 = client.get("/api/plot/DOES_NOT_EXIST/daily")
    assert r_404.status_code == 404
