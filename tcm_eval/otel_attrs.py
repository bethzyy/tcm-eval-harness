# -*- coding: utf-8 -*-
"""OpenTelemetry attribute names, in one place, and a local OTLP/JSON exporter.

STATUS WARNING — read before depending on any ``gen_ai.*`` name below.
The OpenTelemetry GenAI semantic conventions are in **Development** status
(not Stable). Per the architecture review (expert-2 §3.3, checked 2026-07),
they moved to the separate ``open-telemetry/semantic-conventions-genai``
repository in June 2026 and had no tagged release yet. Names can change
without a deprecation period. That is the whole reason this file exists:
every attribute name the harness emits is defined here and nowhere else, so a
rename is a one-line change.

What is emitted (no ``opentelemetry`` package required):

  one parent span   ``invoke_workflow tcm_eval.run``   (INTERNAL)
  one child span    ``chat {gen_ai.request.model}``    per scored item (CLIENT)

written as OTLP/JSON (the protobuf JSON mapping of ``ExportTraceServiceRequest``)
to a local file. No collector, no network: the harness's offline constraint
holds. A collector can ingest the file later (``otelcol`` file receiver, or
POST it to ``/v1/traces``).

Deliberately *not* emitted: prompts, model answers, gold answers. GenAI content
capture is opt-in in the conventions, and a private question bank must not leak
through a trace file.

Timing: result files record each item's ``latency_s`` but not its start time,
so child spans start at the run's ``started`` timestamp and last ``latency_s``.
Spans carry ``tcm_eval.timing = "reconstructed"`` to say so.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

#: Status of the upstream conventions. Flip only when they are declared Stable.
GENAI_SEMCONV_STATUS = "development"

# ── gen_ai.* (upstream, Development status) ──
GEN_AI_OPERATION_NAME = "gen_ai.operation.name"            # Required
GEN_AI_PROVIDER_NAME = "gen_ai.provider.name"              # Required
GEN_AI_REQUEST_MODEL = "gen_ai.request.model"              # Conditionally required
GEN_AI_REQUEST_TEMPERATURE = "gen_ai.request.temperature"  # Recommended
GEN_AI_REQUEST_MAX_TOKENS = "gen_ai.request.max_tokens"    # Recommended
GEN_AI_RESPONSE_MODEL = "gen_ai.response.model"            # Recommended
GEN_AI_RESPONSE_ID = "gen_ai.response.id"                  # Recommended
GEN_AI_RESPONSE_FINISH_REASONS = "gen_ai.response.finish_reasons"  # Recommended (string[])
GEN_AI_USAGE_INPUT_TOKENS = "gen_ai.usage.input_tokens"    # Recommended
GEN_AI_USAGE_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"  # Recommended
ERROR_TYPE = "error.type"                                  # general semconv, Stable

#: Operation names. ``chat`` is a documented value. ``invoke_workflow`` is the
#: name the architecture review proposed for the parent span; confirm it
#: against the current GenAI span conventions before relying on it.
OP_CHAT = "chat"
OP_WORKFLOW = "invoke_workflow"
WORKFLOW_NAME = "tcm_eval.run"

# ── tcm_eval.* (this project; stable within a harness major version) ──
TCM_RUN_ID = "tcm_eval.run.id"
TCM_RUN_LABEL = "tcm_eval.run.label"
TCM_SCORER_VERSION = "tcm_eval.scorer_version"
TCM_FORCING = "tcm_eval.forcing"
TCM_RUN_N = "tcm_eval.run.n"
TCM_RUN_ERRORS = "tcm_eval.run.errors"
TCM_RUN_OVERALL = "tcm_eval.run.overall"
TCM_CACHE_HITS = "tcm_eval.run.cache_hits"
TCM_ITEM_ID = "tcm_eval.item.id"
TCM_ITEM_BENCH = "tcm_eval.item.bench"
TCM_ITEM_TASK = "tcm_eval.item.task"
TCM_ITEM_KIND = "tcm_eval.item.kind"
TCM_ITEM_CLUSTER = "tcm_eval.item.cluster"
TCM_ITEM_FINGERPRINT = "tcm_eval.item.fingerprint"
TCM_SCORE = "tcm_eval.score"
TCM_CACHED = "tcm_eval.cached"
TCM_TRUNCATED = "tcm_eval.truncated"
TCM_FORMAT_FAILURE = "tcm_eval.format_failure"
TCM_CRITICAL = "tcm_eval.critical"
TCM_ERROR_KIND = "tcm_eval.error_kind"
TCM_LATENCY_S = "tcm_eval.latency_s"
TCM_TIMING = "tcm_eval.timing"
TCM_SEMCONV_STATUS = "tcm_eval.genai_semconv_status"

SERVICE_NAME = "service.name"
SERVICE_VERSION = "service.version"

#: Every attribute key this module can emit. Tests pin it so that a rename is a
#: visible, reviewed change.
ALL_KEYS = frozenset(v for k, v in dict(globals()).items()
                     if k.isupper() and isinstance(v, str) and "." in v
                     and k not in {"WORKFLOW_NAME"})

SPAN_KIND_INTERNAL = 1
SPAN_KIND_CLIENT = 3
STATUS_UNSET, STATUS_OK, STATUS_ERROR = 0, 1, 2


def _any_value(v: Any) -> dict:
    """Python value → OTLP AnyValue (protobuf JSON mapping; int64 as string)."""
    if isinstance(v, bool):
        return {"boolValue": v}
    if isinstance(v, int):
        return {"intValue": str(v)}
    if isinstance(v, float):
        return {"doubleValue": v}
    if isinstance(v, (list, tuple)):
        return {"arrayValue": {"values": [_any_value(x) for x in v]}}
    return {"stringValue": str(v)}


def _attrs(d: Mapping[str, Any]) -> list[dict]:
    return [{"key": k, "value": _any_value(v)} for k, v in d.items() if v is not None]


def _hex_id(seed: str, n_bytes: int) -> str:
    """Deterministic trace/span id: the same run exports the same ids."""
    h = hashlib.sha256(seed.encode("utf-8")).hexdigest()[: 2 * n_bytes]
    return h if int(h, 16) else "0" * (2 * n_bytes - 1) + "1"   # all-zero ids are invalid


def _nanos(iso: str | None) -> int:
    if not iso:
        return 0
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    except ValueError:
        return 0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1_000_000_000)


def _usage(row: Mapping) -> tuple[int | None, int | None]:
    u = row.get("usage") or {}
    inp = u.get("input_tokens", u.get("prompt_tokens"))
    out = u.get("output_tokens", u.get("completion_tokens"))
    return (int(inp) if inp is not None else None, int(out) if out is not None else None)


def row_attributes(row: Mapping, provider: str, request_model: str) -> dict[str, Any]:
    """Attributes of one item's ``chat`` span. No prompt, answer or gold text."""
    inp, out = _usage(row)
    err = bool(row.get("error"))
    return {
        GEN_AI_OPERATION_NAME: OP_CHAT,
        GEN_AI_PROVIDER_NAME: provider,
        GEN_AI_REQUEST_MODEL: request_model,
        GEN_AI_RESPONSE_MODEL: row.get("served_model") or None,
        GEN_AI_RESPONSE_FINISH_REASONS: [row["finish_reason"]] if row.get("finish_reason") else None,
        GEN_AI_USAGE_INPUT_TOKENS: inp,
        GEN_AI_USAGE_OUTPUT_TOKENS: out,
        ERROR_TYPE: (row.get("error_kind") or "provider") if err else None,
        TCM_ITEM_ID: row.get("id"),
        TCM_ITEM_BENCH: row.get("bench"),
        TCM_ITEM_TASK: row.get("task"),
        TCM_ITEM_KIND: row.get("kind"),
        TCM_ITEM_CLUSTER: row.get("cluster"),
        TCM_ITEM_FINGERPRINT: row.get("fingerprint"),
        TCM_SCORE: float(row["score"]) if row.get("score") is not None else None,
        TCM_CACHED: bool(row.get("cached")),
        TCM_TRUNCATED: bool(row.get("truncated")),
        TCM_FORMAT_FAILURE: bool(row.get("format_failure")),
        TCM_CRITICAL: bool(row.get("critical")),
        TCM_ERROR_KIND: row.get("error_kind") if err else None,
        TCM_LATENCY_S: float(row.get("latency_s") or 0.0),
        TCM_TIMING: "reconstructed",
    }


