"""Evidence validation must reject misleading cross-topology comparisons."""

from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from experiments.catalog_benchmark import compare


def evidence(layout):
    return dict(layout=layout, source={"commit": "same", "source_sha256": "same", "dirty": True},
                host={"platform": "same"}, workload_sha256="same", concurrency=4,
                measured_rounds=1, warmup_passes=1, resource_policy="same",
                database=dict(manifest={"fingerprint": "same"}, postgres_version="same", settings={"jit": "off"}),
                workload={"requests": [{"origin": "BOI"}, {"origin": "DEN"}]},
                samples=[dict(request=i, round=0, result_sha256=f"response-{i}", status=200) for i in range(2)],
                rounds=[dict(round=0, requests_per_second=40, http_p50_ms=20, http_p95_ms=30, server_p95_ms=25)])


def comparison(tmp_path, first, second):
    paths = [tmp_path / "single.json", tmp_path / "split.json"]
    for path, value in zip(paths, [first, second]):
        path.write_text(json.dumps(value))
    return SimpleNamespace(inputs=paths, output=tmp_path / "comparison.md")


def test_comparison_accepts_matching_results(tmp_path):
    args = comparison(tmp_path, evidence("single"), evidence("split"))
    compare(args)
    assert "All response hashes match" in args.output.read_text()


@pytest.mark.parametrize("fault,message", [
    ("response", "search responses differ"), ("dataset", "datasets differ"),
    ("source", "incompatible experiment setting: source"),
    ("load", "incompatible experiment setting: concurrency"),
    ("missing", "missing or duplicate"), ("duplicate", "missing or duplicate"),
    ("status", "failed requests"),
    ("settings", "database settings differ"),
])
def test_comparison_rejects_incompatible_evidence(tmp_path, fault, message):
    first, second = evidence("single"), deepcopy(evidence("split"))
    if fault == "response":
        second["samples"][0]["result_sha256"] = "different"
    elif fault == "dataset":
        second["database"]["manifest"]["fingerprint"] = "different"
    elif fault == "source":
        second["source"]["source_sha256"] = "different"
    elif fault == "load":
        second["concurrency"] = 8
    elif fault == "missing":
        second["samples"].pop()
    elif fault == "duplicate":
        second["samples"].append(deepcopy(second["samples"][0]))
    elif fault == "status":
        second["samples"][0]["status"] = 500
    elif fault == "settings":
        second["database"]["settings"]["jit"] = "on"
    args = comparison(tmp_path, first, second)
    with pytest.raises(ValueError, match=message):
        compare(args)
    assert not args.output.exists()
