"""
Run compact SHACL validation on ontology/rice_ch4.ttl + output/data.ttl
against shacl/shapes.ttl and print a concise summary of violations and warnings.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from pyshacl import validate
from rdflib import Graph
from rdflib.namespace import RDF, SH

PROJECT_ROOT = Path(__file__).resolve().parent.parent
ONTOLOGY_PATH = PROJECT_ROOT / "ontology" / "rice_ch4.ttl"
DATA_PATH = PROJECT_ROOT / "output" / "data.ttl"
SHAPES_PATH = PROJECT_ROOT / "shacl" / "shapes.ttl"


def main() -> None:
    data_graph = Graph()
    data_graph.parse(str(DATA_PATH), format="turtle")

    ont_graph = Graph()
    ont_graph.parse(str(ONTOLOGY_PATH), format="turtle")

    shacl_graph = Graph()
    shacl_graph.parse(str(SHAPES_PATH), format="turtle")

    # allow_warnings=True treats sh:Warning as non-blocking (only sh:Violation fails conformance)
    conforms, results_graph, _ = validate(
        data_graph,
        shacl_graph=shacl_graph,
        ont_graph=ont_graph,
        inference="rdfs",
        allow_warnings=True,
        abort_on_first=False,
    )

    severity_counts: Counter[str] = Counter()
    warning_messages: Counter[str] = Counter()
    violation_details: list[str] = []

    for res in results_graph.subjects(RDF.type, SH.ValidationResult):
        sev = results_graph.value(res, SH.resultSeverity)
        msg = str(results_graph.value(res, SH.resultMessage) or "")
        focus = str(results_graph.value(res, SH.focusNode) or "")
        sev_name = str(sev).split("#")[-1] if sev else "Unknown"
        severity_counts[sev_name] += 1
        if sev == SH.Violation:
            violation_details.append(f"{focus}: {msg}")
        else:
            warning_messages[msg] += 1

    print("=== Phase 2 SHACL Validation Summary ===")
    print(f"  Conforms (0 Violations, warnings allowed): {conforms}")
    print(f"  sh:Violation count: {severity_counts.get('Violation', 0)}")
    print(f"  sh:Warning count:   {severity_counts.get('Warning', 0)}")
    for msg, cnt in sorted(warning_messages.items()):
        print(f"    - [{cnt}x] {msg}")
    if violation_details:
        print("  Violations:")
        for v in violation_details[:20]:
            print("    [FAIL]", v)


if __name__ == "__main__":
    main()
