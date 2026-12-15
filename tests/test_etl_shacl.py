"""
Automated pytest suite for RDF ETL counts, inferred class counts,
and SHACL validation (0 violations, 37 expected anomaly warnings).
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
import rdflib
from pyshacl import validate
from rdflib.namespace import RDF, SH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
INFERRED_PATH = PROJECT_ROOT / "output" / "inferred.ttl"
SHAPES_PATH = PROJECT_ROOT / "shacl" / "shapes.ttl"

RICE = rdflib.Namespace("http://example.org/gimje-rice-ch4/ontology#")


@pytest.fixture(scope="module")
def graphs():
    g_ont = rdflib.Graph()
    g_ont.parse(str(ONTOLOGY_PATH), format="turtle")

    g_data = rdflib.Graph()
    g_data.parse(str(DATA_PATH), format="turtle")

    g_inf = rdflib.Graph()
    g_inf.parse(str(INFERRED_PATH), format="turtle")

    return g_ont, g_data, g_inf


def test_etl_core_entity_counts(graphs):
    g_ont, g_data, _ = graphs
    assert len(g_ont) == 893
    assert len(g_data) == 67146
    assert len(list(g_data.subjects(RDF.type, RICE.FieldPlot))) == 60
    assert len(list(g_data.subjects(RDF.type, RICE.DailyWeatherRecord))) == 418
    assert len(list(g_data.subjects(RDF.type, RICE.FieldDayRecord))) == 8391
    assert len(list(g_data.subjects(RDF.type, RICE.MethaneFluxObservation))) == 1422
    assert len(list(g_data.subjects(RDF.type, RICE.WaterLabelMismatchFlag))) == 6
    assert len(list(g_data.subjects(RDF.type, RICE.NegativeFluxFlag))) == 31


def test_plot_exactly_one_links(graphs):
    _, g_data, _ = graphs
    plots = list(g_data.subjects(RDF.type, RICE.FieldPlot))
    assert len(plots) == 60
    for plot in plots:
        assert len(list(g_data.objects(plot, RICE.hasRiceVariety))) == 1
        assert len(list(g_data.objects(plot, RICE.inGrowingSeason))) == 1
        assert len(list(g_data.objects(plot, RICE.locatedAtSite))) == 1
        assert len(list(g_data.objects(plot, RICE.reportedInStudy))) == 1


def test_inferred_defined_class_counts(graphs):
    _, g_data, g_inf = graphs
    expected = {
        "HotDay": 61,
        "HeavyRainDay": 15,
        "NegativeFluxObservation": 31,
        "MeasuredFieldDay": 1422,
        "AWDFieldDay": 477,
        "AWDManagedPlot": 18,
        "WaterLabelMismatchPlot": 6,
    }
    for cls_name, exp_count in expected.items():
        assert len(list(g_data.subjects(RDF.type, RICE[cls_name]))) == 0
        assert len(list(g_inf.subjects(RDF.type, RICE[cls_name]))) == exp_count


def test_shacl_zero_violations(graphs):
    g_ont, g_data, _ = graphs
    shacl_graph = rdflib.Graph()
    shacl_graph.parse(str(SHAPES_PATH), format="turtle")

    conforms, results_graph, _ = validate(
        g_data,
        shacl_graph=shacl_graph,
        ont_graph=g_ont,
        inference="rdfs",
        allow_warnings=True,
        abort_on_first=False,
    )

    severities = Counter(
        results_graph.value(res, SH.resultSeverity)
        for res in results_graph.subjects(RDF.type, SH.ValidationResult)
    )
    assert conforms is True
    assert severities.get(SH.Violation, 0) == 0
    assert severities.get(SH.Warning, 0) == 37
