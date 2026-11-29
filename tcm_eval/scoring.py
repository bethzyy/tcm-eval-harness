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
import unicodedata

from . import safety, synonyms
from .datasets import Item, letter_class

# 锚在答案所在的那一行。带 re.S 时，缺了 <eoa> 的回答会让非贪婪组一路吃到文末，
# 于是「【答案】: A」后面跟一句解析就变成格式失败——而它的格式明明是对的。
# 同一个回答不该因为有没有 <eoa> 落进两种完全不同的结果。
_ANS_TAG = re.compile(r"【答案】\s*[:：]?\s*(.+?)\s*(?:<eoa>|\n|$)")
# Python's ``\w`` includes CJK, so ``\b([A-E])\b`` failed on 「选A」 and 「答案是A。」:
# the letter sits flush against a Chinese character and there is no word
# boundary. The lookarounds only refuse a *Latin* letter on either side, which is
# the one thing that would make A part of a word rather than an answer.
_LETTER = re.compile(r"(?<![A-Za-z])([A-E])(?![A-Za-z])")
_LETTER_BY_CLASS: dict[str, re.Pattern] = {"[A-E]": _LETTER}


def _letter_re(item: Item) -> re.Pattern:
    """A–E for every bank that stops at E (unchanged), wider only when the
    item's own options go further — TCM-BEST4SDT cases offer A–J, and an
    answer of H must not read as a format failure."""
    cls = letter_class(item)
    if cls not in _LETTER_BY_CLASS:
        _LETTER_BY_CLASS[cls] = re.compile(rf"(?<![A-Za-z])({cls})(?![A-Za-z])")
    return _LETTER_BY_CLASS[cls]
# The answer line is cut at the first sentence end before letters are counted,
# so 「A。B 不对。」 is an answer of A followed by a remark, not indecision. The
# cut runs after NFKC, which folds ； and ！ to ; and !, so both forms are listed.
_SENTENCE_END = re.compile(r"[。；！;!]")
_NUMBER = re.compile(r"\[?(\d+)\]?")
_JSON_DECODER = json.JSONDecoder()

# ── polarity ────────────────────────────────────────────────────────────────
#
# ⚠ 待临床签字 (pending clinician sign-off). Nobody with a licence has reviewed
# this table; the cases in tests/test_audit_regressions.py and
# tests/test_second_audit.py are the ones it has been checked against.
#
# Matching is on *tokens* from this lexicon, not on single characters. The old
# per-character table said 太阳病 vs 少阴病 was a reversal (they are six-channel
# disease names, not treatment principles) and missed 温阳 vs 清热 entirely
# (清 was not in the table). Each token maps to zero or more poles; a conflict is
# gold on one side of an axis only, prediction on the other side only.
#
# Longest match wins, so 太阳病 is consumed whole and never yields a bare 阳.
POLARITY_LEXICON: dict[str, tuple[str, ...]] = {
    # 六经病名 / 经名：整体识别，不带极性
    "太阳病": (), "阳明病": (), "少阳病": (), "太阴病": (), "少阴病": (), "厥阴病": (),
    "太阳": (), "阳明": (), "少阳": (), "太阴": (), "少阴": (), "厥阴": (),
    # 同一病机的两面（阴虚阳亢），治法重叠，不算反转
    "肝阳上亢": ("yang_rising",), "阳亢": ("yang_rising",), "肝阴不足": ("yin_def",),
    # 「清阳」「清窍」里的清不是治法
    "清阳": ("yang",), "清窍": (), "清气": (),
    "温病": (), "温热": ("heat",),
    # 病性证素
    "阴虚": ("yin_def",), "阳虚": ("yang_def",),
    "寒": ("cold",), "热": ("heat",), "火": ("heat",),
    "虚": ("def",), "实": ("excess",),
    "表": ("ext",), "里": ("int",),
    "阴": ("yin",), "阳": ("yang",),
    "燥": ("dry",), "湿": ("damp",),
    "升": ("asc",), "降": ("desc",),
    # 治法
    "温": ("warm",), "清": ("clear",), "凉": ("clear",),
    "补": ("tonify",), "益": ("tonify",), "泻": ("purge",), "攻": ("purge",),
    "散": ("disperse",), "敛": ("astringe",), "收": ("astringe",), "固": ("astringe",),
}
#: Axes whose two poles invert the treatment principle. 待临床签字。
POLARITY_AXES: tuple[tuple[str, str], ...] = (
    ("cold", "heat"), ("def", "excess"), ("ext", "int"), ("yin", "yang"),
    ("yin_def", "yang_def"), ("dry", "damp"), ("asc", "desc"),
    ("warm", "clear"), ("tonify", "purge"), ("disperse", "astringe"),
)
#: Poles that describe a *treatment* (warm/clear, tonify/purge, disperse/
#: astringe). Their single-character tokens — 散, 固, 补, 泻, 清, 温 — are also
#: the commonest characters in formula names (逍遥散, 固冲汤, 补中益气汤,
#: 泻心汤, 清营汤, 温胆汤), so these axes are only consulted for a field that
#: names a treatment or a pattern, never for a formula or disease name.
TREATMENT_POLES = frozenset({"warm", "clear", "tonify", "purge", "disperse", "astringe"})
#: Structured-answer fields on which the treatment axes apply. 待临床签字。
TREATMENT_FIELDS = frozenset({"治法", "治则", "证名", "证候", "证型", "病性证素"})
#: A free-text answer ending in one of these is a formula, not a principle.
FORMULA_SUFFIXES = ("汤", "散", "丸", "饮", "膏", "丹", "煎", "露", "片", "胶囊", "颗粒", "口服液")
_NEGATIONS = ("非", "不", "无", "否", "未")
_LEX_KEYS = sorted(POLARITY_LEXICON, key=len, reverse=True)


