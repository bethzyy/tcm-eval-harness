# -*- coding: utf-8 -*-
"""The replay provider is what makes `python -m tcm_eval demo` work without a key.

It is only worth having if it is honest: it must return exactly what was
recorded, refuse to invent anything for a prompt it has not seen, and key its
lookups on something that does not drift. These tests pin all three, plus the
property the whole demo rests on — that the shipped fixtures actually cover the
slice the demo loads.
"""
from __future__ import annotations

import json

import pytest

from tcm_eval import datasets
from tcm_eval.providers import Provider, ProviderError, get_provider, replay_key
from tcm_eval.runner import ROOT


def _p(replay: dict) -> Provider:
    return Provider(name="t", kind="replay", base_url="", model="m", api_key="local", replay=replay)


def test_returns_exactly_what_was_recorded():
    p = _p({replay_key("q"): {"raw": "A", "served_model": "srv", "finish_reason": "stop"}})
    c = p.complete("q")
    assert c.text == "A" and c.model == "srv" and c.finish_reason == "stop"


def test_unseen_prompt_raises_rather_than_inventing():
    """A replay that quietly returned "" for a missing prompt would score it as a
    wrong answer, and the demo would report a regression that never happened."""
    p = _p({replay_key("q"): {"raw": "A"}})
    with pytest.raises(ProviderError) as e:
        p.complete("a prompt that was never recorded")
    assert "no recorded response" in str(e.value)


def test_system_prompt_is_part_of_the_key():
    """Editing the system prompt changes the request, so it must miss the fixture
    instead of replaying an answer to a different question."""
    p = _p({replay_key("q", "sysA"): {"raw": "A"}})
    assert p.complete("q", system="sysA").text == "A"
    with pytest.raises(ProviderError):
        p.complete("q", system="sysB")


def test_key_is_stable_and_order_sensitive():
    assert replay_key("q", "s") == replay_key("q", "s")
    assert replay_key("q", "s") != replay_key("s", "q")
    assert replay_key("q", None) == replay_key("q")
    # No system prompt and an empty one build the same request body (`if system:`
    # is false for both), so they must key the same. Keying them apart would make
    # the fixture miss on a difference the provider never sends.
    assert replay_key("q", "") == replay_key("q", None)
    assert Provider(name="t", kind="replay", base_url="", model="m", api_key="local"
                    ).request_body("q", "") == Provider(
        name="t", kind="replay", base_url="", model="m", api_key="local").request_body("q", None)


def test_request_body_is_unique_per_prompt_so_the_cache_cannot_collide():
    p = _p({})
    a, b = p.request_body("one"), p.request_body("two")
    assert a != b and a["replay"] == replay_key("one")


def test_provider_loads_without_any_api_key(monkeypatch):
    """The whole point: no key in the environment, no file on disk, still works."""
    for var in ("ZHIPU_API_KEY", "DASHSCOPE_API_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    p = get_provider("replay-air")
    assert p.kind == "replay" and p.replay and len(p.replay) > 100


@pytest.mark.parametrize("name,model", [("replay-air", "glm-4.5-air"), ("replay-glm", "glm-4.7")])
def test_shipped_fixtures_cover_the_demo_slice(name, model):
    """`demo` replays the pinned slice (data/replay/slice.json; it used to be
    `load("mtcmb", limit=200)`, which moved once all twelve subsets were
    vendored). If a loader change moved a prompt, the demo would silently fill
    with error rows instead of comparing two runs — so the coverage is
    asserted, not assumed."""
    p = get_provider(name)
    assert p.model == model
    items = datasets.demo_slice()
    assert len(items) == 200
    missing = [it.id for it in items if replay_key(it.prompt) not in p.replay]
    # glm-4.7 really did fail on seven items; those are deliberately not recorded.
    assert len(missing) <= 7, f"{len(missing)} of {len(items)} demo items have no recording"


def test_candidate_fixture_omits_exactly_the_recorded_error_rows():
    """The seven gaps are the seven provider failures from the real run — not
    an accident of the build script."""
    doc = json.loads((ROOT / "results" / "candidate.json").read_text(encoding="utf-8"))
    # Since v0.4 the TCM_SE_A rows (kind=open) sit under skipped_open_rows.
    rows = doc["rows"] + doc.get("skipped_open_rows", [])
    recorded_errors = [r for r in rows if r.get("error") or not r.get("raw")]
    fixture = json.loads((ROOT / "data" / "replay" / "glm-4.7.json").read_text(encoding="utf-8"))
    assert len(fixture) + len(recorded_errors) == len(rows)


def test_replay_run_reproduces_the_recorded_score():
    """End to end: replaying the baseline recording and re-scoring it must land on
    the overall score that run reports. The committed recording is re-scored
    with `python -m tcm_eval rescore` whenever scoring.py changes (its
    `scorer_version` must match the current one — pinned in
    tests/test_second_audit.py), so this is a byte-level check that replay +
    scorer are deterministic, not a check against stale numbers."""
    from tcm_eval.runner import run, scorer_version
    recorded = json.loads((ROOT / "results" / "baseline.json").read_text(encoding="utf-8"))
    assert recorded["scorer_version"] == scorer_version()
    items = datasets.demo_slice()
    out = run(items, get_provider("replay-air"), run_id="_test-replay", workers=8,
              use_cache=False, label="test")
    got = json.loads(out.read_text(encoding="utf-8"))
    assert got["summary"]["n"] == recorded["summary"]["n"]
    assert got["summary"]["errors"] == 0
    assert got["summary"]["overall"] == pytest.approx(recorded["summary"]["overall"], abs=1e-4)
    assert got["summary"]["critical_error_rate"] == recorded["summary"]["critical_error_rate"]
