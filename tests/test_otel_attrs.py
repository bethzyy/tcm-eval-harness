# -*- coding: utf-8 -*-
"""OTLP/JSON export: offline, deterministic, no question or answer text."""
from __future__ import annotations

import json
from pathlib import Path

from tcm_eval import otel_attrs as O

ROOT = Path(O.__file__).resolve().parents[1]


def _doc():
    return {"run_id": "r1", "provider": "glm", "model": "glm-4.7", "temperature": 0.0,
            "scorer_version": "abc", "forcing": "off", "cache_hits": 1,
            "started": "2026-09-19T10:00:00+00:00", "finished": "2026-09-19T10:05:00+00:00",
            "summary": {"n": 1, "errors": 1, "overall": 1.0},
            "rows": [{"id": "mtcmb:T:1", "bench": "mtcmb", "task": "T", "kind": "mcq", "cluster": "c1",
                      "score": 1.0, "pred": "A", "gold": "A", "raw": "SECRET-ANSWER-TEXT",
                      "served_model": "glm-4.7-0919", "finish_reason": "stop", "latency_s": 1.5,
                      "usage": {"prompt_tokens": 120, "completion_tokens": 30}, "cached": True},
                     {"id": "mtcmb:T:2", "bench": "mtcmb", "task": "T", "kind": "mcq", "cluster": "c2",
                      "score": None, "error": True, "error_kind": "rate_limit", "latency_s": 0.0}]}


def _spans(export):
    return export["resourceSpans"][0]["scopeSpans"][0]["spans"]


def _attr(span, key):
    for a in span["attributes"]:
        if a["key"] == key:
            return next(iter(a["value"].values()))
    return None


def test_attribute_names_are_pinned():
    genai = {k for k in O.ALL_KEYS if k.startswith("gen_ai.")}
    assert genai == {"gen_ai.operation.name", "gen_ai.provider.name", "gen_ai.request.model",
                     "gen_ai.request.temperature", "gen_ai.request.max_tokens",
                     "gen_ai.response.model", "gen_ai.response.id",
                     "gen_ai.response.finish_reasons", "gen_ai.usage.input_tokens",
                     "gen_ai.usage.output_tokens"}
    assert O.GENAI_SEMCONV_STATUS == "development"
    assert "Development" in O.__doc__


def test_no_other_module_spells_a_genai_attribute():
    # The point of otel_attrs.py: a rename upstream is a change to one file.
    offenders = []
    for p in (ROOT / "tcm_eval").glob("*.py"):
        if p.name != "otel_attrs.py" and '"gen_ai.' in p.read_text(encoding="utf-8"):
            offenders.append(p.name)
    assert offenders == []


def test_export_shape_parent_and_children():
    ex = O.run_to_otlp(_doc(), harness_version="0.4.0")
    spans = _spans(ex)
    root, ok, bad = spans
    assert root["name"] == "invoke_workflow tcm_eval.run" and "parentSpanId" not in root
    assert ok["name"] == "chat glm-4.7" and ok["parentSpanId"] == root["spanId"]
    assert {s["traceId"] for s in spans} == {root["traceId"]} and len(root["traceId"]) == 32
    assert len(ok["spanId"]) == 16 and ok["kind"] == O.SPAN_KIND_CLIENT
    assert int(ok["endTimeUnixNano"]) - int(ok["startTimeUnixNano"]) == 1_500_000_000
    assert _attr(ok, "gen_ai.usage.input_tokens") == "120"                # int64 as string
    assert _attr(ok, "gen_ai.response.model") == "glm-4.7-0919"
    assert bad["status"]["code"] == O.STATUS_ERROR and _attr(bad, "error.type") == "rate_limit"
    assert _attr(bad, "tcm_eval.score") is None                           # omitted, not 0


def test_export_is_deterministic_and_carries_no_text(tmp_path):
    a = json.dumps(O.run_to_otlp(_doc()), sort_keys=True)
    b = json.dumps(O.run_to_otlp(_doc()), sort_keys=True)
    assert a == b
    assert "SECRET-ANSWER-TEXT" not in a and '"gold"' not in a
    p = O.write_otlp_json(_doc(), tmp_path / "r1.otlp.json")
    assert json.loads(p.read_text(encoding="utf-8"))["resourceSpans"]


def test_real_recorded_run_exports():
    harness = Path(__import__("tcm_eval").__path__[0]).parent
    doc = json.loads((harness / "results" / "candidate.json").read_text(encoding="utf-8"))
    spans = _spans(O.run_to_otlp(doc))
    assert len(spans) == 1 + len(doc["rows"])
    assert len({s["spanId"] for s in spans}) == len(spans)
