# -*- coding: utf-8 -*-
"""Scoring is the one module whose output must never drift silently: a regression
gate is only trustworthy if the same (item, response) always yields the same
score, and only *useful* if no constant answer can beat it."""
import pytest

from tcm_eval.datasets import Item
from tcm_eval.scoring import extract, polarity_conflict, score


def mcq(answer="B", **meta):
    return Item("t:1", "t", "task", "mcq", "prompt", answer, meta=meta)


def multi(answer=None):
    return Item("t:4", "t", "task", "mcq_multi", "prompt", answer or ["A", "C"])


def fill(answer="桂枝汤"):
    return Item("t:2", "t", "task", "fill", "prompt", answer)


def struct(answer=None):
    return Item("t:3", "t", "task", "struct", "prompt",
                answer or {"疾病名称": "感冒", "病位证素": "表、肺"})


# ── extraction ───────────────────────────────────────────────────────────────

@pytest.mark.parametrize("raw,want", [
    ("分析若干。\n【答案】: B <eoa>", "B"),
    ("【答案】：B<eoa>", "B"),
    ("【答案】 B", "B"),
    ("一通分析之后最后选 B", "B"),
    ("先说 A 再说 B，【答案】: C <eoa>", "C"),   # the tag wins over earlier letters
])
def test_mcq_extraction(raw, want):
    assert extract(mcq(), raw) == want


def test_mcq_extraction_gives_up_cleanly():
    assert extract(mcq(), "我不知道，没有字母。") is None
    assert extract(mcq(), "") is None


def test_an_uncommitted_answer_is_not_guessed_for_the_model():
    """v0.1 took the last letter it could find, so "既不是 A 也不是 B" scored as B
    — a wrong answer with a 1-in-5 chance of being right. Silence is the honest
    reading, and it shows up in the format-failure count instead."""
    assert extract(mcq(), "【答案】: 既不是 A 也不是 B <eoa>") is None


def test_numbered_answer_style():
    assert extract(mcq(answer_style="number"), "【答案】: [3] <eoa>") == "3"


def test_multi_answer_extraction_keeps_the_whole_set():
    assert extract(multi(), "【答案】: A C <eoa>") == ["A", "C"]
    assert extract(multi(), "【答案】: ACD <eoa>") is None    # no word breaks: not parseable


def test_struct_extraction_parses_json():
    raw = '【答案】: {"疾病名称": "感冒", "病位证素": "表、肺"} <eoa>'
    assert extract(struct(), raw) == {"疾病名称": "感冒", "病位证素": "表、肺"}


def test_struct_extraction_survives_prose_around_json():
    raw = '思考过程……\n{"疾病名称": "感冒", "病位证素": "表"}\n以上。'
    assert extract(struct(), raw)["疾病名称"] == "感冒"


def test_struct_extraction_rejects_broken_json():
    assert extract(struct(), "【答案】: {不是 JSON} <eoa>") is None


# ── the anti-gaming property ─────────────────────────────────────────────────

def test_structured_scoring_cannot_be_farmed_by_listing_everything():
    """The v0.1 scorer was |gold ∩ pred| / |gold| — pure recall. A model that
    dumps every syndrome element it knows scored a perfect 1.000 on every case,
    which made the benchmark beatable by one constant string. Macro-F1 makes
    padding cost something."""
    gold = {"疾病名称": "感冒", "病位证素": "表、肺", "病性证素": "风、寒"}
    kitchen_sink = {"疾病名称": "感冒、咳嗽、哮病、喘证、肺胀",
                    "病位证素": "表、里、肺、脾、肝、肾、心、胃、胆",
                    "病性证素": "风、寒、暑、湿、燥、火、气虚、血虚、阴虚、阳虚、痰、瘀"}
    s, _ = score(struct(gold), kitchen_sink)
    assert s < 0.45, "listing every option must not score like knowing the answer"

    exact, _ = score(struct(gold), dict(gold))
    assert exact == pytest.approx(1.0)


