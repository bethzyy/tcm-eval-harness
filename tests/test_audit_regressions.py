# -*- coding: utf-8 -*-
"""Regression tests for defects found by an adversarial audit, 2026-09-20.

Each test names the property the bug violated, not the bug. They are here in one
file rather than scattered so that the audit trail stays readable: if one of
these fails again, the comment says what the original failure looked like in the
output a user would see.
"""
from __future__ import annotations

import json
import os

import pytest

from tcm_eval import datasets, scoring
from tcm_eval.datasets import Item
from tcm_eval.scoring import extract, score
from tcm_eval.stats import (bootstrap_asl, cluster_mean_ci, noninferiority,
                            paired_n_for_noninferiority)


# ── C1: one item's answer format must not change the next item's type ────────

def test_a_multi_answer_gold_does_not_reclassify_the_rest_of_the_file(tmp_path):
    """The loader bound `kind` once outside the row loop and then rebound it
    inside from the gold. After the first multi-letter gold, every later row in
    the file fell through to the structured-diagnosis branch: wrong prompt,
    wrong scorer, near-zero score, no warning."""
    root = tmp_path / "mtcmb"
    root.mkdir()
    rows = [{"id": "q1", "question": "甲", "option": {"A": "一", "B": "二"}, "answer": "A"},
            {"id": "q2", "question": "乙", "option": {"A": "一", "B": "二"}, "answer": "AB"},
            {"id": "q3", "question": "丙", "option": {"A": "一", "B": "二"}, "answer": "B"},
            {"id": "q4", "question": "丁", "option": {"A": "一", "B": "二"}, "answer": "A"}]
    (root / "TCM_ED_A.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    items = {it.id.rsplit(":", 1)[1]: it for it in datasets.load_mtcmb(root)}
    assert items["q1"].kind == "mcq"
    assert items["q2"].kind == "mcq_multi"
    assert items["q3"].kind == "mcq", "a multi-answer gold leaked into the next item"
    assert items["q4"].kind == "mcq"
    assert "症状" not in items["q3"].prompt, "q3 was handed the structured-diagnosis prompt"


# ── C2: no verdict without enough independent units ──────────────────────────

@pytest.mark.parametrize("n", [4, 6, 10, 20])
def test_a_handful_of_items_cannot_prove_non_inferiority(n):
    """The whole premise is "has the candidate shown it is not worse?". On four
    items where it happened to win one, the old gate said PASS — in the same
    report that printed "needs roughly 1374 paired items"."""
    pairs = [(1.0, 1.0)] * (n - 1) + [(0.0, 1.0)]
    verdict, _, _, _ = noninferiority(pairs, 0.03, iters=3000)
    assert verdict == "INCONCLUSIVE"


def test_a_single_cluster_cannot_produce_a_verdict():
    """One cluster means one independent observation; the bootstrap resamples it
    against itself and returns a zero-width interval, which used to read as
    proof in whichever direction the point estimate pointed."""
    assert noninferiority([(1.0, 0.0), (1.0, 1.0)], 0.03,
                          clusters=["c", "c"], iters=3000)[0] == "INCONCLUSIVE"


def test_identical_runs_still_pass_at_any_size():
    """The deliberate exception, kept: when the two runs agree on every item the
    evidence is arithmetic rather than statistical. Nothing moved, so nothing
    regressed, and a gate that blocked here would be noise."""
    assert noninferiority([(1.0, 1.0), (0.0, 0.0)], 0.03, iters=3000)[0] == "PASS"


def test_an_empty_comparison_is_inconclusive_not_a_pass():
    assert noninferiority([], 0.03)[0] == "INCONCLUSIVE"


def test_a_slice_large_enough_can_still_reach_a_verdict():
    """The guard must not make the gate useless: a clean win on 200 items passes."""
    pairs = [(1.0, 1.0)] * 190 + [(0.0, 1.0)] * 10
    assert noninferiority(pairs, 0.03, iters=3000)[0] == "PASS"


# ── C3: incomplete is not reversed ───────────────────────────────────────────

@pytest.mark.parametrize("gold,pred", [
    ("阴阳两虚", "阴虚"), ("寒热错杂", "寒证"), ("表里同病", "里证"), ("上热下寒", "热证"),
])
def test_a_compound_pattern_is_not_a_polarity_reversal(gold, pred):
    """`critical_error_rate` is meant to count the error that sends a cold
    pattern a cooling formula. A gold that contains both poles cannot be
    reversed by naming one of them — that is an incomplete answer. These four
    are among the commonest syndrome names in the corpus, so counting them
    inflated the headline rate."""
    it = Item("t", "b", "task", "fill", "p", gold)
    s, detail = score(it, pred)
    assert not detail.get("critical"), f"{pred} for {gold} was scored as a reversal"


@pytest.mark.parametrize("gold,pred", [("寒证", "热证"), ("虚证", "实证"), ("表证", "里证")])
def test_a_true_reversal_is_still_critical(gold, pred):
    it = Item("t", "b", "task", "fill", "p", gold)
    _, detail = score(it, pred)
    assert detail.get("critical"), f"{pred} for {gold} must stay a reversal"


# ── C4: partial-credit tasks get a real p-value ──────────────────────────────

def test_partial_credit_p_values_are_not_sentinels():
    """They used to be exactly 0.0 or 1.0. Benjamini–Hochberg always admits 0.0
    and never admits 1.0, so the multiplicity correction the README advertises
    did nothing at all for fill and struct tasks."""
    p_same = bootstrap_asl([(0.5, 0.5)] * 200, iters=2000)
    p_drop = bootstrap_asl([(0.8, 0.2)] * 60 + [(0.5, 0.5)] * 140, iters=2000)
    assert p_same == 1.0
    assert 0.0 < p_drop < 0.05
    assert p_drop >= 1.0 / 2000, "a bootstrap cannot resolve a p below its own resolution"


def test_the_p_value_moves_with_the_evidence():
    weak = bootstrap_asl([(0.5, 0.4)] * 5 + [(0.5, 0.6)] * 5 + [(0.5, 0.5)] * 40, iters=2000)
    strong = bootstrap_asl([(0.9, 0.1)] * 50, iters=2000)
    assert weak > strong


# ── C5: a tagged answer stays an answer without the sentinel ─────────────────

def _mcq() -> Item:
    return Item("t", "b", "task", "mcq", "p", "A", options={"A": "一", "B": "二"})


@pytest.mark.parametrize("raw", [
    "【答案】: A <eoa>",
    "【答案】: A",
    "【答案】: A\n解析：选 A ，而 B 不对。",
    "【答案】: A\n（注意 C 项干扰）",
])
def test_the_answer_line_is_read_as_the_answer(raw):
    """With re.S and no <eoa>, the non-greedy group ran to end of string, so the
    "answer line" became the whole response and any later A–E letter made it
    unparseable. Two responses differing only by a sentinel were treated
    completely differently, and `format_failure_rate` — the metric that is
    supposed to separate "won't follow format" from "doesn't know" — counted
    responses that did follow the format."""
    assert extract(_mcq(), raw) == "A"


def test_genuine_indecision_is_still_a_format_failure():
    """The fix must not start guessing: two letters on the answer line means the
    model did not commit."""
    assert extract(_mcq(), "【答案】: A 或 B <eoa>") is None


def test_struct_json_spanning_several_lines_still_parses():
    """Line-anchoring the tag must not break the struct path, which falls back
    to searching the whole response for a JSON object."""
    it = Item("t", "b", "task", "struct", "p", {"疾病名称": "感冒"})
    raw = '【答案】:\n{\n  "疾病名称": "感冒"\n}\n<eoa>'
    assert extract(it, raw) == {"疾病名称": "感冒"}


# ── C6 / C7: the planning helpers must use the arguments they are given ──────

def test_cluster_mean_ci_refuses_a_level_it_cannot_honour():
    """It accepted `level` and ignored it, returning a 95% interval labelled
    whatever the caller asked for. The t table here is 95% only."""
    with pytest.raises(ValueError):
        cluster_mean_ci([1.0, 0.0, 1.0], None, 0.99)
    cluster_mean_ci([1.0, 0.0, 1.0], None, 0.95)   # the supported case still works


def test_sample_size_responds_to_alpha_and_power():
    """A two-branch lookup mapped every non-default alpha to the same z, so
    alpha=0.10 (fewer items needed) and alpha=0.01 (more) both returned 1745,
    and power=0.50 returned the power-0.90 answer."""
    n = paired_n_for_noninferiority
    assert n(0.03, alpha=0.10) < n(0.03, alpha=0.05) < n(0.03, alpha=0.01)
    assert n(0.03, power=0.50) < n(0.03, power=0.80) < n(0.03, power=0.90) < n(0.03, power=0.95)
    assert n(0.03) == n(0.03, alpha=0.05, power=0.80), "the defaults must not move"


# ── C8: the cache is not written when it was switched off ────────────────────

def test_no_cache_does_not_populate_the_cache(tmp_path, monkeypatch):
    """`selfcheck` exists to measure re-run variance with the cache out of the
    way. Writing anyway meant the next cached run inherited a self-check
    response, and the noise floor it had just measured became unrepeatable."""
    from tcm_eval import runner
    monkeypatch.setattr(runner, "CACHE_DIR", tmp_path / "cache")
    from tcm_eval.providers import Provider
    from tcm_eval.providers import replay_key
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key("hello"): {"raw": "【答案】: A <eoa>"}})
    runner._ask(prov, "hello", None, use_cache=False)
    assert not (tmp_path / "cache").exists() or not list((tmp_path / "cache").rglob("*.json"))
    runner._ask(prov, "hello", None, use_cache=True)
    assert list((tmp_path / "cache").rglob("*.json")), "a cached run must still write"


def test_a_truncated_cache_file_cannot_be_produced_by_a_normal_write(tmp_path, monkeypatch):
    """The write goes to a temp file and is renamed into place, so an interrupt
    leaves either the old entry or the new one — never half a JSON document that
    the next run hits as a decode error and records as a provider failure,
    quietly shrinking the slice."""
    from tcm_eval import runner
    monkeypatch.setattr(runner, "CACHE_DIR", tmp_path / "cache")
    from tcm_eval.providers import Provider, replay_key
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key("x"): {"raw": "ok"}})
    runner._ask(prov, "x", None, use_cache=True)
    files = list((tmp_path / "cache").rglob("*"))
    assert all(not f.name.endswith(".tmp") for f in files), "a temp file was left behind"
    for f in files:
        if f.is_file():
            json.loads(f.read_text(encoding="utf-8"))   # must be complete JSON