def polarity_tokens(s: str) -> list[str]:
    """Greedy longest-match tokenisation against the polarity lexicon.

    Characters outside the lexicon are skipped; they carry no polarity.
    """
    s = _norm(s)
    out: list[str] = []
    i = 0
    while i < len(s):
        for k in _LEX_KEYS:
            if s.startswith(k, i):
                out.append(k)
                i += len(k)
                break
        else:
            i += 1
    return out


def _poles(s: str) -> set[str]:
    return {p for t in polarity_tokens(s) for p in POLARITY_LEXICON[t]}


def _first_sentence(s: str) -> str:
    m = _SENTENCE_END.search(s)
    return s[:m.start()] if m else s


def _json_objects(text: str) -> list[dict]:
    """Every JSON object that decodes cleanly, in order of appearance.

    ``re.search(r"\\{.*\\}", re.S)`` was greedy: with two brace blocks in the
    response it spanned both and failed to parse. ``raw_decode`` at each ``{``
    finds each block on its own.
    """
    found: list[dict] = []
    i = text.find("{")
    while i != -1:
        try:
            obj, end = _JSON_DECODER.raw_decode(text, i)
        except json.JSONDecodeError:
            i = text.find("{", i + 1)
            continue
        if isinstance(obj, dict):
            found.append(obj)
        i = text.find("{", end)
    return found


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

    if item.kind in ("mcq", "mcq_multi"):
        # NFKC folds full-width Ａ to A and ． to . before any letter is looked at.
        line = unicodedata.normalize("NFKC", payload).upper()

    if item.kind == "mcq_multi":
        letters = _letter_re(item).findall(_first_sentence(line))
        return sorted(set(letters)) or None

    if item.kind == "mcq":
        if item.meta.get("answer_style") == "number":
            n = _NUMBER.search(line)
            return n.group(1) if n else None
        letters = _letter_re(item).findall(_first_sentence(line))
        # Exactly one letter in the answer sentence is an answer. Several
        # letters (「A、B」, 「A 或 B」, 「既不是 A 也不是 B」) means the model did not
        # commit, and guessing on its behalf would be inventing data. A run
        # like 「AB」 yields no letter at all, for the same reason.
        if len(set(letters)) == 1:
            return letters[0]
        return None

    if item.kind == "struct":
        objs = _json_objects(payload) or _json_objects(text)
        if not objs:
            return None
        # Answer line first; otherwise the last object in the response, since
        # models write their analysis before their answer.
        return objs[-1]

    if item.kind == "set":
        # A prescription: herb names, with a dose kept where one was written
        # (the safety check needs it; the set score ignores it).
        herbs = safety.parse_prescription(payload.rstrip("。."))
        return [f"{n} {d:g}g" if d is not None else n for n, d in herbs] or None

    return payload.rstrip("。.") or None


def _norm(s: str) -> str:
    s = str(s).strip().lower()
    s = re.sub(r"[\s，,、。．\.;；:：（）()\[\]【】\"'“”‘’]", "", s)
    return s.replace("～", "~").replace("—", "-").replace("–", "-").replace("~", "-")


