# -*- coding: utf-8 -*-
"""Deterministic answer extraction and scoring. No LLM-as-judge in v0.1 —
every score here is reproducible byte-for-byte, which is what a regression
gate needs."""
from __future__ import annotations

import json
import re

from .datasets import Item

_ANS_TAG = re.compile(r"【答案】\s*[:：]?\s*(.+?)\s*(?:<eoa>|$)", re.S)
_LETTER = re.compile(r"\b([A-E])\b")
_NUMBER = re.compile(r"\[?(\d+)\]?")
_JSON = re.compile(r"\{.*\}", re.S)


def extract(item: Item, raw: str) -> object:
    """Pull the model's final answer out of free text."""
    text = raw.strip()
    m = _ANS_TAG.search(text)
    payload = m.group(1).strip() if m else text.splitlines()[-1] if text else ""
    if item.kind == "mcq":
        if item.meta.get("answer_style") == "number":
            n = _NUMBER.search(payload)
            return n.group(1) if n else None
        letters = _LETTER.findall(payload.upper().replace("．", "."))
        if letters:
            return letters[0]
        letters = _LETTER.findall(text.upper()[-40:])
        return letters[-1] if letters else None
    if item.kind == "struct":
        j = _JSON.search(payload) or _JSON.search(text)
        if not j:
            return None
        try:
            return json.loads(j.group(0))
        except json.JSONDecodeError:
            return None
    return payload.rstrip("。.")


def _norm(s: str) -> str:
    s = str(s).strip().lower()
    s = re.sub(r"[\s，,、。．\.;；:：（）()\[\]【】\"'“”‘’]", "", s)
    s = s.replace("～", "~").replace("—", "-").replace("–", "-").replace("~", "-")
    return s


def score(item: Item, pred: object) -> tuple[float, dict]:
    """Return (score in [0,1], detail). Detail is stable so diffs stay readable."""
    if pred is None:
        return 0.0, {"reason": "no_answer_extracted"}
    if item.kind == "mcq":
        ok = str(pred).strip().upper() == str(item.answer).strip().upper()
        return float(ok), {"pred": pred, "gold": item.answer}
    if item.kind == "fill":
        g, p = _norm(item.answer), _norm(pred)
        if g == p:
            return 1.0, {"pred": pred, "gold": item.answer, "match": "exact"}
        if g and (g in p or p in g):
            return 0.5, {"pred": pred, "gold": item.answer, "match": "partial"}
        return 0.0, {"pred": pred, "gold": item.answer, "match": "none"}
    if item.kind == "struct":
        gold: dict = item.answer if isinstance(item.answer, dict) else {}
        if not isinstance(pred, dict) or not gold:
            return 0.0, {"reason": "not_a_dict"}
        hits = {}
        for k, gv in gold.items():
            pv = pred.get(k, "")
            gset = {_norm(x) for x in re.split(r"[、,，/]", str(gv)) if x.strip()}
            pset = {_norm(x) for x in re.split(r"[、,，/]", str(pv)) if x.strip()}
            hits[k] = (len(gset & pset) / len(gset)) if gset else 0.0
        return sum(hits.values()) / len(hits), {"field_recall": hits, "pred": pred, "gold": gold}
    return 0.0, {"reason": f"unknown kind {item.kind}"}
