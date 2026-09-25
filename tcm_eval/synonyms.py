# -*- coding: utf-8 -*-
"""Canonical names for syndromes, treatment principles, formulas and herbs.

The scorer used to compare strings. 「脾气亏虚」 against a gold of 「脾气虚证」
scored zero on the field, and so did 「风寒束表证」 against 「风寒束表」 — the two
benchmarks disagree with *themselves* about whether a pattern name ends in 证.
That was the largest source of false negatives in structured scoring.

The tables in ``data/synonyms/`` (syndromes / treatments / formulas, v0) and the
herb alias table in ``data/safety/aliases.json`` fold each spelling to one
canonical form *before* the field comparison. Every group carries a grade:
A = national standard or pharmacopoeia text, B = textbook or benchmark gold,
C = compiler's experience or a web transcription. C groups are used — leaving
them out would keep the false negatives — but every verdict that a synonym
changed is counted in the run summary (``synonym_changed``, and how many of
those rested on a C group), so a reader can see how much of a score the tables
are carrying.

``near_miss`` entries in the tables are **not** merged: 脾胃气虚 is not 脾气虚.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SYN_DIR = DATA_DIR / "synonyms"
ALIAS_FILE = DATA_DIR / "safety" / "aliases.json"

TABLES = ("syndromes", "treatments", "formulas")

#: Structured-answer field → which table normalises it. Fields not listed
#: (病位证素, 病性证素, 疾病名称 …) are compared as strings, as before.
FIELD_TABLE = {
    "证名": "syndromes", "证型": "syndromes", "证候": "syndromes", "中医证候诊断": "syndromes",
    "治法": "treatments", "治则": "treatments", "治则治法": "treatments", "中医治法": "treatments",
    "方剂": "formulas", "方名": "formulas", "方剂名称": "formulas",
    "药物组成": "herbs", "药物": "herbs",
}

# Variant characters the tables' own normalisation rules list. Applied on both
# sides, so they can only make equal things equal.
_VARIANTS = str.maketrans({
    "藏": "脏", "熄": "息", "淤": "瘀", "湧": "涌", "鬱": "郁", "脈": "脉", "濕": "湿", "內": "内",
    "陽": "阳", "陰": "阴", "黃": "黄", "湯": "汤", "參": "参", "蔞": "蒌", "朮": "术", "滲": "渗",
})
_PUNCT = re.compile(r"[\s，,、。．\.;；:：（）()\[\]【】\"'“”‘’]")
_PAREN_NOTE = re.compile(r"[（(][^()（）]*[)）]")


def _base(s: str) -> str:
    s = _PAREN_NOTE.sub("", str(s).strip())
    return _PUNCT.sub("", s).lower().translate(_VARIANTS)


def norm(table: str, s: str) -> str:
    """The table-specific normal form a lookup is made on."""
    v = _base(s)
    if table == "syndromes":
        v = re.sub(r"(证|症|型)$", "", v)
    elif table == "treatments":
        if len(v) > 2:
            v = re.sub(r"法$", "", v)
    # The formulas table also asks for 「加减」「加味」 to be stripped. That is not
    # applied: the fill scorer treats 「桂枝汤加减」 against 桂枝汤 as a hedge worth
    # half (tests/test_scoring.py pins it), and a synonym table must not quietly
    # overrule a scoring policy. Two TCM_FRD golds (三子养亲汤加味, 加味清胃散…)
    # are affected.
    return v


# 生地黄 and 熟地黄 are separate pharmacopoeia entries with different actions
# (cooling the blood vs tonifying it). The safety alias table folds both into
# 地黄, which is right for contraindication checks (地黄 is in no rule) but
# would give a herb-set scorer credit for the wrong herb. Scoring keeps them
# apart; safety does not use this override.
#
# The same goes for generic names. 贝母 (the genus) and 芍药 (白芍 *or* 赤芍)
# stay themselves: folding 贝母 into 川贝母 gave a prediction of 贝母 full
# credit against gold 川贝母 and none against gold 浙贝母. (The safety checker
# still treats them as "any of the species", since every species is in the
# same rule.) 胆南星/天南星, 炮姜/干姜 and 法/姜/清半夏 are separate
# pharmacopoeia monographs and are no longer merged in aliases.json itself.
_HERB_SCORING_OVERRIDES = {"熟地黄": "熟地黄", "熟地": "熟地黄", "大熟地": "熟地黄",
                           "贝母": "贝母", "芍药": "芍药"}


@lru_cache(maxsize=None)
def _load_table(table: str) -> dict[str, tuple[str, str]]:
    """normal form → (canonical normal form, grade)."""
    out: dict[str, tuple[str, str]] = {}
    if table == "herbs":
        doc = json.loads(ALIAS_FILE.read_text(encoding="utf-8"))
        for key, members in doc.get("aliases", {}).items():
            if "(" in key or "（" in key:
                continue                      # a note, not a name (「白芍(别名重复见上)」)
            k = _base(key)
            out.setdefault(k, (k, "C"))
            for m in members:
                if "近似" in m or "误" in m:
                    continue                  # 「橘红（近似）」 is explicitly *not* the same herb
                out.setdefault(_base(m), (k, "C"))
        for raw, canon in _HERB_SCORING_OVERRIDES.items():
            out[_base(raw)] = (_base(canon), "C")
        return out
    doc = json.loads((SYN_DIR / f"{table}.json").read_text(encoding="utf-8"))
    groups = doc.get("groups", [])
    # A group's own canonical name always maps to that group, even when another
    # group also lists it as a member (v0 lists 营卫不和 under 卫表不固 *and* as
    # a group of its own). Otherwise the first group wins; a member listed twice
    # is a table bug, not a licence to merge two groups.
    for g in groups:
        c = norm(table, g["canonical"])
        out.setdefault(c, (c, str(g.get("grade", "C"))))
    for g in groups:
        c = norm(table, g["canonical"])
        grade = str(g.get("grade", "C"))
        for m in g.get("members", []):
            out.setdefault(norm(table, m), (c, grade))
    return out


def canon(table: str | None, s: str) -> tuple[str, str | None]:
    """(canonical normal form, grade of the group used) — grade None when the
    string is not in the table (then the normal form itself is returned)."""
    if not table:
        return _base(s), None
    v = norm(table, s)
    hit = _load_table(table).get(v)
    if hit is None:
        return v, None
    return hit


def table_for(field: str | None) -> str | None:
    return FIELD_TABLE.get(field or "")


def any_table_canon(s: str) -> tuple[str, str | None]:
    """For a free-text answer with no field: the first table that knows it."""
    for t in TABLES:
        c, g = canon(t, s)
        if g is not None:
            return c, g
    return _base(s), None


def table_versions() -> dict[str, str]:
    """`_meta.version` of each table, for the run record."""
    out = {}
    for t in TABLES:
        try:
            out[t] = json.loads((SYN_DIR / f"{t}.json").read_text(encoding="utf-8"))["_meta"]["version"]
        except (OSError, KeyError, json.JSONDecodeError):
            out[t] = "missing"
    return out
