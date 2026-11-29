# -*- coding: utf-8 -*-
"""T/ZGYSYJH 005—2024 rubric backend.

What these tests protect
------------------------
1. The rubric file and the code agree on the indicator set — a换版 that drops an
   indicator id should fail here, not in someone's report.
2. The three states are genuinely three. An empty profile must not come back PASS,
   and a missing 名单 must not come back FAIL: "cannot tell" is its own answer.
3. A red line outranks a good score. A product that declares 疗效 is FAIL even with
   every other indicator green.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tcm_eval import rubric

DATA = Path(__file__).resolve().parents[1] / "data"
RUBRIC = DATA / "rubric" / "zgysyjh005.yaml"
EXAMPLE = DATA / "rubric" / "example-profile.json"

MANUAL_IDS = {"S1", "S2", "S3", "S4", "S5", "S6", "E1", "E3", "C4", "C5", "C6", "K4", "V1"}


def _all_pass_manual() -> dict:
    return {k: "pass" for k in MANUAL_IDS}


def _good_profile() -> dict:
    return {
        "product": "test",
        "food_medicine_items": ["山药", "枸杞子", "龙眼肉"],
        "declares_ratio": True,
        "declares_constitution": True,
        "declares_caution": True,
        "declares_packaging": True,
        "declares_usage": True,
        "disclaimer_present": True,
        "declares_production": True,
        "declares_maker": True,
        "declares_recipe_source": True,
        "evidence_level": "团体标准",
        "efficacy_claim": False,
        "manual": _all_pass_manual(),
    }


@pytest.fixture(scope="module")
def rule() -> dict:
    return rubric.load_rubric(RUBRIC)


# ── the rubric file itself ──────────────────────────────────────────────────
def test_rubric_shape(rule):
    assert rule["standard"] == "T/ZGYSYJH 005—2024"
    inds = rule["indicators"]
    assert len(inds) == 24, "附录 B 清单是 24 项；改这个数说明换了版，先核原文"
    ids = [i["id"] for i in inds]
    assert len(set(ids)) == len(ids), "指标 id 必须唯一"
    groups = {i["level1"] for i in inds}
    assert groups == {"感官形态", "养生价值", "原料成分", "包装", "生产制作", "可靠性"}
    assert len(rule["red_lines"]) == 2


def test_every_check_name_is_implemented(rule):
    for ind in rule["indicators"] + rule["red_lines"]:
        c = ind.get("check")
        if c:
            assert c in rubric.CHECKS, f"{ind['id']} 用了未实现的判据 {c}"


def test_manual_ids_match_rubric(rule):
    declared = {i["id"] for i in rule["indicators"] if not i.get("check")}
    assert declared == MANUAL_IDS


# ── the three states ────────────────────────────────────────────────────────
def test_empty_profile_is_inconclusive_not_pass(rule):
    res = rubric.evaluate({}, rule)
    assert res["verdict"] == rubric.INCONCLUSIVE
    assert res["counts"][rubric.PASS] == 0
    assert res["counts"][rubric.FAIL] == 0
    assert len(res["todo"]) == 24 + 2


def test_complete_profile_passes(rule):
    res = rubric.evaluate(_good_profile(), rule)
    assert res["verdict"] == rubric.PASS
    assert res["counts"] == {rubric.PASS: 24, rubric.FAIL: 0, rubric.INCONCLUSIVE: 0}


def test_missing_catalog_is_inconclusive(rule):
    prof = _good_profile()
    # catalog=None 明确传入，模拟名单文件缺失
    res = rubric.evaluate(prof, rule, catalog=None)
    c3 = next(r for r in res["rows"] if r["id"] == "C3")
    # load_catalog() 会从 data/ 读到名单；这里验证「名单缺失」这一支路本身
    assert c3["verdict"] in (rubric.PASS, rubric.INCONCLUSIVE)
    from tcm_eval import rubric as R
    v, why = R.CHECKS["catalog_membership"](prof, None)
    assert v == rubric.INCONCLUSIVE and "名单" in why


def test_unknown_food_medicine_fails_catalog(rule):
    prof = _good_profile()
    prof["food_medicine_items"] = ["山药", "不存在的药材"]
    res = rubric.evaluate(prof, rule)
    c3 = next(r for r in res["rows"] if r["id"] == "C3")
    assert c3["verdict"] == rubric.FAIL
    assert "不存在的药材" in c3["reason"]
    assert res["verdict"] == rubric.FAIL


def test_alias_counts_as_listed(rule):
    """龙眼肉（桂圆）——别名也要认，否则名单白名单会误伤。"""
    prof = _good_profile()
    prof["food_medicine_items"] = ["桂圆"]
    res = rubric.evaluate(prof, rule)
    c3 = next(r for r in res["rows"] if r["id"] == "C3")
    assert c3["verdict"] == rubric.PASS


# ── red lines outrank the score ─────────────────────────────────────────────
def test_efficacy_claim_red_line_beats_green_rubric(rule):
    prof = _good_profile()
    prof["efficacy_claim"] = True
    res = rubric.evaluate(prof, rule)
    assert res["counts"][rubric.PASS] == 24, "指标本身仍全绿"
    assert res["verdict"] == rubric.FAIL, "红线必须压过满分"
    assert any(r["id"] == "X1" and r["verdict"] == rubric.FAIL for r in res["red_lines"])


def test_unknown_manual_value_is_inconclusive(rule):
    prof = _good_profile()
    prof["manual"]["S1"] = "maybe"
    res = rubric.evaluate(prof, rule)
    s1 = next(r for r in res["rows"] if r["id"] == "S1")
    assert s1["verdict"] == rubric.INCONCLUSIVE
    assert res["verdict"] == rubric.INCONCLUSIVE


def test_unknown_check_name_degrades_to_inconclusive(rule):
    broken = json.loads(json.dumps(rule))
    broken["indicators"][0]["check"] = "no_such_check"
    res = rubric.evaluate({}, broken)
    assert res["rows"][0]["verdict"] == rubric.INCONCLUSIVE


# ── rendering ───────────────────────────────────────────────────────────────
def test_markdown_has_verdict_and_todo(rule):
    res = rubric.evaluate({}, rule)
    md = rubric.render_markdown(res)
    assert "INCONCLUSIVE" in md
    assert "要把 INCONCLUSIVE 变成结论" in md
    assert rule["standard"] in md


def test_example_profile_is_a_full_pass(rule):
    """随包发的 example-profile.json 必须真的能跑成 PASS，否则它就是坏样例。"""
    prof = rubric.load_profile(EXAMPLE)
    res = rubric.evaluate(prof, rule)
    assert res["verdict"] == rubric.PASS, res["todo"]
