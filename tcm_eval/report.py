# -*- coding: utf-8 -*-
"""Markdown reports: single-run summary, baseline-vs-candidate gate, and the
item manifest used for versioning and cross-benchmark leakage checks.

The gate changed direction in v0.3, and that is the most important thing in
this file. v0.1 asked "can we prove the candidate got worse?" and passed when
it could not. On a 48-item slice spread over 17 tasks the answer is always no,
so the gate passed everything — it was decoration. The question is now the one
a release actually needs answered: **has the candidate shown it is not worse?**

    PASS          lower bound of the paired interval  >  -delta
    FAIL          upper bound                         <  -delta
    INCONCLUSIVE  the interval straddles -delta

INCONCLUSIVE blocks. A slice too small to tell is not a passing slice, and the
report says how many items it would have taken.

Error rows are excluded from every mean — a 429 is not a wrong answer — but
they are not free either. A candidate that times out on the hardest items and
is then measured on the easy ones that survived would look non-inferior for
the wrong reason. So the gate also goes INCONCLUSIVE when the candidate lost
more than `MAX_ERROR_RATE` of its items to errors (`candidate_error_rate`), or
when the items it lost were ones the baseline scored markedly lower on than
the rest (`asymmetric_errors`) — the survivorship signature.

Per-task rows are diagnostics, not verdicts: they point at where to look, are
corrected for multiplicity with Benjamini-Hochberg at q=0.10, and never decide
the exit code on their own.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

from .datasets import Item
from .safety import CAVEAT as SAFETY_CAVEAT
from .stats import (benjamini_hochberg, bootstrap_asl, cluster_bootstrap_delta, cluster_mean_ci,
                    clustered_mcnemar, icc_and_design_effect, icc_estimate, mcnemar,
                    noninferiority, paired_n_for_noninferiority, pass_probability_if_equal,
                    wilson)

#: Default non-inferiority margin for the overall score. 0.03 is roughly the
#: smallest change worth acting on; 0.05 (the v0.1 threshold) is about 2.4
#: questions out of 48, which is inside the noise on any slice this size.
DEFAULT_DELTA = 0.03

#: Per-task margin. Looser than overall because task slices are much smaller.
TASK_DELTA = 0.05

#: False-discovery rate for the per-task diagnostics.
FDR_Q = 0.10

#: Below this many items a single-run report marks a task underpowered.
MIN_N_TASK = 20

#: Share of a run's items that may be error rows before the comparison is
#: declared unable to tell. 2% of 800 is 16 items; past that the rows that did
#: score are no longer a sample of the slice that was asked.
MAX_ERROR_RATE = 0.02

#: The asymmetry check is a heuristic signal, not a test: a one-sided z on
#: the baseline's scores for the items the candidate lost, treating items as
#: independent, plus a floor on the effect size so that a large n cannot turn
#: a two-point difference into a verdict. Both must hold.
ASYMMETRY_Z = 1.645
ASYMMETRY_GAP = 0.10

#: A difference in truncation rate between the two runs above this is called
#: out: it means max_tokens (or the model's verbosity) changed, and the score
#: delta is partly a configuration effect.
TRUNCATION_GAP = 0.05


class ReportError(ValueError):
    """A result file that cannot be compared (missing keys, not JSON)."""


def _load(p: Path) -> dict:
    p = Path(p)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ReportError(f"{p}: not a readable JSON result file ({e})") from e
    if not isinstance(d, dict) or not isinstance(d.get("rows"), list):
        raise ReportError(f"{p}: not a run result (no `rows` list)")
    for k in ("run_id", "provider", "model"):
        d.setdefault(k, "?")
    return d


def _rows_ok(d: dict) -> list[dict]:
    return [r for r in d["rows"] if not r.get("error")]


def _interval(values: list[float], clusters: list[str]) -> tuple[float, float]:
    """A 95% interval that behaves at the edges *and* respects clustering.

    The cluster-robust sandwich collapses to zero width when every item scored
    the same — six correct answers out of six would print 1.00–1.00, which
    claims certainty a six-item sample cannot have. Wilson handles that corner
    correctly but assumes independence. So binary scores use Wilson evaluated at
    the **effective** sample size, which is both edge-safe and cluster-aware;
    partial-credit scores keep the cluster-robust t interval, where the
    degenerate case does not arise in practice.
    """
    n = len(values)
    if n == 0:
        return (0.0, 1.0)
    if all(v in (0.0, 1.0) for v in values):
        _, _, n_eff = icc_and_design_effect(values, clusters)
        n_eff = max(1.0, n_eff)
        return wilson(sum(values) / n * n_eff, int(round(n_eff)))
    _, lo, hi = cluster_mean_ci(values, clusters)
    return (lo, hi)


def _icc_line(values: list[float], clusters: list[str]) -> tuple[float, float, float, str]:
    """(rho, deff, n_eff, note) where note explains a clipped negative ICC."""
    rho, deff, n_eff = icc_and_design_effect(values, clusters)
    raw = icc_estimate(values, clusters)
    note = f" (negative estimate {raw:.2f}, reported as 0)" if raw < -1e-9 else ""
    return rho, deff, n_eff, note


def run_markdown(p: Path) -> str:
    d = _load(p)
    s = d["summary"]
    ok = _rows_ok(d)
    clusters = [r.get("cluster") or r["id"] for r in ok]
    values = [r["score"] for r in ok]
    rho, deff, n_eff, icc_note = _icc_line(values, clusters)

    head = [f"# {d['run_id']}  ·  {d['provider']}:{d['model']}", f"{d.get('label','')}  ",
            f"scored **{s['n']}** · overall **{s['overall']:.3f}** · "
            f"format failures {s.get('format_failure_rate', 0):.1%} · "
            f"critical errors {s.get('critical_error_rate', 0):.1%} · "
            f"truncated {s.get('truncated_rate', 0):.1%} · "
            f"provider errors {s.get('errors', 0)} · cache hits {d.get('cache_hits', 0)}"]
    head.append(_critical_line(s))
    head.append(_open_line(d, s))
    if d.get("aborted"):
        head.append(f"**⚠ this run was aborted: {d.get('abort_reason')}** — "
                    f"{s['n']} of {d.get('n_requested', '?')} items scored")
    if s.get("errors_by_kind"):
        head.append("errors by kind: " + ", ".join(f"{k} {v}" for k, v in sorted(s["errors_by_kind"].items())))
    if d.get("served_models"):
        head.append(f"served model(s): `{'`, `'.join(d['served_models'])}` · "
                    f"scorer `{d.get('scorer_version', '?')}` · forcing `{d.get('forcing', 'off')}`")
    elif d.get("served_model_reported") is False:
        head.append("served model: *not reported by the endpoint* — alias drift cannot be detected "
                    f"on this run · scorer `{d.get('scorer_version', '?')}`")

    lines = head + ["", "| task | n | score | 95% CI | |", "|---|---:|---:|:--:|---|"]
    by_task_rows: dict[str, list[dict]] = {}
    for r in ok:
        by_task_rows.setdefault(f"{r['bench']}/{r['task']}", []).append(r)
    for k, rs in sorted(by_task_rows.items()):
        n = len(rs)
        vals = [r["score"] for r in rs]
        lo, hi = _interval(vals, [r.get("cluster") or r["id"] for r in rs])
        lines.append(f"| {k} | {n} | {sum(vals) / n:.3f} | {lo:.2f}–{hi:.2f} | "
                     f"{'⚠ underpowered' if n < MIN_N_TASK else ''} |")
    olo, ohi = _interval(values, clusters)
    lines.append(f"| **overall** | {s['n']} | **{s['overall']:.3f}** | {olo:.2f}–{ohi:.2f} | |")

    lines += ["",
              f"> Intervals are cluster-robust at 95%: sub-questions that share one case body are "
              f"one observation, not several. ICC {rho:.2f}{icc_note}, design effect {deff:.2f}, so this "
              f"slice of {s['n']} items is worth about **{n_eff:.0f} independent items**.",
              f"> Proving a 3-point non-regression needs roughly "
              f"{paired_n_for_noninferiority(DEFAULT_DELTA)} paired items; a 5-point one about "
              f"{paired_n_for_noninferiority(TASK_DELTA)}."]
    lines.append(f"> {SAFETY_CAVEAT}")
    if d.get("forcing") == "all" and s.get("overall_before_forcing") is not None:
        lines.append(f"> Before the extraction pass the score was "
                     f"{s['overall_before_forcing']:.3f}, after it {s['overall']:.3f}. "
                     f"That gap is format compliance, not knowledge.")
    return "\n".join(lines) + "\n"


def _critical_line(s: dict) -> str:
    """Critical errors split by kind, safety warnings, and synonym-changed verdicts."""
    return (f"critical: polarity {s.get('critical_polarity_rate', 0):.1%} · "
            f"contraindication {s.get('critical_contraindication_rate', 0):.1%} · "
            f"items with safety warnings {s.get('safety_warning_items', 0)} · "
            f"verdicts changed by synonym normalisation {s.get('synonym_changed', 0)} "
            f"(of which rest on a C-grade group: {s.get('synonym_changed_c_grade', 0)})")


def _open_line(d: dict, s: dict) -> str:
    n = d.get("open_skipped", s.get("open_skipped", 0)) or 0
    by = d.get("open_skipped_by_task") or s.get("open_skipped_by_task") or {}
    tail = (" — " + ", ".join(f"{k} {v}" for k, v in sorted(by.items()))) if by else ""
    outside = d.get("open_outside_slice") or 0
    extra = (f"; {outside} more open items in the selected tasks were outside this slice"
             if outside else "")
    err_open = sum(1 for r in d.get("skipped_open_rows") or [] if r.get("error"))
    extra += (f"; for reference, {err_open} of the skipped open rows were provider errors "
              f"(not part of any rate)" if err_open else "")
    return (f"open items skipped: {n} (kind=open: not sent to the model, not scored, "
            f"not in any mean){tail}{extra}")


def _error_asymmetry(bi: dict[str, dict], cand_err_ids: list[str]) -> tuple[float | None, float | None, float]:
    """(mean baseline score on the items the candidate lost, mean on the rest, z).

    If the candidate's error rows are the items the baseline found hard, the
    rows that survived are an easier slice than the one the baseline was
    scored on — survivorship, and the comparison is biased in the candidate's
    favour. z is one-sided: how many standard errors *lower* the lost items
    scored on the baseline.
    """
    lost = [bi[i]["score"] for i in cand_err_ids if i in bi]
    rest = [r["score"] for i, r in bi.items() if i not in set(cand_err_ids)]
    if len(lost) < 3 or len(rest) < 3:
        return (sum(lost) / len(lost) if lost else None, sum(rest) / len(rest) if rest else None, 0.0)
    ml, mr = sum(lost) / len(lost), sum(rest) / len(rest)
    var = sum((v - mr) ** 2 for v in rest) / (len(rest) - 1)
    se = math.sqrt(var / len(lost) + var / len(rest)) if var > 0 else 0.0
    z = (mr - ml) / se if se > 0 else 0.0
    return (ml, mr, z)


def compare_full(base_p: Path, cand_p: Path, delta: float = DEFAULT_DELTA,
                 task_delta: float = TASK_DELTA, strict: bool = False,
                 iters: int = 20000, max_error_rate: float = MAX_ERROR_RATE,
                 redact_gold: bool = True) -> dict:
    """The gate. Returns a dict with `markdown`, `verdict`, and the numbers
    behind it (`delta`, `ci`, `n_pairs`, `n_clusters`, `reasons`).

    Everything is measured on the items both runs share, rows that failed at the
    provider are dropped from both sides, and the resampling unit is the case,
    not the question.
    """
    if not 0.0 <= max_error_rate <= 1.0:
        raise ValueError(f"max_error_rate must be within [0, 1], got {max_error_rate}")
    b, c = _load(base_p), _load(cand_p)
    bi = {r["id"]: r for r in _rows_ok(b)}
    ci = {r["id"]: r for r in _rows_ok(c)}
    b_err = [r["id"] for r in b["rows"] if r.get("error")]
    c_err = [r["id"] for r in c["rows"] if r.get("error")]
    errs = len(b_err) + len(c_err)
    shared = sorted(set(bi) & set(ci))
    drift = [i for i in shared if bi[i].get("fingerprint") != ci[i].get("fingerprint")]

    warnings: list[str] = []
    reasons: list[str] = []
    if b.get("scorer_version") and b.get("scorer_version") != c.get("scorer_version"):
        warnings.append("**The two runs were scored by different versions of `scoring.py`.** "
                        "Their numbers are not comparable; re-score one of them before reading "
                        "anything below.")
    bm, cm = set(b.get("served_models") or []), set(c.get("served_models") or [])
    if bm and cm and bm != cm and b.get("provider") == c.get("provider") and b.get("model") == c.get("model"):
        warnings.append(f"Same configured model name but different served ids "
                        f"({', '.join(sorted(bm))} vs {', '.join(sorted(cm))}) — the alias moved "
                        f"under you.")
    if drift:
        warnings.append(f"Prompt drift on {len(drift)} shared items: same id, different prompt hash.")
    if b.get("forcing") != c.get("forcing"):
        warnings.append(f"Different answer-forcing settings ({b.get('forcing')} vs {c.get('forcing')}); "
                        f"one run had a second extraction pass and the other did not.")
    for name, d in (("baseline", b), ("candidate", c)):
        if d.get("aborted"):
            warnings.append(f"The {name} run was **aborted** ({d.get('abort_reason')}); "
                            f"it covers {d['summary']['n'] if d.get('summary') else '?'} of "
                            f"{d.get('n_requested', '?')} items.")
    bt = (b.get("summary") or {}).get("truncated_rate", 0.0) or 0.0
    ct = (c.get("summary") or {}).get("truncated_rate", 0.0) or 0.0
    if abs(bt - ct) > TRUNCATION_GAP:
        warnings.append(f"Truncation rate differs ({bt:.1%} vs {ct:.1%}): responses cut off by "
                        f"`max_tokens` are a configuration effect, and part of any Δ below is that, "
                        f"not knowledge.")

    # ── candidate error rows: excluded from the means, but not free ──
    n_c = len(c["rows"])
    c_rate = len(c_err) / n_c if n_c else 0.0
    if n_c and c_rate > max_error_rate:
        reasons.append("candidate_error_rate")
    lost_mean, rest_mean, asym_z = _error_asymmetry(bi, c_err)
    asym_gap = (rest_mean - lost_mean) if (lost_mean is not None and rest_mean is not None) else 0.0
    if lost_mean is not None and asym_z > ASYMMETRY_Z and asym_gap >= ASYMMETRY_GAP:
        reasons.append("asymmetric_errors")
    n_b = len(b["rows"])
    b_rate = len(b_err) / n_b if n_b else 0.0
    c_err_by_task: dict[str, int] = {}
    for r in c["rows"]:
        if r.get("error"):
            k = f"{r['bench']}/{r['task']}"
            c_err_by_task[k] = c_err_by_task.get(k, 0) + 1

    by: dict[str, list[tuple[float, float]]] = {}
    by_cluster: dict[str, list[str]] = {}
    pairs_all: list[tuple[float, float]] = []
    clusters_all: list[str] = []
    down = up = 0
    worse: list[str] = []
    for i in shared:
        k = f"{bi[i]['bench']}/{bi[i]['task']}"
        pair = (bi[i]["score"], ci[i]["score"])
        cl = bi[i].get("cluster") or i
        by.setdefault(k, []).append(pair)
        by_cluster.setdefault(k, []).append(cl)
        pairs_all.append(pair)
        clusters_all.append(cl)
        if pair[0] > pair[1]:
            down += 1
            worse.append(i)
        elif pair[0] < pair[1]:
            up += 1

    lines = ["# Regression gate", "",
             f"baseline **{b['run_id']}** ({b['provider']}:{b['model']})  →  "
             f"candidate **{c['run_id']}** ({c['provider']}:{c['model']})",
             f"shared items: {len(shared)} · only-in-baseline {len(set(bi) - set(ci))} · "
             f"only-in-candidate {len(set(ci) - set(bi))}"
             + (f" · provider errors excluded: {errs}" if errs else "")
             + f" · cache hits {b.get('cache_hits', 0)} / {c.get('cache_hits', 0)}"]
    bs, cs = b.get("summary") or {}, c.get("summary") or {}
    lines += ["", f"- critical errors, baseline → candidate: polarity "
                  f"{bs.get('critical_polarity_rate', 0):.1%} → {cs.get('critical_polarity_rate', 0):.1%} · "
                  f"contraindication {bs.get('critical_contraindication_rate', 0):.1%} → "
                  f"{cs.get('critical_contraindication_rate', 0):.1%}",
              f"- open items skipped: {b.get('open_skipped', 0) or 0} / {c.get('open_skipped', 0) or 0} "
              f"(not sent, not scored)",
              f"- {SAFETY_CAVEAT}"]
    if warnings:
        lines += [""] + [f"> ⚠ {w}" for w in warnings]
    if b_err:
        lines += ["", f"> baseline error rows: {len(b_err)} of {n_b} ({b_rate:.1%}); those items "
                      f"are missing from the comparison on both sides"]
    if c_err:
        lines += ["", f"> candidate error rows: {len(c_err)} of {n_c} ({c_rate:.1%}; limit "
                      f"{max_error_rate:.0%}) — by task: "
                      + ", ".join(f"{k} {v}" for k, v in sorted(c_err_by_task.items()))]
        if "candidate_error_rate" not in reasons and (len(c_err) + 1) / n_c > max_error_rate:
            # The rule is "more than" the limit and stays that way; a reader
            # should still see when a verdict sits on the line.
            lines.append(f"> **at the limit: one more error row would make this INCONCLUSIVE** "
                         f"(`candidate_error_rate`, {len(c_err) + 1}/{n_c} > {max_error_rate:.0%})")
        if lost_mean is not None and rest_mean is not None:
            lines.append(f"> on the baseline those {len(c_err)} items scored **{lost_mean:.3f}** "
                         f"against **{rest_mean:.3f}** for the rest (z = {asym_z:.2f}; the "
                         f"heuristic flags z > {ASYMMETRY_Z} with a gap ≥ {ASYMMETRY_GAP}); a large "
                         f"gap means the candidate lost the hard items and the survivors are an "
                         f"easier slice")
    open_err = [sum(1 for r in d.get("skipped_open_rows") or [] if r.get("error")) for d in (b, c)]
    if any(open_err):
        lines += ["", f"> for reference only: provider errors on skipped open rows, baseline "
                      f"{open_err[0]} / candidate {open_err[1]} — those items are not scored, so they "
                      f"take no part in the error-rate rule"]

    # ── per-task diagnostics, multiplicity-corrected ──
    task_rows, pvals = [], []
    for k, pairs in sorted(by.items()):
        cls = by_cluster[k]
        n = len(pairs)
        mb = sum(p[0] for p in pairs) / n
        mc = sum(p[1] for p in pairs) / n
        binary = all(x in (0.0, 1.0) for pair in pairs for x in pair)
        # Binary tasks get the exact clustered McNemar; partial-credit tasks get
        # the bootstrap's achieved significance level. Both are real p-values, so
        # Benjamini–Hochberg below now corrects something. The previous sentinel
        # 0.0/1.0 made the correction inert for every fill and struct task.
        pv = clustered_mcnemar(pairs, cls) if binary else \
            bootstrap_asl(pairs, cls, iters=2000)
        task_rows.append((k, n, mb, mc, mc - mb))
        pvals.append(pv)
    flagged = benjamini_hochberg(pvals, FDR_Q)

    lines += ["", "| task | n | baseline | candidate | Δ | p | |", "|---|---:|---:|---:|---:|---:|---|"]
    review: list[str] = []
    for (k, n, mb, mc, d), pv, flag in zip(task_rows, pvals, flagged):
        if d < -task_delta and flag:
            mark = "🔴"
            review.append(f"{k} (Δ{d:+.3f}, n={n})")
        elif d < -task_delta:
            mark = "⚠ unproven"
        elif d > task_delta and flag:
            mark = "🟢"
        else:
            mark = ""
        lines.append(f"| {k} | {n} | {mb:.3f} | {mc:.3f} | {d:+.3f} | {pv:.3f} | {mark} |")

    # ── the gate itself ──
    # The verdict is settled here, in full — interval, --strict, reason codes —
    # before a single 🟢/🔴/⚠ is drawn, so no line of the report can disagree
    # with the last one. (The overall row used to be marked from the interval
    # alone and showed 🟢 five lines above "→ INCONCLUSIVE".)
    verdict = "INCONCLUSIVE"
    stat_verdict = "INCONCLUSIVE"
    d = lo = hi = 0.0
    n_clusters = len(set(clusters_all))
    if shared:
        stat_verdict, d, lo, hi = noninferiority(pairs_all, delta, clusters_all, iters=iters)
        verdict = stat_verdict
    if review and strict:
        verdict = "FAIL"
    if reasons and verdict != "FAIL":
        verdict = "INCONCLUSIVE"
    if shared:
        ob = sum(p[0] for p in pairs_all) / len(shared)
        oc = sum(p[1] for p in pairs_all) / len(shared)
        rho, deff, n_eff, icc_note = _icc_line([p[1] for p in pairs_all], clusters_all)
        need = paired_n_for_noninferiority(delta)
        msq = sum((p[1] - p[0]) ** 2 for p in pairs_all) / len(shared)
        p_pass = pass_probability_if_equal(delta, msq, n_eff)
        mark = {"PASS": "🟢", "FAIL": "🔴", "INCONCLUSIVE": "⚠"}[verdict]
        lines += ["", f"| **overall** | {len(shared)} | **{ob:.3f}** | **{oc:.3f}** | "
                      f"**{d:+.3f}** | | {mark} |", "",
                  f"- non-inferiority margin δ = {delta}; 90% paired interval for Δ is "
                  f"[{lo:+.3f}, {hi:+.3f}]",
                  f"- clusters respected: ICC {rho:.2f}{icc_note}, design effect {deff:.2f}, "
                  f"effective n ≈ {n_eff:.0f} (nominal {len(shared)}, {n_clusters} clusters)",
                  f"- McNemar on the {down + up} disagreements ({down} ✓→✗, {up} ✗→✓): "
                  f"p = {mcnemar(down, up):.4f}",
                  f"- proving non-inferiority at δ={delta} needs roughly {need} paired items",
                  f"- **at this n, a model that is truly equal to the baseline would PASS "
                  f"{p_pass:.0%} of the time**; the rest of the time this gate says INCONCLUSIVE, "
                  f"which is a statement about the slice, not the model"]
        if stat_verdict == "INCONCLUSIVE" and not reasons:
            lines.append(f"- **the interval straddles −{delta}, so this run neither showed a "
                         f"regression nor ruled one out.** That is a blocking result, not a pass: "
                         f"run a larger slice (≈{need} items) or accept the risk explicitly with "
                         f"`--allow-inconclusive --reason \"…\"`.")
        elif reasons and stat_verdict != verdict:
            lines.append(f"- the interval alone would have said **{stat_verdict}**; the reason "
                         f"codes below override it, because the items it was computed on are "
                         f"not the slice that was asked")
    if review:
        lines += ["", "**Tasks that regressed with evidence** (BH-corrected at q="
                  f"{FDR_Q}): " + "; ".join(review)
                  + (" — `--strict`: this decides the verdict" if strict else "")]

    if reasons and verdict != "FAIL":
        why = {"candidate_error_rate":
                   f"candidate lost {len(c_err)}/{n_c} items ({c_rate:.1%}) to provider errors, "
                   f"over the {max_error_rate:.0%} limit — the rows that scored are not a sample "
                   f"of the slice that was asked",
               "asymmetric_errors":
                   f"the items the candidate lost scored {lost_mean:.3f} on the baseline against "
                   f"{rest_mean:.3f} for the rest (z = {asym_z:.2f}): the hard items are the ones "
                   f"missing, so the survivors flatter the candidate"}
        lines += ["", "**INCONCLUSIVE — reason codes:** " + ", ".join(f"`{r}`" for r in reasons)]
        lines += [f"- `{r}`: {why[r]}" for r in reasons]
        lines.append("- error rows are still excluded from every mean; this verdict says the "
                     "means cannot be trusted to compare, not that the candidate regressed. "
                     "Re-run the errored items (the cache keeps the rest) and compare again.")

    lines += ["", f"→ **{verdict}**"]

    # Headline: the conclusion and its reason on the first line a reader sees,
    # not fifty lines down after the tables.
    short = {"candidate_error_rate": f"candidate lost {len(c_err)}/{n_c} items to provider "
                                     f"errors ({c_rate:.1%} > {max_error_rate:.0%})",
             "asymmetric_errors": f"the lost items were the hard ones (baseline "
                                  f"{(lost_mean or 0):.3f} on them vs {(rest_mean or 0):.3f})"}
    if not shared:
        headline = "**Verdict: INCONCLUSIVE** — no shared items to compare"
    elif reasons and verdict == "INCONCLUSIVE":
        headline = (f"**Verdict: INCONCLUSIVE** — " + "; ".join(f"`{r}`: {short[r]}" for r in reasons)
                    + f". The Δ of {d:+.3f} below is measured on the items that survived, not on "
                      f"the slice that was asked; the interval alone would have said {stat_verdict}.")
    elif verdict == "INCONCLUSIVE":
        headline = (f"**Verdict: INCONCLUSIVE** — Δ {d:+.3f}, 90% CI [{lo:+.3f}, {hi:+.3f}] "
                    f"straddles −{delta}; {len(shared)} shared items ({n_clusters} clusters) "
                    f"are too few to tell.")
    elif verdict == "FAIL":
        headline = (f"**Verdict: FAIL** — Δ {d:+.3f}, 90% CI [{lo:+.3f}, {hi:+.3f}]"
                    + (f"; `--strict` and a task regressed with evidence" if review and strict
                       else f"; the upper bound is below −{delta}") + ".")
    else:
        headline = (f"**Verdict: PASS** — Δ {d:+.3f}, 90% CI [{lo:+.3f}, {hi:+.3f}]; the lower "
                    f"bound clears −{delta} on {len(shared)} shared items ({n_clusters} clusters).")
    lines[1:1] = ["", headline]
    if worse:
        lines += ["", "<details><summary>items that got worse</summary>", ""]
        for i in worse[:50]:
            if redact_gold:
                # A gate report gets pasted into PR comments and uploaded as an
                # artifact. With a private question bank the gold answers must
                # not travel with it; `--show-gold` opts back in.
                lines.append(f"- `{i}` base {bi[i]['score']:.2f} → cand {ci[i]['score']:.2f}")
            else:
                lines.append(f"- `{i}` gold {bi[i].get('gold')} · base {bi[i].get('pred')} → "
                             f"cand {ci[i].get('pred')}")
        if redact_gold:
            lines.append("- *(gold answers and predictions redacted; pass `--show-gold` to include them)*")
        lines += ["", "</details>"]
    return {"markdown": "\n".join(lines) + "\n", "verdict": verdict, "delta": d,
            "ci": [lo, hi], "n_pairs": len(shared), "n_clusters": n_clusters,
            "reasons": reasons, "candidate_error_rate": c_rate,
            "baseline_error_rate": b_rate, "interval_verdict": stat_verdict,
            "headline": headline,
            "baseline": b["run_id"], "candidate": c["run_id"], "margin": delta}


def compare(base_p: Path, cand_p: Path, delta: float = DEFAULT_DELTA,
            task_delta: float = TASK_DELTA, strict: bool = False,
            iters: int = 20000, max_error_rate: float = MAX_ERROR_RATE,
            redact_gold: bool = True) -> tuple[str, str]:
    """Return (markdown, verdict) with verdict in PASS / FAIL / INCONCLUSIVE."""
    r = compare_full(base_p, cand_p, delta, task_delta, strict, iters, max_error_rate, redact_gold)
    return r["markdown"], r["verdict"]


def manifest(items: list[Item], problems: list[dict] | None = None) -> dict:
    """Item fingerprints, cluster structure, duplicates, and invalid items.

    The same question body appearing in two benchmarks means a model that saw
    one has effectively seen the other, so a "held-out" set built from both is
    not held out. The same body appearing twice in *one* bench is one
    observation; the loader already gives those a shared cluster id, and they
    are listed here so the count is visible.
    """
    body: dict[str, list[str]] = {}
    for it in items:
        key = it.prompt.split("\n\n", 1)[-1].strip()
        body.setdefault(key, []).append(it.id)
    dups = [ids for ids in body.values() if len({i.split(":")[0] for i in ids}) > 1]
    same_bench = [sorted(ids) for ids in body.values()
                  if len(ids) > 1 and len({i.split(":")[0] for i in ids}) == 1]
    clusters: dict[str, int] = {}
    for it in items:
        clusters[it.cluster] = clusters.get(it.cluster, 0) + 1
    return {"n": len(items),
            "per_bench": {b: sum(1 for it in items if it.bench == b)
                          for b in sorted({it.bench for it in items})},
            "per_kind": {k: sum(1 for it in items if it.kind == k)
                         for k in sorted({it.kind for it in items})},
            "clusters": len(clusters),
            "largest_cluster": max(clusters.values()) if clusters else 0,
            "cross_bench_duplicates": dups,
            "same_bench_duplicates": same_bench,
            "invalid_items": problems or [],
            # Scorable but worth knowing: upstream quirks the loader normalised
            # (duplicate option texts) or could not (a LitData gold that is not
            # a verbatim span).
            "notes": [{"id": it.id, "note": n} for it in items for n in it.meta.get("load_notes", [])],
            "items": {it.id: it.fingerprint for it in items}}
