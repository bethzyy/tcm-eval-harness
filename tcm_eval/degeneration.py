"""Repetition-loop detection: tell "stuck in a loop" from "ran out of room".

A response that hit ``max_tokens`` can mean two very different things. Either
the model was answering a long question legitimately and the budget ran out, or
it fell into a cycle — ``鹿角片、鹿角霜、鹿角胶、鹿角片、鹿角霜、鹿角胶、…`` —
and would still be cycling at 50k tokens. Both are recorded as ``truncated``;
only the second is a generation failure that no larger budget fixes. On
BianCang-Qwen2.5-7B (Q4_K_M) 31 of 500 items were truncated and 30 of those
were cycles, concentrated in the formula and prescription tasks; reading the
task mean alone said "does not know the formula", which was wrong.

The flag changes no score. A deployed model that cycles is broken for its user
whether or not we can name the failure, so the row keeps its 0. What the flag
does is make the per-task breakdown in ``compare`` show where the zeros came
from: knowledge, format, budget, or a loop.

Two checks, both on the characters served, both cheap enough to run at report
time over a stored run:

1. **Tail periodicity** — the text ends with ``k`` consecutive copies of one
   block of ``p`` characters, ``k ≥ 3`` and ``k·p ≥ 24``. Cycles with or without
   delimiters (``菊花、`` × 30, `` 炒莱菔子15g`` × 14, ``治法：`` × 6) all end
   this way, because a cycle that stopped on its own is not the failure we are
   looking for.
2. **Split on the extraction marker** — with ``--forcing all`` the row's ``raw``
   is the first pass followed by ``--- extraction pass ---`` and a second,
   usually short, usually sane reply. A tail check on the whole string would
   look only at the sane tail and miss every loop. Each part is checked on its
   own.

Blocks made only of punctuation or rule characters are ignored so a markdown
divider is not reported as a loop.
"""
from __future__ import annotations

#: The marker `runner` inserts between the first response and the extraction
#: pass. Kept here as the one spelling both modules import.
EXTRACTION_MARKER = "\n\n--- extraction pass ---\n"

DEFAULT_MIN_REPEATS = 3
DEFAULT_MAX_PERIOD = 400
DEFAULT_MIN_SPAN = 24

#: Characters a block may consist of without counting as a loop.
_RULE_CHARS = set(" \t\r\n=-—_*#·.。…,，、;；:：!！?？|+~—/\\「」『』<>《》()（）[]【】\"'`")


def tail_cycle(text: str, *, min_repeats: int = DEFAULT_MIN_REPEATS,
               max_period: int = DEFAULT_MAX_PERIOD, min_span: int = DEFAULT_MIN_SPAN) -> dict | None:
    """The longest cyclic run that the *end* of ``text`` is made of, or None.

    Returns ``{"period", "repeats", "span", "unit"}`` for the match with the
    largest span ``period × repeats``. Periods up to ``max_period`` are tried;
    a cycle longer than that (a 600-character case analysis repeated twice) is
    not a loop, it is a model retelling its answer, and the ``≥ 3 repeats`` rule
    would not have caught it anyway.
    """
    t = text.rstrip()
    n = len(t)
    best: dict | None = None
    top = min(max_period, n // min_repeats)
    for p in range(1, top + 1):
        unit = t[n - p:]
        k = 1
        while n - (k + 1) * p >= 0 and t[n - (k + 1) * p: n - k * p] == unit:
            k += 1
        if k < min_repeats:
            continue
        span = k * p
        if span < min_span:
            continue
        if not unit.strip("".join(_RULE_CHARS)):
            continue
        if best is None or span > best["span"]:
            best = {"period": p, "repeats": k, "span": span, "unit": unit[:40]}
    return best


def detect(raw: str, **kw) -> dict | None:
    """Loop evidence anywhere in a stored ``raw`` (first pass and extraction
    pass checked separately), or None when the text shows no cycle."""
    best: dict | None = None
    parts = raw.split(EXTRACTION_MARKER) if raw else []
    for i, part in enumerate(parts):
        hit = tail_cycle(part, **kw)
        if hit is None:
            continue
        hit = dict(hit, pass_index=i)
        if best is None or hit["span"] > best["span"]:
            best = hit
    return best


def is_degenerate(raw: str, **kw) -> bool:
    return detect(raw, **kw) is not None


def row_loop(row: dict) -> dict | None:
    """Cycle evidence for a result row, whatever wrote it.

    Rows written since the flag carry ``degeneration``; for older rows (every
    committed run before 2026-12-03) the evidence is computed from the stored
    ``raw``, so a report over an old file shows the same breakdown as a new
    one. ``None`` means "no cycle" in both cases.
    """
    if "degeneration" in row:
        return row["degeneration"]
    return detect(row.get("raw") or "")


def is_answer_loop(row: dict) -> bool:
    """The *scored* response cycled (first pass). A loop confined to the
    extraction pass left the first answer in place and is a different fact."""
    ev = row_loop(row)
    return bool(ev) and ev.get("pass_index", 0) == 0