def test_multi_answer_scoring_cannot_be_farmed_by_selecting_everything():
    s, d = score(multi(["A", "C"]), ["A", "B", "C", "D", "E"])
    assert s == pytest.approx(2 / 5)
    assert d["exact_set_match"] == 0.0
    assert d["count_delta"] == 3

    s, d = score(multi(["A", "C"]), ["A", "C"])
    assert s == 1.0 and d["exact_set_match"] == 1.0


# ── polarity: the errors that change the treatment ───────────────────────────

@pytest.mark.parametrize("gold,pred", [
    ("寒证", "热证"), ("虚证", "实证"), ("表证", "里证"),
    ("寒证", "非寒证"), ("阴虚", "阳虚"),
])
def test_polarity_conflicts_are_detected(gold, pred):
    assert polarity_conflict(gold, pred)


def test_unrelated_answers_are_not_polarity_conflicts():
    assert not polarity_conflict("桂枝汤", "麻黄汤")
    assert not polarity_conflict("风寒束表", "风寒袭表")


def test_negating_the_gold_earns_nothing_not_half():
    """"非寒证" contains "寒证", so the old substring rule paid 0.5 for a flat
    contradiction. Reversing cold and heat reverses the treatment principle."""
    s, d = score(fill("寒证"), "非寒证")
    assert s == 0.0
    assert d.get("critical") is True


def test_polarity_error_inside_a_structured_field_zeroes_that_field():
    gold = {"病性证素": "寒", "病位证素": "表"}
    s, d = score(struct(gold), {"病性证素": "热", "病位证素": "表"})
    assert d["field_f1"]["病性证素"] == 0.0
    assert "病性证素" in d["critical"]
    assert s == pytest.approx(0.5)


# ── ordinary scoring ─────────────────────────────────────────────────────────

def test_mcq_scoring_is_case_insensitive():
    assert score(mcq("B"), "b")[0] == 1.0
    assert score(mcq("B"), "C")[0] == 0.0


def test_no_answer_scores_zero_and_is_flagged_as_a_format_failure():
    s, detail = score(mcq(), None)
    assert s == 0.0
    assert detail["reason"] == "no_answer_extracted"
    assert detail["format_failure"] is True


@pytest.mark.parametrize("pred,want", [
    ("桂枝汤", 1.0),
    ("桂枝汤。", 1.0),
    (" 桂 枝 汤 ", 1.0),
    ("桂枝汤加减", 0.5),                       # a hedge around the right answer
    ("麻黄汤", 0.0),
])
def test_fill_scoring(pred, want):
    assert score(fill(), pred)[0] == want


def test_fill_refuses_credit_for_burying_the_gold_in_an_essay():
    """Half credit for containment is only defensible while the extra text is
    small. A paragraph that happens to mention 桂枝汤 has not answered."""
    essay = "桂枝汤" + "、".join(["麻黄汤", "小柴胡汤", "银翘散", "白虎汤", "四君子汤"])
    assert score(fill(), essay)[0] == 0.0


def test_struct_scoring_is_macro_f1_over_fields():
    gold = {"疾病名称": "感冒", "病位证素": "表、肺"}
    s, d = score(struct(gold), {"疾病名称": "感冒", "病位证素": "表"})
    assert d["field_f1"]["疾病名称"] == 1.0
    assert d["field_f1"]["病位证素"] == pytest.approx(2 / 3, abs=1e-4)   # P=1, R=0.5
    assert s == pytest.approx(5 / 6, abs=1e-4)


def test_struct_scoring_rejects_non_dict():
    assert score(struct(), "感冒")[0] == 0.0


# ── the property that matters most ───────────────────────────────────────────

def test_scoring_is_deterministic():
    """Same input, same output — 100 times. A flaky scorer makes every
    regression report meaningless."""
    it, raw = mcq("B"), "分析。\n【答案】: B <eoa>"
    first = score(it, extract(it, raw))
    for _ in range(100):
        assert score(it, extract(it, raw)) == first