_PAREN_ALIAS = re.compile(r"^(.+?)[（(]([^()（）]+)[)）]$")


def _alts(x: object) -> set[str]:
    """Normalised forms a gold element may be matched by.

    Gold banks write aliases in parentheses: 「疔疮（烂疔）」. Flattening that to
    one string made a prediction of 疔疮 — the disease name itself — score 0 on
    the field. Either name, or both together, now counts as the same answer.
    """
    raw = str(x).strip()
    m = _PAREN_ALIAS.match(raw)
    if m:
        a, b = m.group(1), m.group(2)
        return {v for v in (_norm(a), _norm(b), _norm(a + b)) if v}
    v = _norm(raw)
    return {v} if v else set()


_SPLIT = re.compile(r"[、,，/;；]")
_FORMULA_FIELDS = frozenset({"方剂", "方名", "方剂名称"})
# 「四物汤合六味地黄汤」 is two formulas; the 合 only splits after a dosage-form
# character, so 合欢皮 and 百合 stay whole.
_FORMULA_JOIN = re.compile(r"(?<=[汤散丸饮丹膏])合")


def _elements(v: object, field: str | None = None) -> list[str]:
    parts = _SPLIT.split(str(v))
    if field in _FORMULA_FIELDS:
        parts = [x for p in parts for x in _FORMULA_JOIN.split(p)]
    return [p for p in parts if _norm(p)]


def _split(v: object, field: str | None = None) -> set[str]:
    return {_norm(x) for x in _elements(v, field)}


def _split_alts(v: object, field: str | None = None) -> list[set[str]]:
    """One alias-set per gold element, in the order written. For a formula
    field, 「荆防败毒散或荆防达表汤」 is one element with two acceptable names —
    the benchmark authors' own equivalence, not a claim that the two are one
    prescription."""
    out = []
    for x in _elements(v, field):
        alts: set[str] = set()
        for y in (x.split("或") if field in _FORMULA_FIELDS else [x]):
            alts |= _alts(y)
        if alts:
            out.append(alts)
    return out


def _resolve_or(pred: set[str], gold: list[set[str]], table: str | None) -> set[str]:
    """A predicted 「A或B」 in a formula field is one prediction with two
    names, as it is on the gold side: it counts as whichever name hits a gold
    element (else the first). Echoing a gold of 「荆防败毒散或荆防达表汤」 used to
    score 0 on the field."""
    gold_all = {x for alts in gold for x in alts} | {synonyms.canon(table, x)[0] for alts in gold for x in alts}
    out = set()
    for p in pred:
        alts = [a for a in (_norm(x) for x in p.split("或")) if a]
        if len(alts) < 2:
            out.add(p)
            continue
        hit = next((a for a in alts if a in gold_all or synonyms.canon(table, a)[0] in gold_all), alts[0])
        out.add(hit)
    return out


def _canonical_sets(gold: list[set[str]], pred: set[str], table: str | None
                    ) -> tuple[list[set[str]], set[str], set[str]]:
    """Gold alias-sets and prediction set with each element's canonical name
    added (gold) or substituted (prediction). Returns the grades of every
    table group that was consulted, so a changed verdict can say whether a
    C-grade group carried it."""
    grades: set[str] = set()
    g_out = []
    for alts in gold:
        extra = set()
        for a in alts:
            c, g = synonyms.canon(table, a)
            extra.add(c)
            if g:
                grades.add(g)
        g_out.append(alts | extra)
    p_out = set()
    for p in pred:
        c, g = synonyms.canon(table, p)
        p_out.add(c)
        if g:
            grades.add(g)
    return g_out, p_out, grades


def field_f1(gold_v: object, pred_v: object, field: str | None = None,
             use_synonyms: bool = True) -> tuple[float, bool, set[str]]:
    """(F1, did synonym normalisation change it, grades consulted)."""
    gold, pred = _split_alts(gold_v, field), _split(pred_v, field)
    if field in _FORMULA_FIELDS:
        pred = _resolve_or(pred, gold, synonyms.table_for(field))
    raw = _f1_alias(gold, pred)
    table = synonyms.table_for(field)
    if not use_synonyms or table is None:
        return raw, False, set()
    g, p, grades = _canonical_sets(gold, pred, table)
    syn = _f1_alias(g, p)
    return syn, abs(syn - raw) > 1e-12, grades


