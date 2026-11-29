# -*- coding: utf-8 -*-
"""提示档位（zero / fewshot / cot）：三种问法，不是三个答案。

要求：
  * `zero` 必须与历史提示**逐字节相同** —— 否则已提交的基线悄悄失效，
    而它看起来只是"分数变了"。所以 `zero` 直接返回同一个对象，并在此钉住 hash。
  * few-shot 的示例**不许来自被测题库** —— 那等于把答案递给模型，
    分数虚高且与别人不可比。这条在加载时断言，不靠人记。
  * 一档一跑，绝不把两种问法混进同一个分数。
"""
from __future__ import annotations

import hashlib

import pytest

from tcm_eval import datasets, report
from tcm_eval.datasets import DatasetError, Item


def _sha(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]


def _items(tasks=("TCM_ED_A",), limit=4):
    return datasets.load("mtcmb", list(tasks), limit, 0, False)


# ── zero 是不动的那个 ────────────────────────────────────────────────────────

def test_zero_variant_returns_the_same_objects():
    items = _items()
    assert datasets.apply_prompt_variant(items, "zero") is items


@pytest.mark.parametrize("iid,want", [
    ("mtcmb:TCM_ED_A:1", "b5959ec9926c3f1f"),
    ("mtcmb:TCM_ED_A:500", "a53dd3e77a4ebcd5"),
    ("mtcmb:TCM_ED_B:1", "3106d2672c941b65"),
    ("mtcmb:TCM_SE_B:1", "1f12b54a042908db"),
])
def test_zero_prompt_hashes_are_pinned(iid, want):
    """If this fails, the default question shape changed and every committed run
    is now incomparable. Bumping the pin is allowed — silently is not."""
    by_id = {it.id: it for it in datasets.load("mtcmb", ["TCM_ED_A", "TCM_ED_B", "TCM_SE_B"],
                                               None, 0, False)}
    assert _sha(by_id[iid].prompt) == want


# ── 另外两档 ────────────────────────────────────────────────────────────────

def test_fewshot_adds_examples_and_keeps_the_item_body():
    items = _items()
    out = datasets.apply_prompt_variant(items, "fewshot")
    assert len(out) == len(items)
    for before, after in zip(items, out):
        body = before.prompt.partition("\n\n")[2]
        assert after.prompt.endswith(body)          # the question itself is untouched
        assert "示例1：" in after.prompt and "示例2：" in after.prompt
        assert _sha(after.prompt) != _sha(before.prompt)
        assert after.meta["prompt_variant"] == "fewshot"
        assert after.id == before.id and after.answer == before.answer


def test_cot_shows_reasoning_that_fewshot_does_not():
    cot = datasets.apply_prompt_variant(_items(), "cot")
    few = datasets.apply_prompt_variant(_items(), "fewshot")
    assert "推理：" in cot[0].prompt
    assert "推理：" not in few[0].prompt
    assert cot[0].prompt != few[0].prompt


def test_unknown_variant_is_refused():
    with pytest.raises(DatasetError, match="unknown prompt variant"):
        datasets.apply_prompt_variant(_items(), "chain-of-thought")


def test_a_task_without_a_template_is_refused_not_guessed():
    items = datasets.load("mtcmb", ["TCM_PR"], 2, 0, False)
    with pytest.raises(DatasetError, match="--tasks"):
        datasets.apply_prompt_variant(items, "fewshot")


# ── 示例不许来自题库 ────────────────────────────────────────────────────────

def test_an_example_taken_from_the_bank_stops_the_load():
    stem = datasets.variant_example_stems()[0]
    fake = Item("mtcmb:TCM_ED_A:999", "mtcmb", "TCM_ED_A", "mcq",
                f"{datasets.MCQ_INSTRUCTION}\n\n{stem}。\nA. 甲  B. 乙", "A")
    with pytest.raises(DatasetError, match="overlaps bank item"):
        datasets.assert_examples_not_in_bank([fake])


def test_the_shipped_examples_do_not_overlap_the_real_bank():
    # The whole ED_A/ED_B/SE_B bank: 6,050 items. If a hand-written example ever
    # collides with one, this fails here instead of inflating a published score.
    datasets.assert_examples_not_in_bank(
        datasets.load("mtcmb", ["TCM_ED_A", "TCM_ED_B", "TCM_SE_B"], None, 0, False))


# ── 跨档比较必须警告 ────────────────────────────────────────────────────────

def test_comparing_across_variants_warns_about_question_shape():
    w = report._variant_warning({"prompt_variant": "cot"}, {"prompt_variant": "zero"})
    assert w and "Different question shapes" in w


def test_missing_variant_field_reads_as_zero():
    assert report._variant_warning({}, {"prompt_variant": "zero"}) is None
    assert report._variant_warning({"prompt_variant": "cot"}, {}) is not None


# ── bare / bare_cot：对标论文的那个零样本形状 ────────────────────────────────

def test_bare_removes_the_analysis_request_and_nothing_else():
    """我们与论文同题不同分，差的就是这一句「先简要分析」。"""
    zero = _items()[0].prompt
    bare = datasets.apply_prompt_variant(_items(), "bare")[0].prompt
    assert "先简要分析" in zero and "先简要分析" not in bare
    assert "不要写分析过程" in bare
    # 指令之外（题干、选项）一个字不动
    assert zero.partition("\n\n")[2] == bare.partition("\n\n")[2]


def test_bare_cot_forbids_explanation_but_shows_reasoning():
    """论文的 CoT 就是这样：指令说别解释，示例却在推理，模型照抄示例。"""
    items = _items()
    p = datasets.apply_prompt_variant(items, "bare_cot")[0].prompt
    assert "不要解释答案" in p
    assert "推理：" in p
    assert "先简要分析" not in p
    # 题干原样留在后面
    assert p.endswith(items[0].prompt.partition("\n\n")[2])


def test_every_variant_produces_a_distinct_prompt():
    outs = {}
    for v in datasets.PROMPT_VARIANTS:
        outs[v] = _sha(datasets.apply_prompt_variant(_items(), v)[0].prompt)
    assert len(set(outs.values())) == len(datasets.PROMPT_VARIANTS), outs


def test_leak_guard_covers_the_new_heads_too():
    """六个示例（fewshot 2 + cot 2 + bare_cot 2）都要查，漏一个就等于没查。"""
    stems = datasets.variant_example_stems()
    assert len(stems) == 6
    fake = Item("mtcmb:TCM_ED_A:998", "mtcmb", "TCM_ED_A", "mcq",
                f"{datasets.MCQ_INSTRUCTION}\n\n{stems[-1]}。\nA. 甲  B. 乙", "A")
    with pytest.raises(DatasetError, match="overlaps bank item"):
        datasets.assert_examples_not_in_bank([fake])
