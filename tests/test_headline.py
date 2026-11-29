# -*- coding: utf-8 -*-
"""一句话结论（headline）：给不看指标表的人听的大白话。

要求（她提的）：结论页要有「一句话概括」。
写作纪律：
  * 不猜、不修辞——只把判定结果翻译成人话
  * 必须区分「不合格」与「判不了」（前者是问题，后者是缺信息）
  * 红线命中时要说清「一票否决」，否则用户会以为补几项就能过
  * PASS 时必须带上边界：说法合规 ≠ 产品有效
"""
from __future__ import annotations

import pytest

from tcm_eval import rubric

FULL = {
    "product": "测试产品", "food_medicine_items": ["山药", "枸杞子"],
    "declares_ratio": True, "declares_constitution": True, "declares_caution": True,
    "declares_packaging": True, "declares_usage": True, "disclaimer_present": True,
    "declares_production": True, "declares_maker": True, "declares_recipe_source": True,
    "evidence_level": "团体标准", "efficacy_claim": False,
    "manual": {k: "pass" for k in
               ("S1", "S2", "S3", "S4", "S5", "S6", "E1", "E3", "C4", "C5", "C6", "K4", "V1")},
}


def _h(**over):
    return rubric.headline(rubric.evaluate(dict(FULL, **over)))


def test_pass_says_compliant_and_admits_the_boundary():
    h = _h()
    assert "合规" in h
    assert "不代表产品有效" in h or "不代表" in h


def test_red_line_says_one_vote_veto():
    h = _h(efficacy_claim=True)
    assert "红线" in h and "一票否决" in h
    assert "先" in h                     # 给出可执行动作


def test_fail_names_what_is_wrong():
    h = _h(declares_ratio=False, declares_usage=False)
    r = rubric.evaluate(dict(FULL, declares_ratio=False, declares_usage=False))
    assert r["verdict"] == "FAIL"
    assert "不合规" in h or "不合格" in h
    assert "比例" in h or "食用方法" in h   # 点名具体项，不是干说「有 N 项」


def test_inconclusive_distinguishes_missing_info_from_failure():
    r = rubric.evaluate({"efficacy_claim": False})
    h = rubric.headline(r)
    assert r["verdict"] == "INCONCLUSIVE"
    assert "判不了" in h
    assert "不是不合格" in h or "信息不足" in h
    assert "补齐" in h or "补" in h


def test_headline_is_one_line_and_short():
    for kw in ({}, {"efficacy_claim": True}, {"declares_ratio": False}):
        h = rubric.headline(rubric.evaluate(dict(FULL, **kw)))
        assert len(h) <= 120, h
        assert "\n" not in h


def test_markdown_report_contains_headline():
    res = rubric.evaluate(dict(FULL))
    res["headline"] = rubric.headline(res)
    md = rubric.render_markdown(res)
    assert res["headline"] in md
    assert md.index(res["headline"]) < md.index("## 指标")   # 结论在最前面