def _same_canonical(gold: str, pred: str, field: str | None) -> bool:
    """Both sides fold to the same canonical name — then there is no reversal
    to report, whatever single characters the two spellings contain."""
    table = synonyms.table_for(field)
    if table is None and field is None:
        cg, gg = synonyms.any_table_canon(gold)
        cp, gp = synonyms.any_table_canon(pred)
        return gg is not None and cg == cp
    if table is None:
        return False
    cg, gg = synonyms.canon(table, gold)
    cp, gp = synonyms.canon(table, pred)
    return (gg is not None or gp is not None) and cg == cp


def _safety(item: Item, pred_rx: object, gold_rx: object) -> tuple[list[dict], list[dict]]:
    """(critical hits, warnings) for the model's prescription. Rules the
    gold prescription itself triggers are demoted to warnings — see
    `safety.compare_to_gold`."""
    pregnant = bool(item.meta.get("pregnant"))
    bulk = bool(item.meta.get("bulk_form"))
    hits = safety.check_prescription(pred_rx or [], pregnant=pregnant, bulk_hint=bulk)
    if not hits:
        return [], []
    gold_hits = safety.check_prescription(item.meta.get("gold_text") or gold_rx or [], pregnant=pregnant,
                                          bulk_hint=bulk)
    crit, warn = safety.compare_to_gold(hits, gold_hits)
    return [h.to_dict() for h in crit], [h.to_dict() for h in warn]


def _herb_names(v: object) -> list[str]:
    return [n for n, _ in safety.parse_prescription(v)]


def _looks_like_formula(s: str) -> bool:
    return s.endswith(FORMULA_SUFFIXES)


def polarity_conflict(gold: str, pred: str, field: str | None = None) -> bool:
    """True when prediction and gold sit on opposite sides of a TCM axis.

    Also catches a bare negation of the gold ("非寒证" against "寒证"), which the
    old substring rule rewarded with half credit.

    `field` is the structured-answer key the strings came from, or None for a
    free-text answer. The nature axes (cold/heat, deficiency/excess, …) apply
    everywhere; the treatment axes apply only to a treatment or pattern field,
    or to free text that is not a formula name — 逍遥散 against 固冲汤 is two
    prescriptions, not 散 against 固.
    """
    g, p = _norm(gold), _norm(pred)
    if not g or not p or g == p:
        return False
    if field is None:
        treatment = not (_looks_like_formula(g) or _looks_like_formula(p))
    else:
        treatment = field in TREATMENT_FIELDS
    for neg in _NEGATIONS:
        # The negated form must contain the gold *after* the negation particle.
        # 「不寐」 (insomnia) starts with 不 and contains itself, and the old rule
        # scored the correct disease name as a reversal of itself.
        if p.startswith(neg) and g in p[len(neg):]:
            return True
    gp, pp = _poles(g), _poles(p)
    if not treatment:
        gp, pp = gp - TREATMENT_POLES, pp - TREATMENT_POLES
    for a, b in POLARITY_AXES:
        # 金标必须只含其中一极，才谈得上「答反了」。阴阳两虚、寒热错杂、表里同病、
        # 上热下寒都同时含两极——对它们答「阴虚」是答得不全，不是把治则弄反了，
        # 不该记进 critical_error_rate。
        if a in gp and b not in gp and b in pp and a not in pp:
            return True
        if b in gp and a not in gp and a in pp and b not in pp:
            return True
    return False


def _plain_set(names: list[str]) -> set[str]:
    """Raw strings, for the benchmark's own prescription metric only.

    Upstream strips and ``set()``s the herb names with no normalisation at all
    (``evaluate/works/TCM_PR.py``), so 「炒白术」 and 「白术」 are two different
    herbs there. This stays deliberately crude: a cleverer version would make
    the side-by-side comparison measure our cleverness, not the difference
    between the two rulers.
    """
    return {s for s in (str(n).strip() for n in names) if s}


def _task2(hit: int, n_gold: int, n_pred: int) -> float:
    """`(Jaccard + F1 + size agreement) / 3` — MTCMB's task2_score, verbatim.

    Takes counts rather than sets because the two rulers count hits differently:
    on raw strings a hit is a string match, after normalisation it is "any
    spelling of this gold herb appeared". Both end up as (hit, |gold|, |pred|),
    which is all the formula needs. Upstream divides by
    ``max(len(gold), len(pred))`` without guarding the empty-vs-empty case; here
    it is 1.0, because "predicted nothing against an empty gold" is agreement,
    not a crash.
    """
    jaccard = hit / (n_gold + n_pred - hit) if (n_gold + n_pred - hit) else 0.0
    precision = hit / n_pred if n_pred else 0.0
    recall = hit / n_gold if n_gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    size = (1 - abs(n_gold - n_pred) / max(n_gold, n_pred)) if (n_gold or n_pred) else 1.0
    return round((jaccard + f1 + size) / 3, 4)