def run_to_otlp(doc: Mapping, harness_version: str = "unknown") -> dict:
    """A run result document → an OTLP/JSON ``ExportTraceServiceRequest`` dict."""
    run_id = str(doc.get("run_id", "?"))
    provider = str(doc.get("provider", "?"))
    model = str(doc.get("model", "?"))
    trace_id = _hex_id(f"trace:{run_id}:{doc.get('started', '')}", 16)
    root_id = _hex_id(f"span:{run_id}:root", 8)
    t0 = _nanos(doc.get("started"))
    t1 = max(t0, _nanos(doc.get("finished")))
    summary = doc.get("summary") or {}
    spans = [{
        "traceId": trace_id, "spanId": root_id, "name": f"{OP_WORKFLOW} {WORKFLOW_NAME}",
        "kind": SPAN_KIND_INTERNAL, "startTimeUnixNano": str(t0), "endTimeUnixNano": str(t1),
        "attributes": _attrs({
            GEN_AI_OPERATION_NAME: OP_WORKFLOW, GEN_AI_PROVIDER_NAME: provider,
            GEN_AI_REQUEST_MODEL: model,
            GEN_AI_REQUEST_TEMPERATURE: (float(doc["temperature"])
                                         if doc.get("temperature") is not None else None),
            TCM_RUN_ID: run_id, TCM_RUN_LABEL: doc.get("label") or None,
            TCM_SCORER_VERSION: doc.get("scorer_version"), TCM_FORCING: doc.get("forcing"),
            TCM_RUN_N: int(summary.get("n", 0)), TCM_RUN_ERRORS: int(summary.get("errors", 0)),
            TCM_RUN_OVERALL: (float(summary["overall"]) if summary.get("overall") is not None else None),
            TCM_CACHE_HITS: int(doc.get("cache_hits") or 0),
            TCM_SEMCONV_STATUS: GENAI_SEMCONV_STATUS}),
        "status": {"code": STATUS_ERROR if doc.get("aborted") else STATUS_OK,
                   **({"message": str(doc.get("abort_reason"))} if doc.get("aborted") else {})},
    }]
    for r in doc.get("rows") or []:
        lat = int(float(r.get("latency_s") or 0.0) * 1_000_000_000)
        err = bool(r.get("error"))
        spans.append({
            "traceId": trace_id, "spanId": _hex_id(f"span:{run_id}:{r.get('id')}", 8),
            "parentSpanId": root_id, "name": f"{OP_CHAT} {model}", "kind": SPAN_KIND_CLIENT,
            "startTimeUnixNano": str(t0), "endTimeUnixNano": str(t0 + lat),
            "attributes": _attrs(row_attributes(r, provider, model)),
            "status": ({"code": STATUS_ERROR, "message": str(r.get("error_kind") or "provider")}
                       if err else {"code": STATUS_UNSET}),
        })
    return {"resourceSpans": [{
        "resource": {"attributes": _attrs({SERVICE_NAME: "tcm-eval",
                                           SERVICE_VERSION: harness_version})},
        "scopeSpans": [{"scope": {"name": "tcm_eval", "version": harness_version},
                        "spans": spans}],
    }]}


def write_otlp_json(doc: Mapping, path: Path | str, harness_version: str = "unknown") -> Path:
    """Write the OTLP/JSON export next to a run (e.g. ``results/<run>.otlp.json``)."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(run_to_otlp(doc, harness_version), ensure_ascii=False, indent=1),
                 encoding="utf-8")
    return p
