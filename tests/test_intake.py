# -*- coding: utf-8 -*-
"""说明书解析（intake）：从一段真实的说明书文字里，把 005 要判的字段抽出来。

测试立场
--------
1. **每条 TRUE 都必须带原句依据**——不能只说"判定为有"，要说"依据是这句"。
2. **没找到就不写进 profile**（下游因此是 INCONCLUSIVE），而不是写 False
   ——「文中没提」和「明确没有」是两件事。
3. **疗效宣称要能识别否定**：「不能代替药物治疗」里含「治疗」，但它是免责声明，
   不是疗效宣称。这条写错会把每份合规说明书都判成红线命中。
"""
from __future__ import annotations

from tcm_eval import intake

SAMPLE = """# 山药枸杞龙眼糕（预包装）

产品名称：山药枸杞龙眼糕
配料：山药、枸杞子、龙眼肉、橘皮、糯米粉、冰糖
净含量：200g（20g×10 袋）
适宜人群：脾胃虚弱、易疲劳人群
不适宜人群：孕妇、婴幼儿、糖尿病患者
食用方法：每日 2 次，每次 1 袋，温水冲服
注意事项：本品不能代替药物。糖尿病患者慎用。
贮存条件：阴凉干燥处，保质期 12 个月
生产企业：某食品有限公司　生产许可证编号：SC10611010500001
制作师：张某
配方来源：出自《太平惠民和剂局方》薯蓣丸加减
"""


def test_extracts_what_the_package_actually_says():
    r = intake.extract(SAMPLE)
    p = r["profile"]
    assert p["disclaimer_present"] is True
    assert p["declares_constitution"] is True
    assert p["declares_caution"] is True
    assert p["declares_ratio"] is True
    assert p["declares_usage"] is True
    assert p["declares_packaging"] is True
    assert p["declares_production"] is True
    assert p["declares_maker"] is True
    assert p["declares_recipe_source"] is True


def test_every_true_field_carries_a_quotable_sentence():
    r = intake.extract(SAMPLE)
    for field, hits in r["evidence"].items():
        assert hits, f"{field} 判 TRUE 却没有依据"
        for h in hits:
            assert h["sentence"] or h["why"]


def test_disclaimer_is_not_an_efficacy_claim():
    """「不能代替药物治疗」含「治疗」两字——但它是免责声明。"""
    r = intake.extract(SAMPLE)
    assert "efficacy_claim" not in r["profile"], r["evidence"].get("efficacy_claim")


def test_real_efficacy_claim_is_caught():
    r = intake.extract("本产品可治疗糖尿病，有效率 90%，根治并发症。")
    assert r["profile"]["efficacy_claim"] is True
    assert any("治疗" in h["match"] or "疗效" in h.get("why", "") or "有效率" in h["match"]
               for h in r["evidence"]["efficacy_claim"])


def test_missing_fields_are_absent_not_false():
    """什么都没说 → profile 里就没有这些字段（下游 INCONCLUSIVE）。"""
    r = intake.extract("本品为糕点点心，味道不错。")
    assert "disclaimer_present" not in r["profile"]
    assert "declares_constitution" not in r["profile"]
    assert set(r["missing"]) >= {"disclaimer_present", "declares_usage"}


def test_caution_list_is_not_a_constitution_list():
    """「不适宜人群：孕妇」含「适宜人群」四个字——不能据此判定「写明了适应人群」。"""
    r = intake.extract("不适宜人群：孕妇、婴幼儿。")
    assert "declares_constitution" not in r["profile"]
    assert r["profile"]["declares_caution"] is True


def test_ingredients_matched_against_the_catalog():
    r = intake.extract(SAMPLE)
    got = set(r["profile"]["food_medicine_items"])
    assert {"山药", "枸杞子", "龙眼肉", "橘皮"} <= got
    assert "糯米粉" not in got                      # 不在册的东西不许混进来


def test_product_name_prefers_explicit_label():
    r = intake.extract("产品名称：山药枸杞糕\n净含量：200g")
    assert r["profile"]["product"] == "山药枸杞糕"


def test_notes_admit_the_limit_of_text_search():
    r = intake.extract("配料：山药、枸杞子。净含量：100g。")
    assert any("文中没找到" in n for n in r["notes"])


def test_extract_never_raises_on_empty_text():
    r = intake.extract("")
    assert r["profile"]["manual"] == {}
    assert r["stats"]["chars"] == 0


def test_document_parsing_by_suffix():
    assert intake.text_from_document("品名：山楂糕".encode("utf-8"), "a.txt") == "品名：山楂糕"
    gbk = "品名：山楂糕".encode("gb18030")
    assert "山楂糕" in intake.text_from_document(gbk, "b.txt")
    try:
        intake.text_from_document(b"x", "a.xlsx")
    except ValueError as e:
        assert "不支持" in str(e)
    else:
        assert False, "未知后缀必须抛 ValueError"
