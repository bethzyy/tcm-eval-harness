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

Per-task rows are diagnostics, not verdicts: they point at where to look, are
corrected for multiplicity with Benjamini-Hochberg at q=0.10, and never decide
the exit code on their own.
"""
from __future__ import annotations

import json
from pathlib import Path

from .datasets import Item
from .stats import (benjamini_hochberg, bootstrap_asl, cluster_bootstrap_delta, cluster_mean_ci,
                    clustered_mcnemar, icc_and_design_effect, mcnemar,
                    noninferiority, paired_n_for_noninferiority, wilson)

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


def _load(p: Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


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


def run_markdown(p: Path) -> str:
    d = _load(p)
    s = d["summary"]
    ok = _rows_ok(d)
    clusters = [r.get("cluster") or r["id"] for r in ok]
    values = [r["score"] for r in ok]
    rho, deff, n_eff = icc_and_design_effect(values, clusters)

    head = [f"# {d['run_id']}  ·  {d['provider']}:{d['model']}", f"{d.get('label','')}  ",
            f"scored **{s['n']}** · overall **{s['overall']:.3f}** · "
            f"format failures {s.get('format_failure_rate', 0):.1%} · "
            f"critical errors {s.get('critical_error_rate', 0):.1%} · "
            f"provider errors {s.get('errors', 0)} · cache hits {d['cache_hits']}"]
    if d.get("served_models"):
        head.append(f"served model(s): `{'`, `'.join(d['served_models'])}` · "
                    f"scorer `{d.get('scorer_version', '?')}` · forcing `{d.get('forcing', 'off')}`")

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
              f"one observation, not several. ICC {rho:.2f}, design effect {deff:.2f}, so this "
              f"slice of {s['n']} items is worth about **{n_eff:.0f} independent items**.",
              f"> Proving a 3-point non-regression needs roughly "
              f"{paired_n_for_noninferiority(DEFAULT_DELTA)} paired items; a 5-point one about "
              f"{paired_n_for_noninferiority(TASK_DELTA)}."]
    if d.get("forcing") == "all" and s.get("overall_before_forcing") is not None:
        lines.append(f"> Before the extraction pass the score was "
                     f"{s['overall_before_forcing']:.3f}, after it {s['overall']:.3f}. "
                     f"That gap is format compliance, not knowledge.")
    return "\n".join(lines) + "\n"


def compare(base_p: Path, cand_p: Path, delta: float = DEFAULT_DELTA,
            task_delta: float = TASK_DELTA, strict: bool = False,
            iters: int = 20000) -> tuple[str, str]:
    """Return (markdown, verdict) with verdict in PASS / FAIL / INCONCLUSIVE.

    Everything is measured on the items both runs share, rows that failed at the
    provider are dropped from both sides, and the resampling unit is the case,
    not the question.
    """
    b, c = _load(base_p), _load(cand_p)
    bi = {r["id"]: r for r in _rows_ok(b)}
    ci = {r["id"]: r for r in _rows_ok(c)}
    errs = sum(1 for r in b["rows"] if r.get("error")) + sum(1 for r in c["rows"] if r.get("error"))
    shared = sorted(set(bi) & set(ci))
    drift = [i for i in shared if bi[i]["fingerprint"] != ci[i]["fingerprint"]]

    warnings: list[str] = []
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
             + (f" · provider errors excluded: {errs}" if errs else "")]
    if warnings:
        lines += [""] + [f"> ⚠ {w}" for w in warnings]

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
    verdict = "INCONCLUSIVE"
    if shared:
        verdict, d, lo, hi = noninferiority(pairs_all, delta, clusters_all, iters=iters)
        ob = sum(p[0] for p in pairs_all) / len(shared)
        oc = sum(p[1] for p in pairs_all) / len(shared)
        rho, deff, n_eff = icc_and_design_effect([p[1] for p in pairs_all], clusters_all)
        need = paired_n_for_noninferiority(delta)
        mark = {"PASS": "🟢", "FAIL": "🔴", "INCONCLUSIVE": "⚠"}[verdict]
        lines += ["", f"| **overall** | {len(shared)} | **{ob:.3f}** | **{oc:.3f}** | "
                      f"**{d:+.3f}** | | {mark} |", "",
                  f"- non-inferiority margin δ = {delta}; 90% paired interval for Δ is "
                  f"[{lo:+.3f}, {hi:+.3f}]",
                  f"- clusters respected: ICC {rho:.2f}, design effect {deff:.2f}, "
                  f"effective n ≈ {n_eff:.0f} (nominal {len(shared)})",
                  f"- McNemar on the {down + up} disagreements ({down} ✓→✗, {up} ✗→✓): "
                  f"p = {mcnemar(down, up):.4f}",
                  f"- proving non-inferiority at δ={delta} needs roughly {need} paired items"]
        if verdict == "INCONCLUSIVE":
            lines.append(f"- **the interval straddles −{delta}, so this run neither showed a "
                         f"regression nor ruled one out.** That is a blocking result, not a pass: "
                         f"run a larger slice (≈{need} items) or accept the risk explicitly with "
                         f"`--allow-inconclusive`.")
    if review:
        lines += ["", "**Tasks that regressed with evidence** (BH-corrected at q="
                  f"{FDR_Q}): " + "; ".join(review)]
        if strict:
            verdict = "FAIL"

    lines += ["", f"→ **{verdict}**"]
    if worse:
        lines += ["", "<details><summary>items that got worse</summary>", ""]
        for i in worse[:50]:
            lines.append(f"- `{i}` gold {bi[i]['gold']} · base {bi[i]['pred']} → cand {ci[i]['pred']}")
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n", verdict


def manifest(items: list[Item]) -> dict:
    """Item fingerprints, cluster structure, and cross-benchmark duplicates.

    The same question body appearing in two benchmarks means a model that saw
    one has effectively seen the other, so a "held-out" set built from both is
    not held out.
    """
    body: dict[str, list[str]] = {}
    for it in items:
        key = it.prompt.split("\n\n", 1)[-1].strip()
        body.setdefault(key, []).append(it.id)
    dups = [ids for ids in body.values() if len({i.split(":")[0] for i in ids}) > 1]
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
            "items": {it.id: it.fingerprint for it in items}}
