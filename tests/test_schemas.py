# -*- coding: utf-8 -*-
"""The published schemas accept what the harness writes and reject what it must not.

Uses `jsonschema` when it is installed (a dev-only dependency); the harness
itself stays dependency-free and does not need it at run time.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

jsonschema = pytest.importorskip("jsonschema")

import tcm_eval  # noqa: E402
from tcm_eval import cli  # noqa: E402

SCHEMAS = Path(__file__).resolve().parents[1] / "tcm_eval" / "schemas"
HARNESS = Path(tcm_eval.__path__[0]).parent


def _schema(name):
    s = json.loads((SCHEMAS / name).read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator.check_schema(s)
    return jsonschema.Draft202012Validator(s)


@pytest.fixture(scope="module")
def verdict_doc(tmp_path_factory):
    out = tmp_path_factory.mktemp("v") / "verdict.json"
    rc = cli.main(["compare", str(HARNESS / "results" / "baseline.json"),
                   str(HARNESS / "results" / "candidate.json"), "--iters", "2000",
                   "--verdict-out", str(out)])
    assert rc in (0, 1, 2)
    return json.loads(out.read_text(encoding="utf-8"))


def test_schemas_are_valid_2020_12():
    _schema("verdict-1.0.json")
    _schema("run-1.0.json")


def test_the_verdict_compare_writes_validates(verdict_doc):
    v = _schema("verdict-1.0.json")
    errors = [f"{list(e.path)}: {e.message}" for e in v.iter_errors(verdict_doc)]
    assert errors == []
    assert verdict_doc["schema_version"] == "1.0" and verdict_doc["level"] == pytest.approx(0.91)
    legacy = {k: val for k, val in verdict_doc.items() if k not in ("schema_version", "level")}
    assert not v.is_valid(legacy), "schema_version and level are required from 1.0 on"
    doc = verdict_doc
    assert v.is_valid({**doc, "schema_version": "1.7", "some_future_field": 1})   # minor bump: still valid
    assert not v.is_valid({**doc, "schema_version": "2.0"})


def test_verdict_exit_and_override_invariants(verdict_doc):
    v = _schema("verdict-1.0.json")
    base = {**verdict_doc, "schema_version": "1.0", "level": 0.90}
    assert not v.is_valid({**base, "verdict": "PASS", "overridden": True, "exit": 0,
                           "reason": "x", "actor": "a"})                # only INCONCLUSIVE can be overridden
    assert not v.is_valid({**base, "verdict": "FAIL", "exit": 0})
    assert not v.is_valid({**base, "verdict": "INCONCLUSIVE", "overridden": False, "exit": 0})
    assert v.is_valid({**base, "verdict": "INCONCLUSIVE", "overridden": True, "exit": 0,
                       "reason": "hotfix, signed off by QA", "actor": "ci"})
    assert not v.is_valid({**base, "verdict": "INCONCLUSIVE", "overridden": True, "exit": 0,
                           "reason": "", "actor": "ci"})                # empty reason is no reason
    assert not v.is_valid({**base, "reasons": ["Candidate Error"]})


def test_recorded_run_plus_version_validates():
    v = _schema("run-1.0.json")
    doc = json.loads((HARNESS / "results" / "candidate.json").read_text(encoding="utf-8"))
    assert not v.is_valid(doc)
    doc["schema_version"] = "1.0"
    errors = [f"{list(e.path)[:3]}: {e.message}" for e in v.iter_errors(doc)]
    assert errors == []


def test_a_fresh_run_validates_as_written():
    from tcm_eval import datasets, providers, runner
    out = runner.run(datasets.demo_slice()[:20], providers.get_provider("replay-glm"),
                     run_id="schema-fresh", use_cache=False, workers=2,
                     run_meta={"bench": "mtcmb", "slice": "data/replay/slice.json", "seed": 0})
    doc = json.loads(out.read_text(encoding="utf-8"))
    errors = [f"{list(e.path)[:3]}: {e.message}" for e in _schema("run-1.0.json").iter_errors(doc)]
    assert errors == []


def test_run_schema_refuses_secrets_in_the_provider_snapshot():
    v = _schema("run-1.0.json")
    base = {"schema_version": "1.0", "run_id": "r", "provider": "p", "model": "m",
            "scorer_version": "s", "summary": {"n": 0, "overall": 0.0, "errors": 0}, "rows": []}
    ok = {**base, "provider_snapshot": {"base_url": "https://x", "max_tokens": 4096, "temperature": 0}}
    assert v.is_valid(ok)
    for bad in ("api_key", "API_KEY", "apikey", "Authorization", "secret"):
        assert not v.is_valid({**base, "provider_snapshot": {bad: "sk-..."}}), bad


def test_error_rows_must_have_null_score():
    v = _schema("run-1.0.json")
    base = {"schema_version": "1.0", "run_id": "r", "provider": "p", "model": "m",
            "scorer_version": "s", "summary": {"n": 0, "overall": 0.0, "errors": 1}}
    row = {"id": "a", "bench": "b", "task": "t", "kind": "mcq", "fingerprint": "f"}
    assert v.is_valid({**base, "rows": [{**row, "error": True, "score": None}]})
    assert not v.is_valid({**base, "rows": [{**row, "error": True, "score": 0.0}]})   # a 429 is not a zero
    assert not v.is_valid({**base, "rows": [{**row, "score": None}]})
