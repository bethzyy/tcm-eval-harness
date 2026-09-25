# -*- coding: utf-8 -*-
"""Deterministic answer extraction and scoring.

Every score here is reproducible byte-for-byte, which is what a regression gate
needs. Three things changed in v0.3 after review, all of them because the v0.1
scorer could be gamed or was medically wrong:

1. **Structured diagnosis was pure recall.** ``len(gold & pred) / len(gold)``
   means a model that lists every syndrome element it knows scores 1.000 on
   every case. The benchmark was beatable by a constant string. It is macro-F1
   now, so padding costs precision.

2. **Fill-in gave half credit for any substring relation.** "非寒证" contains
   "寒证", so a flat negation of the right answer earned 0.5. In TCM a reversed
   direction (cold/heat, deficiency/excess, exterior/interior) changes the
   treatment from warming to cooling, so it is scored 0 and counted separately
   as a *critical* error rather than averaged away.

3. **Multiple-answer questions were silently truncated to one letter.** Gold
   ``["A","C"]`` became ``"A"`` and the extractor returned the first letter it
   saw, so those items measured noise. ``mcq_multi`` keeps the set and reports
   exact-set match alongside a penalised partial score.

Extraction changed too: the old fallback took the last A–E letter anywhere in
the final 40 characters, which turns "neither A nor B" into an answer of B — a
wrong answer with a 1-in-5 chance of scoring, which is worse than no answer.
Unparseable output is now ``None``, and rescuing it is the job of the L1/L2
extraction protocols, where it is visible and auditable.
"""
from __future__ import annotations

import json
import re

from .datasets import Item

# 锚在答案所在的那一行。带 re.S 时，缺了 <eoa> 的回答会让非贪婪组一路吃到文末，
# 于是「【答案】: A」后面跟一句解析就变成格式失败——而它的格式明明是对的。
# 同一个回答不该因为有没有 <eoa> 落进两种完全不同的结果。
_ANS_TAG = re.compile(r"【答案】\s*[:：]?\s*(.+?)\s*(?:<eoa>|\n|$)")
_LETTER = re.compile(r"\b([A-E])\b")
_NUMBER = re.compile(r"\[?(\d+)\]?")
_JSON = re.compile(r"\{.*\}", re.S)

#: Pairs whose confusion inverts the treatment principle. Getting one of these
#: backwards is not a near miss; it is the error that sends a cold pattern a
#: cooling formula. Scored 0 and surfaced as `critical` in the detail.
POLARITY_PAIRS = (
    ("寒", "热"), ("虚", "实"), ("表", "里"), ("阴", "阳"),
    ("燥", "湿"), ("升", "降"), ("温", "凉"),
)
_NEGATIONS = ("非", "不", "无", "否", "未")


def extract(item: Item, raw: str) -> object:
    """Pull the model's final answer out of free text, or return None.

    Returning None is a real outcome and stays visible: it is counted as a
    format failure, not quietly converted into a guess.
    """
    text = (raw or "").strip()
    if not text:
        return None
    m = _ANS_TAG.search(text)
    payload = m.group(1).strip() if m else (text.splitlines()[-1] if text else "")

    if item.kind == "mcq_multi":
        letters = _LETTER.findall(payload.upper().replace("．", "."))
        return sorted(set(letters)) or None

    if item.kind == "mcq":
        if item.meta.get("answer_style") == "number":
            n = _NUMBER.search(payload)
            return n.group(1) if n else None
        letters = _LETTER.findall(payload.upper().replace("．", "."))
        # Exactly one letter on the answer line is an answer. Several letters
        # means the model did not commit, and guessing on its behalf would be
        # inventing data.
        if len(set(letters)) == 1:
            return letters[0]
        return None

    if item.kind == "struct":
        j = _JSON.search(payload) or _JSON.search(text)
        if not j:
            return None
        try:
            return json.loads(j.group(0))
        except json.JSONDecodeError:
            return None

    return payload.rstrip("。.") or None


def _norm(s: str) -> str:
    s = str(s).strip().lower()
    s = re.sub(r"[\s，,、。．\.;；:：（）()\[\]【】\"'“”‘’]", "", s)
    return s.replace("～", "~").replace("—", "-").replace("–", "-").replace("~", "-")