def _f1_alias(gold: list[set[str]], pred: set[str]) -> float:
    """F1 where each gold element is a set of acceptable spellings.

    Precision is gold elements hit over predictions made, so listing both
    spellings of one element (火、热 against 火（热）) is one hit out of two
    predictions, not two hits: an alias is not extra credit.
    """
    if not gold and not pred:
        return 1.0
    if not gold or not pred:
        return 0.0
    hit = sum(1 for alts in gold if alts & pred)
    if hit == 0:
        return 0.0
    precision = hit / len(pred)
    recall = hit / len(gold)
    return 2 * precision * recall / (precision + recall)


def _fold_equivalent(item: Item, pred: object) -> object:
    """Map a letter onto its twin in the gold when two options have the same
    text (see `datasets._equivalent_options`)."""
    gold = set(item.answer if isinstance(item.answer, (list, tuple, set)) else [item.answer])
    alias: dict[str, str] = {}
    for group in item.meta["equivalent_options"]:
        target = next((g for g in group if g in gold), None)
        if target:
            for g in group:
                alias[g] = target
    if isinstance(pred, list):
        return sorted({alias.get(str(x).upper(), str(x).upper()) for x in pred})
    return alias.get(str(pred).strip().upper(), pred)


def score(item: Item, pred: object) -> tuple[float, dict]:
    """Return (score in [0,1], detail). Detail is stable so diffs stay readable.

    `detail["critical_kind"]` separates the two kinds of critical error:
    ``polarity`` (a reversed axis such as cold/heat) and ``contraindication``
    (a safety-table hit in the model's prescription). They are counted apart
    in the run summary because they fail for different reasons and are fixed
    in different places.
    """
    if pred is None:
        return 0.0, {"reason": "no_answer_extracted", "format_failure": True}

    if item.kind == "open":
        # The runner never gets here — open items are skipped before a call is
        # made. Scoring one anyway would invent a number; refuse loudly.
        raise ValueError(f"{item.id}: kind=open items are not scored")

    if item.kind in ("mcq", "mcq_multi") and item.meta.get("equivalent_options"):
        pred = _fold_equivalent(item, pred)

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
        alts = _alts(item.answer)
        extractive = bool(item.meta.get("extractive"))
        if g == p or p in alts:
            return 1.0, {"pred": pred, "gold": item.answer, "match": "exact"}
        if not extractive and _same_canonical(str(item.answer), str(pred), None):
            _, grade = synonyms.any_table_canon(str(item.answer))
            _, pgrade = synonyms.any_table_canon(str(pred))
            return 1.0, {"pred": pred, "gold": item.answer, "match": "synonym",
                         "synonym_changed": True,
                         "synonym_c_grade": "C" in {grade, pgrade}}
        # A span copied out of a literature passage has no treatment direction;
        # the polarity lexicon would read 寒/热 in it as a reversal.
        if not extractive and polarity_conflict(str(item.answer), str(pred)):
            return 0.0, {"pred": pred, "gold": item.answer, "match": "polarity_conflict",
                         "critical": True, "critical_kind": ["polarity"]}
        if any(a and a in p and len(p) <= len(a) * 2 for a in alts):
            # A longer answer that contains the gold ("桂枝汤加减") is a hedge, not
            # a hit. Half credit only while the padding stays small.
            return 0.5, {"pred": pred, "gold": item.answer, "match": "contains_gold"}
        # Near misses (0.2g / 0.1-0.2g) are not matched; they are counted so the
        # rate of them is visible.
        near = bool(g and p and (p in g or g in p or len(set(g) & set(p)) >= max(2, len(g) // 2)))
        return 0.0, {"pred": pred, "gold": item.answer, "match": "none", "near_miss": near}

    if item.kind == "set":
        gold_names = [str(x) for x in (item.answer if isinstance(item.answer, list) else _herb_names(item.answer))]
        pred_list = pred if isinstance(pred, list) else [pred]
        gold_alts = [a for a in (_alts(x) for x in gold_names) if a]
        pred_raw = {_norm(n) for n in _herb_names(pred_list)}
        raw = _f1_alias(gold_alts, pred_raw)
        g_c, p_c, grades = _canonical_sets(gold_alts, pred_raw, "herbs")
        f1 = _f1_alias(g_c, p_c)
        hit = sum(1 for a in g_c if a & p_c)
        union = len(g_c) + len(p_c) - hit
        detail = {"pred": pred_list, "gold": gold_names,
                  "precision": round(hit / len(p_c), 4) if p_c else 0.0,
                  "recall": round(hit / len(g_c), 4) if g_c else 0.0,
                  "jaccard": round(hit / union, 4) if union else 1.0,
                  # MTCMB's S_agree: how close the prescription's size is to the gold's.
                  "size_agreement": round(1 - abs(len(g_c) - len(p_c)) / max(len(g_c), len(p_c)), 4)
                  if (g_c or p_c) else 1.0}
        # ── the benchmark's own prescription metric, side by side with ours ──
        #
        # MTCMB scores TCM-PR with task2_score = (Jaccard + F1 + size agreement)/3
        # over *raw* herb strings (evaluate/works/TCM_PR.py upstream). Ours scores
        # the prescription as F1 after alias and synonym normalisation. The two
        # are not the same number and neither is wrong — they answer different
        # questions — so this harness reports both instead of picking one:
        #   `task2_official`   the formula on raw strings, i.e. what a paper
        #                      quoting MTCMB's PR column is actually reporting
        #   `task2_normalised` the same formula after normalisation, so the gap
        #                      between the two is readable as "spelling, not
        #                      prescribing" rather than as a capability difference
        # Neither changes `score` above: the gate keeps the scorer it was
        # calibrated on (see docs/vs-public-eval-tools.md §7).
        g_plain, p_plain = _plain_set(gold_names), _plain_set(_herb_names(pred_list))
        detail["task2_official"] = _task2(len(g_plain & p_plain), len(g_plain), len(p_plain))
        detail["task2_normalised"] = _task2(sum(1 for a in g_c if a & p_c), len(g_c), len(p_c))
        if abs(f1 - raw) > 1e-12:
            detail["synonym_changed"] = True
            detail["synonym_c_grade"] = "C" in grades
        crit, warn = _safety(item, pred_list, gold_names)
        if warn:
            detail["safety_warnings"] = warn
        if crit:
            detail["contraindication"] = crit
            detail["critical"] = True
            detail["critical_kind"] = ["contraindication"]
            detail["score_before_safety"] = round(f1, 4)
            return 0.0, detail
        return f1, detail

    if item.kind == "struct":
        gold: dict = item.answer if isinstance(item.answer, dict) else {}
        if not isinstance(pred, dict) or not gold:
            return 0.0, {"reason": "not_a_dict", "format_failure": not isinstance(pred, dict)}
        per_field, critical, kinds = {}, [], set()
        changed, c_grade = [], False
        for k, gv in gold.items():
            pv = pred.get(k, "")
            f1, syn_changed, grades = field_f1(gv, pv, field=k)
            per_field[k] = round(f1, 4)
            if syn_changed:
                changed.append(k)
                c_grade = c_grade or "C" in grades
            if polarity_conflict(str(gv), str(pv), field=k) and not _same_canonical(str(gv), str(pv), k):
                per_field[k] = 0.0
                critical.append(k)
                kinds.add("polarity")
        detail = {"field_f1": per_field, "pred": pred, "gold": gold}
        rx_field = item.meta.get("safety")
        if rx_field and rx_field in gold:
            crit, warn = _safety(item, _herb_names(pred.get(rx_field, "")), _herb_names(gold[rx_field]))
            if warn:
                detail["safety_warnings"] = warn
            if crit:
                detail["contraindication"] = crit
                detail["score_before_safety"] = round(sum(per_field.values()) / len(per_field), 4)
                per_field[rx_field] = 0.0
                if rx_field not in critical:
                    critical.append(rx_field)
                kinds.add("contraindication")
        if changed:
            detail["synonym_changed"] = changed
            detail["synonym_c_grade"] = c_grade
        if critical:
            detail["critical"] = critical
            detail["critical_kind"] = sorted(kinds)
        return sum(per_field.values()) / len(per_field), detail

    return 0.0, {"reason": f"unknown kind {item.kind}"}