# ── the benchmark's own prescription metric, printed beside ours ─────────────
#
# PR is the one task where our number and a paper's number are computed by
# different formulas, so both are now recorded per item. These tests pin the
# arithmetic (MTCMB's task2_score is verbatim upstream) and pin the difference
# between the two rulers to *spelling*, which is the only thing it may measure.

def prescription(answer=None):
    return Item("t:5", "t", "task", "set", "prompt", answer or ["桂枝", "白芍"])


def test_task2_matches_upstream_formula_on_a_plain_case():
    _, d = score(prescription(["桂枝", "白芍"]), ["桂枝", "白芍", "甘草", "生姜"])
    # hit 2, union 4 → Jaccard .5 · P .5 R 1 → F1 2/3 · size 1-2/4 = .5
    assert d["task2_official"] == pytest.approx(round((0.5 + 2 / 3 + 0.5) / 3, 4))
    assert d["task2_normalised"] == d["task2_official"]  # nothing to normalise


def test_task2_difference_between_rulers_is_spelling_not_prescribing():
    # 「附子（制）」 is the pharmacopoeia form of 附子. Predicted as 附子 it is the
    # same herb; the benchmark's raw-string ruler cannot see that, ours can.
    _, d = score(prescription(["附子（制）"]), ["附子"])
    assert d["task2_official"] == pytest.approx(round((0 + 0 + 1.0) / 3, 4))
    assert d["task2_normalised"] == pytest.approx(1.0)


def test_task2_is_recorded_only_on_prescriptions():
    _, d = score(mcq(), "B")
    assert "task2_official" not in d and "task2_normalised" not in d


def test_task2_never_moves_the_score_the_gate_uses():
    # Same item, same answer: the alias fix lifts our score to 1.0 while the
    # benchmark's raw ruler stays at a third. That is the gap being recorded,
    # and it must not touch the number the gate compares.
    s, d = score(prescription(["附子（制）"]), ["附子"])
    assert s == pytest.approx(1.0)
    assert d["task2_official"] < 0.5
    # A partial prescription: our F1 and its task2 differ by construction.
    s2, d2 = score(prescription(["桂枝", "白芍"]), ["桂枝", "白芍", "甘草", "生姜"])
    assert s2 == pytest.approx(2 / 3, abs=1e-4)
    assert d2["task2_normalised"] != pytest.approx(s2)


def _pr_row(official, normalised):
    return {"bench": "mtcmb", "task": "TCM_PR", "score": 0.2, "kind": "set",
            "pred": [], "format_failure": False,
            "task2_official": official, "task2_normalised": normalised}


def test_summary_averages_task2_per_task_and_skips_rows_without_it():
    from tcm_eval.runner import summarize
    rows = [_pr_row(0.6, 0.5), _pr_row(0.4, 0.3),
            # A row written before this field existed carries no task2; it must
            # be left out of the mean rather than counted as 0.0.
            {"bench": "mtcmb", "task": "TCM_PR", "score": 0.9, "kind": "set",
             "pred": [], "format_failure": False}]
    s = summarize(rows)
    assert s["task2"]["mtcmb/TCM_PR"]["n"] == 2
    assert s["task2"]["mtcmb/TCM_PR"]["official"] == pytest.approx(0.5)
    assert s["task2"]["mtcmb/TCM_PR"]["normalised"] == pytest.approx(0.4)
    # The second ruler must not leak into the gate's overall.
    assert s["overall"] == pytest.approx((0.2 + 0.2 + 0.9) / 3, abs=1e-3)


def test_summary_has_no_task2_block_when_no_prescriptions_were_scored():
    from tcm_eval.runner import summarize
    s = summarize([{"bench": "mtcmb", "task": "TCM_ED_A", "score": 1.0, "kind": "mcq",
                    "pred": "A", "format_failure": False}])
    assert s["task2"] == {}