def _split(v: object) -> set[str]:
    return {_norm(x) for x in re.split(r"[、,，/;；]", str(v)) if _norm(x)}


def polarity_conflict(gold: str, pred: str) -> bool:
    """True when prediction and gold sit on opposite sides of a TCM axis.

    Also catches a bare negation of the gold ("非寒证" against "寒证"), which the
    old substring rule rewarded with half credit.
    """
    g, p = _norm(gold), _norm(pred)
    if not g or not p:
        return False
    for neg in _NEGATIONS:
        if p == neg + g or p.startswith(neg) and g in p:
            return True
    for a, b in POLARITY_PAIRS:
        # 金标必须只含其中一极，才谈得上「答反了」。阴阳两虚、寒热错杂、表里同病、
        # 上热下寒都同时含两极——对它们答「阴虚」是答得不全，不是把治则弄反了，
        # 不该记进 critical_error_rate。
        if a in g and b not in g and b in p and a not in p:
            return True
        if b in g and a not in g and a in p and b not in p:
            return True
    return False


def _f1(gold: set[str], pred: set[str]) -> float:
    if not gold and not pred:
        return 1.0
    if not gold or not pred:
        return 0.0
    tp = len(gold & pred)
    if tp == 0:
        return 0.0
    precision, recall = tp / len(pred), tp / len(gold)
    return 2 * precision * recall / (precision + recall)


def score(item: Item, pred: object) -> tuple[float, dict]:
    """Return (score in [0,1], detail). Detail is stable so diffs stay readable."""
    if pred is None:
        return 0.0, {"reason": "no_answer_extracted", "format_failure": True}

    if item.kind == "mcq":
        ok = str(pred).strip().upper() == str(item.answer).strip().upper()
        return float(ok), {"pred": pred, "gold": item.answer}

    if item.kind == "mcq_multi":
        gold = {str(x).strip().upper() for x in (item.answer if isinstance(item.answer, (list, set, tuple))
                                                 else list(str(item.answer)))}
        got = {str(x).strip().upper() for x in (pred if isinstance(pred, list) else [pred])}
        exact = float(gold == got)
        over = len(got - gold)
        # Penalised partial credit (TCMEval-SDT form): every wrong extra option
        # enlarges the denominator, so "select everything" cannot win.
        partial = len(gold & got) / (len(gold) + over) if gold else 0.0
        jaccard = len(gold & got) / len(gold | got) if (gold | got) else 1.0
        return partial, {"pred": sorted(got), "gold": sorted(gold), "exact_set_match": exact,
                         "jaccard": round(jaccard, 4), "count_delta": len(got) - len(gold)}

    if item.kind == "fill":
        g, p = _norm(item.answer), _norm(pred)
        if g == p:
            return 1.0, {"pred": pred, "gold": item.answer, "match": "exact"}
        if polarity_conflict(str(item.answer), str(pred)):
            return 0.0, {"pred": pred, "gold": item.answer, "match": "polarity_conflict",
                         "critical": True}
        if g and g in p and len(p) <= len(g) * 2:
            # A longer answer that contains the gold ("桂枝汤加减") is a hedge, not
            # a hit. Half credit only while the padding stays small.
            return 0.5, {"pred": pred, "gold": item.answer, "match": "contains_gold"}
        return 0.0, {"pred": pred, "gold": item.answer, "match": "none"}

    if item.kind == "struct":
        gold: dict = item.answer if isinstance(item.answer, dict) else {}
        if not isinstance(pred, dict) or not gold:
            return 0.0, {"reason": "not_a_dict", "format_failure": not isinstance(pred, dict)}
        per_field, critical = {}, []
        for k, gv in gold.items():
            gset, pset = _split(gv), _split(pred.get(k, ""))
            per_field[k] = round(_f1(gset, pset), 4)
            if polarity_conflict(str(gv), str(pred.get(k, ""))):
                per_field[k] = 0.0
                critical.append(k)
        detail = {"field_f1": per_field, "pred": pred, "gold": gold}
        if critical:
            detail["critical"] = critical
        return sum(per_field.values()) / len(per_field), detail

    return 0.0, {"reason": f"unknown kind {item.kind}"}
