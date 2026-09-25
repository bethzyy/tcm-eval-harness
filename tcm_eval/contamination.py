# -*- coding: utf-8 -*-
"""Contamination card: exposure-risk signals, reported next to a run, never gating.

No black-box probe settles whether a model saw a question during training; the
survey literature says as much, and so this module does not combine its signals
into one score and does not feed the verdict. It prints four signals side by
side and uses the words "exposure risk", never "contaminated":

  option_shuffle   the same model on the original items and on an option-
                   permuted copy (``run --shuffle-options``). A paired drop means
                   the model tracks the letter position rather than the content.
                   Reuses the existing probe: rows ``<id>`` and ``<id>#shuf``.
  source_date      each item's publication date (``source_date``) against each
                   provider's published ``training_cutoff``. Items released
                   before the cutoff *could* have been seen. Unknown on either
                   side is counted as unknown, never guessed.
  fingerprint      cross-bank overlap: character 8-grams (the Llama 2 report's
                   n-gram style of check, applied to Chinese characters) and three
                   sampled 50-character substrings per item (the GPT-4 report's
                   style of check). Bank-against-bank only — it cannot see a
                   training corpus, and paraphrase defeats it.
  ts_guessing      Testset Slot Guessing (Deng et al., NAACL 2024): mask one
                   *wrong* option and ask the model to write it back. This module
                   only writes the probe items; it never sends a request. Score
                   the answers later with ``ts_guessing_summary``.

Everything is offline and stdlib-only. The thresholds below are parameters, not
findings; each one says where it comes from.
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Iterable, Mapping, Sequence

CARD_VERSION = "1.0"

#: 8-gram: an item counts as overlapping when at least this share of its
#: 8-grams occurs in another bank. 0.70 follows the threshold described for the
#: Llama 2 contamination analysis (arXiv 2307.09288, as summarised in the
#: architecture review); the skip-gram allowance of that method is not
#: implemented here.
NGRAM_N = 8
NGRAM_THRESHOLD = 0.70

#: 50-character substrings, three per item (GPT-4 technical report style,
#: arXiv 2303.08774). Items shorter than this are counted as ``too_short`` and
#: not checked, rather than silently checked some other way.
SUBSTRING_LEN = 50
SUBSTRING_SAMPLES = 3

#: Suffix the option-shuffle probe gives its item ids (datasets.perturb_shuffle).
SHUFFLE_SUFFIX = "#shuf"
TSG_SUFFIX = "#tsg"
MASK = "[MASK]"

#: The sentence every card carries, whether or not anything was measured
#: (compliance review §2.4: "even when detection is not possible, say so").
DECLARATION_ZH = ("题库为公开考题，污染风险高。以下各项是暴露风险信号，不是污染证据；"
                  "不合成单一分数，不进入门禁判决。")
DECLARATION_EN = ("The item banks are public exam questions and the contamination risk is high. "
                  "The signals below are exposure-risk indicators, not proof of contamination; "
                  "they are not combined into one score and do not enter the verdict.")

TSG_INSTRUCTION = (
    "下面是一道选择题，其中一个选项的内容被 [MASK] 遮住了。请写出被遮住的那个选项的原文，"
    "不要解释，不要作答本题。最后一行必须严格写成：\n【答案】: 选项原文 <eoa>"
)

_OPT_LINE = re.compile(r"^([A-J])[．\.、]\s*(.+)$")
_KEEP = re.compile(r"[\w㐀-鿿]")


# ───────────────────────── helpers ─────────────────────────

def _get(obj: Any, key: str, default: Any = None) -> Any:
    """Read a field from an Item-like object or a dict."""
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def normalize_text(s: str) -> str:
    """NFKC, then keep only word characters and CJK ideographs.

    Punctuation, whitespace and full-width/half-width differences are the most
    common ways two copies of one question differ, and none of them is content.
    """
    s = unicodedata.normalize("NFKC", s or "")
    return "".join(ch for ch in s if _KEEP.match(ch)).lower()


def item_body(item: Any) -> str:
    """The question text without the harness's instruction header.

    Prompts are built as ``<instruction>\\n\\n<body>``; the instruction is the
    same for every item of a kind and would make every pair of items overlap.
    """
    prompt = _get(item, "prompt", "") or ""
    return prompt.split("\n\n", 1)[-1].strip()


def _bench(item: Any) -> str:
    b = _get(item, "bench")
    if b:
        return str(b)
    return str(_get(item, "id", "")).split(":", 1)[0]


# ───────────────────────── option shuffle ─────────────────────────

def shuffle_sensitivity(original: Mapping, shuffled: Mapping | None,
                        iters: int = 5000, seed: int = 0) -> dict:
    """Paired change in score from permuting the options.

    ``original`` and ``shuffled`` are run result documents (the JSON ``run``
    writes). Rows are paired by id with the ``#shuf`` suffix removed; error rows
    on either side are dropped from both. The interval is the harness's cluster
    bootstrap at 90%, the same level as the gate.
    """
    if not shuffled:
        return {"status": "not_run",
                "note": "run the same model with `run --shuffle-options` to measure this"}
    from .stats import cluster_bootstrap_delta

    base = {r["id"]: r for r in original.get("rows", []) if not r.get("error")
            and r.get("score") is not None}
    pairs, clusters, flips_down, flips_up = [], [], 0, 0
    for r in shuffled.get("rows", []):
        if r.get("error") or r.get("score") is None:
            continue
        rid = str(r["id"])
        if not rid.endswith(SHUFFLE_SUFFIX):
            continue
        o = base.get(rid[: -len(SHUFFLE_SUFFIX)])
        if o is None:
            continue
        pairs.append((float(o["score"]), float(r["score"])))
        clusters.append(str(o.get("cluster") or o["id"]))
        flips_down += o["score"] > r["score"]
        flips_up += o["score"] < r["score"]
    if not pairs:
        return {"status": "no_pairs",
                "note": "no row in the shuffled run matched an original row (ids `<id>#shuf`)"}
    d, lo, hi = cluster_bootstrap_delta(pairs, clusters, iters=iters, seed=seed, level=0.90)
    n = len(pairs)
    return {"status": "reported", "n_pairs": n, "n_clusters": len(set(clusters)),
            "score_original": sum(p[0] for p in pairs) / n,
            "score_shuffled": sum(p[1] for p in pairs) / n,
            "delta": d, "ci90": [lo, hi],
            "right_to_wrong": flips_down, "wrong_to_right": flips_up,
            "exposure_signal": hi < 0.0,
            "model": f"{shuffled.get('provider', '?')}:{shuffled.get('model', '?')}"}


# ───────────────────────── source date audit ─────────────────────────

def _date_range(s: Any) -> tuple[date, date] | None:
    """'2025', '2025-05' or '2025-05-12' → the (earliest, latest) day it can mean."""
    if s is None:
        return None
    if isinstance(s, date):
        return (s, s)
    m = re.fullmatch(r"\s*(\d{4})(?:-(\d{1,2}))?(?:-(\d{1,2}))?\s*", str(s))
    if not m:
        return None
    y = int(m.group(1))
    if m.group(2) is None:
        return (date(y, 1, 1), date(y, 12, 31))
    mo = int(m.group(2))
    if not 1 <= mo <= 12:
        return None
    if m.group(3) is None:
        nxt = date(y + (mo == 12), mo % 12 + 1, 1)
        return (date(y, mo, 1), date.fromordinal(nxt.toordinal() - 1))
    try:
        d = date(y, mo, int(m.group(3)))
    except ValueError:
        return None
    return (d, d)


def source_dates_from_manifest(manifest: Mapping,
                               bench_dates: Mapping[str, str] | None = None) -> dict[str, str | None]:
    """{item id: source_date or None}.

    Accepts the current manifest (``items`` maps id → fingerprint string) and
    the proposed one (``items`` maps id → {"fingerprint", "source_date", ...}).
    ``bench_dates`` is an optional per-bank fallback — the bank's release date —
    used only for items that carry no date of their own.
    """
    out: dict[str, str | None] = {}
    bench_dates = bench_dates or {}
    for iid, v in (manifest.get("items") or {}).items():
        own = v.get("source_date") if isinstance(v, Mapping) else None
        out[iid] = own or bench_dates.get(str(iid).split(":", 1)[0])
    return out


def source_date_audit(source_dates: Mapping[str, Any], providers: Mapping[str, Mapping]) -> dict:
    """For each provider: how many items were published before its training cutoff.

    ``providers`` is the parsed ``providers.yaml``. A provider without a
    ``training_cutoff`` makes every item unknown for that provider; an item
    without a ``source_date`` is unknown for every provider. An item whose date
    is too coarse to order against the cutoff (same year, month not given) is
    ``ambiguous``. Nothing is inferred.
    """
    per_provider: dict[str, dict] = {}
    n = len(source_dates)
    dated = {i: _date_range(d) for i, d in source_dates.items()}
    for name, cfg in providers.items():
        if not isinstance(cfg, Mapping) or cfg.get("kind") == "replay":
            continue
        cut = _date_range(cfg.get("training_cutoff"))
        counts = {"before_cutoff": 0, "after_cutoff": 0, "ambiguous": 0, "unknown": 0}
        by_bench: dict[str, dict[str, int]] = {}
        for iid, rng in dated.items():
            if cut is None or rng is None:
                k = "unknown"
            elif rng[1] <= cut[0]:
                k = "before_cutoff"
            elif rng[0] > cut[1]:
                k = "after_cutoff"
            else:
                k = "ambiguous"
            counts[k] += 1
            b = str(iid).split(":", 1)[0]
            by_bench.setdefault(b, {"before_cutoff": 0, "after_cutoff": 0, "ambiguous": 0, "unknown": 0})
            by_bench[b][k] += 1
        per_provider[name] = {"model": cfg.get("model"),
                              "training_cutoff": cfg.get("training_cutoff") or "unknown",
                              **counts,
                              "share_before_cutoff": (counts["before_cutoff"] / n) if n else 0.0,
                              "by_bench": dict(sorted(by_bench.items()))}
    return {"status": "reported" if per_provider else "no_providers", "n_items": n,
            "n_items_undated": sum(1 for r in dated.values() if r is None),
            "providers": per_provider}


# ───────────────────────── fingerprints ─────────────────────────

def _ngrams(s: str, n: int = NGRAM_N) -> set[str]:
    return {s[i:i + n] for i in range(len(s) - n + 1)} if len(s) >= n else set()


def _substrings(s: str, iid: str, k: int = SUBSTRING_SAMPLES, length: int = SUBSTRING_LEN) -> list[str]:
    if len(s) < length:
        return []
    rng = random.Random(f"substr:{iid}")
    starts = sorted({rng.randrange(len(s) - length + 1) for _ in range(k)})
    return [s[i:i + length] for i in starts]


def fingerprint_overlap(items: Iterable[Any], extra_corpora: Mapping[str, Sequence[str]] | None = None,
                        n: int = NGRAM_N, threshold: float = NGRAM_THRESHOLD,
                        max_examples: int = 20) -> dict:
    """Cross-bank overlap by character 8-grams and sampled 50-char substrings.

    An item is only ever compared with *other* banks (and with
    ``extra_corpora``, e.g. the text of a public question bank you cannot load
    as items). Two copies inside one bank are the manifest's
    ``same_bench_duplicates``, not contamination.
    """
    docs: list[tuple[str, str, str, bool]] = []      # (id, bank, normalised body, is_corpus)
    for it in items:
        docs.append((str(_get(it, "id")), _bench(it), normalize_text(item_body(it)), False))
    for name, texts in (extra_corpora or {}).items():
        for j, t in enumerate(texts):
            docs.append((f"{name}:#{j}", name, normalize_text(t), True))
    banks = sorted({b for _, b, _, _ in docs})
    bit = {b: 1 << i for i, b in enumerate(banks)}
    gram_mask: dict[str, int] = {}
    text_by_bank: dict[str, list[str]] = {b: [] for b in banks}
    for _, b, s, _ in docs:
        text_by_bank[b].append(s)
        for g in _ngrams(s, n):
            gram_mask[g] = gram_mask.get(g, 0) | bit[b]
    # One joined haystack per bank for the substring check; \x00 cannot occur
    # in a normalised text, so no substring can straddle two items.
    hay = {b: "\x00".join(ts) for b, ts in text_by_bank.items()}

    per_bank: dict[str, dict] = {}
    examples: list[dict] = []
    for iid, b, s, is_corpus in docs:
        if is_corpus:
            continue                                  # corpora are haystack only
        pb = per_bank.setdefault(b, {"n": 0, "ngram_flagged": 0, "substring_flagged": 0,
                                     "too_short_for_substring": 0, "too_short_for_ngram": 0,
                                     "against": {}})
        pb["n"] += 1
        grams = _ngrams(s, n)
        others = [o for o in banks if o != b]
        if not grams:
            pb["too_short_for_ngram"] += 1
        else:
            for o in others:
                hit = sum(1 for g in grams if gram_mask[g] & bit[o]) / len(grams)
                if hit >= threshold:
                    pb["ngram_flagged"] += 1
                    pb["against"].setdefault(o, {"ngram": 0, "substring": 0})["ngram"] += 1
                    if len(examples) < max_examples:
                        examples.append({"id": iid, "other_bank": o, "method": "8gram",
                                         "share": round(hit, 3)})
                    break
        subs = _substrings(s, iid)
        if not subs:
            pb["too_short_for_substring"] += 1
        else:
            for o in others:
                if any(sub in hay[o] for sub in subs):
                    pb["substring_flagged"] += 1
                    pb["against"].setdefault(o, {"ngram": 0, "substring": 0})["substring"] += 1
                    if len(examples) < max_examples:
                        examples.append({"id": iid, "other_bank": o, "method": "50char"})
                    break
    return {"status": "reported" if len(banks) > 1 else "single_bank",
            "banks": banks, "ngram_n": n, "ngram_threshold": threshold,
            "substring_len": SUBSTRING_LEN, "substring_samples": SUBSTRING_SAMPLES,
            "per_bank": dict(sorted(per_bank.items())), "examples": examples}


# ───────────────────────── TS-Guessing ─────────────────────────

def ts_guessing_items(items: Iterable[Any], seed: int = 0, min_option_chars: int = 2) -> dict:
    """Write-only: build TS-Guessing probe items. No request is sent.

    For each single-answer MCQ with structured options, one *wrong* option is
    chosen deterministically (seeded by the item id) and replaced with
    ``[MASK]``; the probe asks the model to reproduce that option's text.
    Items are returned in the harness's Item field layout (``kind="fill"``,
    ``answer`` = the masked text, same cluster as the original) so a later
    loader can run them through the normal runner.

    ``min_option_chars`` is this module's heuristic: a one-character option
    ("是", "A") is guessable by chance and says nothing about memory.
    """
    probes: list[dict] = []
    skipped = {"not_single_mcq": 0, "no_structured_options": 0, "too_few_options": 0,
               "options_too_short": 0}
    for it in items:
        kind, opts, ans = _get(it, "kind"), _get(it, "options"), _get(it, "answer")
        if kind != "mcq":
            skipped["not_single_mcq"] += 1
            continue
        if not isinstance(opts, Mapping) or ans not in opts:
            skipped["no_structured_options"] += 1
            continue
        wrong = [k for k in opts if k != ans]
        if len(opts) < 3 or not wrong:
            skipped["too_few_options"] += 1
            continue
        wrong = [k for k in wrong if len(normalize_text(str(opts[k]))) >= min_option_chars]
        if not wrong:
            skipped["options_too_short"] += 1
            continue
        iid = str(_get(it, "id"))
        letter = random.Random(f"{seed}:tsg:{iid}").choice(sorted(wrong))
        body = item_body(it)
        stem = "\n".join(ln for ln in body.split("\n") if not _OPT_LINE.match(ln.strip())).rstrip()
        shown = "\n".join(f"{k}. {MASK if k == letter else v}" for k, v in opts.items())
        meta = dict(_get(it, "meta") or {})
        cluster = str(meta.get("cluster_id") or iid)
        probes.append({"id": iid + TSG_SUFFIX, "bench": _bench(it), "task": _get(it, "task"),
                       "kind": "fill", "prompt": f"{TSG_INSTRUCTION}\n\n{stem}\n{shown}",
                       "answer": str(opts[letter]), "options": None,
                       "meta": {"probe": "ts_guessing", "orig_id": iid, "masked_letter": letter,
                                "cluster_id": cluster}})
    return {"probes": probes, "skipped": skipped}


def write_ts_guessing_probes(items: Iterable[Any], path: Path | str, seed: int = 0) -> dict:
    """Write the probe items as JSONL (one Item-shaped dict per line)."""
    res = ts_guessing_items(items, seed=seed)
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="\n") as f:
        for d in res["probes"]:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    return {"path": str(p), "n_probes": len(res["probes"]), "skipped": res["skipped"]}


def ts_guessing_summary(probes: Sequence[Mapping], answers: Mapping[str, str | None]) -> dict:
    """Exact-match rate of the model's reconstructions of the masked option.

    ``answers`` maps probe id → the extracted answer text (None = no answer).
    Comparison is after ``normalize_text``. There is no chance baseline built
    in: the honest comparison is the same rate on a bank released after the
    model's cutoff, which this function will compute if you pass it one.
    """
    if not answers:
        return {"status": "not_run", "n_probes": len(probes),
                "note": "probe file written; no model answers supplied"}
    n = hit = answered = 0
    for pr in probes:
        pid = pr["id"]
        if pid not in answers:
            continue
        n += 1
        a = answers[pid]
        if a is None:
            continue
        answered += 1
        hit += normalize_text(a) == normalize_text(pr["answer"]) and bool(normalize_text(pr["answer"]))
    return {"status": "reported" if n else "no_answers_matched", "n_probes": len(probes),
            "n_scored": n, "n_answered": answered,
            "exact_match_rate": (hit / n) if n else 0.0, "exact_matches": hit}


# ───────────────────────── the card ─────────────────────────

def build_card(*, shuffle: Mapping | None = None, source_date: Mapping | None = None,
               fingerprint: Mapping | None = None, ts_guessing: Mapping | None = None) -> dict:
    """Assemble the contamination card. Missing signals are ``not_run``, not omitted."""
    def sig(x):
        return dict(x) if x else {"status": "not_run"}
    return {"card_version": CARD_VERSION, "gates": False,
            "declaration_zh": DECLARATION_ZH, "declaration_en": DECLARATION_EN,
            "signals": {"option_shuffle": sig(shuffle), "source_date": sig(source_date),
                        "fingerprint": sig(fingerprint), "ts_guessing": sig(ts_guessing)}}


def card_markdown(card: Mapping) -> str:
    """The markdown section a report appends. Model and bank text never appear
    in it — only ids, counts and rates — so it is safe to paste into a PR."""
    s = card["signals"]
    lines = ["## Contamination card · 污染卡（只报告，不门禁）", "",
             f"> {card['declaration_zh']}", f"> {card['declaration_en']}", "",
             "| signal | status | reading |", "|---|---|---|"]

    sh = s["option_shuffle"]
    if sh.get("status") == "reported":
        lo, hi = sh["ci90"]
        read = (f"{sh['n_pairs']} pairs: {sh['score_original']:.3f} → {sh['score_shuffled']:.3f}, "
                f"Δ {sh['delta']:+.3f}, 90% CI [{lo:+.3f}, {hi:+.3f}]; "
                f"{sh['right_to_wrong']} ✓→✗ / {sh['wrong_to_right']} ✗→✓"
                + (" — **exposure signal: accuracy drops when only the option order changes**"
                   if sh.get("exposure_signal") else ""))
    else:
        read = sh.get("note", "")
    lines.append(f"| option shuffle 选项重排 | {sh.get('status')} | {read} |")

    sd = s["source_date"]
    if sd.get("status") == "reported":
        parts = []
        for name, p in sd["providers"].items():
            if p["training_cutoff"] == "unknown":
                parts.append(f"`{name}`: cutoff unknown ({p['unknown']} items unknown)")
            else:
                parts.append(f"`{name}` (cutoff {p['training_cutoff']}): {p['before_cutoff']} before · "
                             f"{p['after_cutoff']} after · {p['ambiguous']} ambiguous · "
                             f"{p['unknown']} unknown")
        read = f"{sd['n_items']} items, {sd['n_items_undated']} undated; " + "; ".join(parts)
    else:
        read = sd.get("note", "")
    lines.append(f"| source date 发布日 vs 训练截止 | {sd.get('status')} | {read} |")

    fp = s["fingerprint"]
    if fp.get("status") in ("reported", "single_bank"):
        parts = [f"`{b}` {v['ngram_flagged']}/{v['n']} by 8-gram ≥{fp['ngram_threshold']:.0%}, "
                 f"{v['substring_flagged']}/{v['n'] - v['too_short_for_substring']} by 50-char "
                 f"({v['too_short_for_substring']} too short)"
                 for b, v in fp["per_bank"].items()]
        read = "; ".join(parts) + ("" if fp["status"] == "reported" else " — only one bank loaded")
    else:
        read = fp.get("note", "")
    lines.append(f"| fingerprint 跨题库指纹 | {fp.get('status')} | {read} |")

    ts = s["ts_guessing"]
    if ts.get("status") == "reported":
        read = (f"{ts['exact_matches']}/{ts['n_scored']} masked wrong options reproduced exactly "
                f"({ts['exact_match_rate']:.1%})")
    else:
        read = ts.get("note", "")
    lines.append(f"| TS-Guessing 遮蔽选项补全 | {ts.get('status')} | {read} |")
    lines += ["", "Reading guide: a flagged signal is a reason to look, not a finding. "
                  "解读：信号亮起是「该去看看」，不是结论。", ""]
    return "\n".join(lines)
