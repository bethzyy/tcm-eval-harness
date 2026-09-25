# -*- coding: utf-8 -*-
"""Calibration study for the non-inferiority gate.

    python tools/calibrate.py                    # full grid, 200 reps per cell
    python tools/calibrate.py --reps 100 --out docs/calibration.md

Does the gate do what SPEC.md says it does? A single hand-built example cannot
answer that; a simulation with a *known* true difference can. This is the
design from the second audit (expert-4, §3 item 12):

  G   clusters (independent cases)        {30, 67, 200, 460}
  m   items per cluster                   3 (``--m``)
  rho within-cluster correlation of the   {0, 0.3, 0.6}
      paired difference
  psi discordance, P(item differs)        0.2
  Δ   true mean paired difference         {-0.06, -0.03, 0, +0.03}
  δ   non-inferiority margin              0.03

Data-generating process, per replicate:

  Each paired difference D ∈ {-1, 0, +1} has marginal
      P(D ≠ 0) = psi,   P(D = +1 | D ≠ 0) = (1 + Δ/psi) / 2,
  so E[D] = Δ exactly. Within a cluster, each item copies a shared cluster-level
  draw with probability sqrt(rho) and draws independently otherwise; two items
  in one cluster are then identical with probability rho and independent
  otherwise, which makes the intra-cluster correlation of D exactly rho without
  moving the marginal. The baseline score on a tied item is Bernoulli(0.6); it
  does not enter the statistic, which only sees c - b.

Every replicate is decided by the harness's own ``tcm_eval.stats.noninferiority``
— the function the gate calls — not a re-implementation, so what is calibrated
is the shipped code.

Acceptance (the slow test asserts these). The bands are the audit's —
coverage of the 90% interval for the true Δ within [0.86, 0.95], and P(PASS)
≤ 6% when Δ = -δ (a regression exactly at the margin) — tested so that Monte-
Carlo noise cannot fail a calibrated gate or pass a broken one:

  A1  pooled coverage for each true Δ (over all G × rho cells) ∈ [0.86, 0.95]
  A2  pooled P(PASS | Δ = -δ) ≤ 0.06
  A3  no single cell is *significantly* outside a band: one-sided exact
      binomial test against the band edge, Bonferroni-corrected over the cells
      tested (family-wise 5%)

Why not "every cell's point estimate inside the band": at 200 reps a perfectly
calibrated gate (true coverage 0.90, true P(PASS | -δ) = 0.05) puts a cell's
point estimate outside the bands by chance about 3% (coverage) and 20% (PASS)
of the time, so a 48-cell grid would pass that rule roughly 1.5% of the time.
The markdown still lists every cell whose point estimate is outside a band,
next to how many such cells chance alone would produce.

Two shape properties are reported, not asserted: P(PASS) at Δ = 0 rises with
G, and P(INCONCLUSIVE) at Δ = 0 rises with rho.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import random
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


def _harness_root() -> Path:
    """The directory that holds the ``tcm_eval`` package this study calibrates.

    Inside the repository that is the parent of ``tools/``. Set
    ``TCM_EVAL_HARNESS_ROOT`` to calibrate a different checkout.
    """
    env = os.environ.get("TCM_EVAL_HARNESS_ROOT")
    return Path(env).resolve() if env else Path(__file__).resolve().parents[1]


def _stats():
    root = _harness_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tcm_eval import stats   # noqa: E402  (import after the path is set)
    return stats


GRID_G = (30, 67, 200, 460)
GRID_RHO = (0.0, 0.3, 0.6)
GRID_DELTA = (-0.06, -0.03, 0.0, 0.03)
PSI = 0.20
MARGIN = 0.03
M = 3
COVERAGE_BAND = (0.86, 0.95)
MAX_PASS_AT_MARGIN = 0.06


def simulate_pairs(rng: random.Random, g: int, m: int, rho: float, psi: float,
                   true_delta: float, p_base: float = 0.6) -> tuple[list[tuple[float, float]], list[str]]:
    """One replicate: g clusters × m items of (baseline, candidate) scores."""
    if not 0.0 <= rho <= 1.0:
        raise ValueError(f"rho must be in [0, 1], got {rho}")
    if not 0.0 < psi <= 1.0 or abs(true_delta) > psi:
        raise ValueError(f"need 0 < psi <= 1 and |delta| <= psi, got psi={psi}, delta={true_delta}")
    s = math.sqrt(rho)
    p_up = 0.5 * (1.0 + true_delta / psi)

    def draw() -> int:
        if rng.random() < psi:
            return 1 if rng.random() < p_up else -1
        return 0

    pairs: list[tuple[float, float]] = []
    clusters: list[str] = []
    for gi in range(g):
        shared = draw()
        for _ in range(m):
            d = shared if rng.random() < s else draw()
            if d == 1:
                pairs.append((0.0, 1.0))
            elif d == -1:
                pairs.append((1.0, 0.0))
            else:
                b = 1.0 if rng.random() < p_base else 0.0
                pairs.append((b, b))
            clusters.append(f"c{gi}")
    return pairs, clusters


def _run_chunk(args: tuple) -> dict:
    g, rho, true_delta, rep_lo, rep_hi, m, psi, margin, iters = args[:9]
    method, min_clusters = (args[9], args[10]) if len(args) > 9 else (None, None)
    alpha = args[11] if len(args) > 11 and args[11] is not None else None
    stats = _stats()
    kw = {"alpha": stats.GATE_ALPHA if alpha is None else alpha}
    if method is not None:
        kw["method"] = method
    if min_clusters is not None:
        kw["min_clusters"] = min_clusters
    out = {"cover": 0, "PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0, "widths": [], "n": 0}
    for rep in range(rep_lo, rep_hi):
        rng = random.Random(f"calib:{g}:{rho}:{true_delta}:{m}:{psi}:{rep}")
        pairs, clusters = simulate_pairs(rng, g, m, rho, psi, true_delta)
        verdict, _d, lo, hi = stats.noninferiority(pairs, margin, clusters, iters=iters, seed=rep, **kw)
        out["cover"] += lo <= true_delta <= hi
        out[verdict] += 1
        out["widths"].append(hi - lo)
        out["n"] += 1
    return out


def run_study(reps: int = 200, iters: int = 2000, m: int = M, psi: float = PSI,
              margin: float = MARGIN, grid_g=GRID_G, grid_rho=GRID_RHO, grid_delta=GRID_DELTA,
              workers: int | None = None, chunk: int = 25, method: str | None = None,
              min_clusters: int | None = None, rep_offset: int = 0,
              alpha: float | None = None) -> list[dict]:
    """Run the grid and return one dict per cell.

    ``method`` / ``min_clusters`` / ``alpha`` are passed to
    ``stats.noninferiority``; None means the harness default — what the gate
    ships with, including its calibrated one-sided α (``stats.GATE_ALPHA``)."""
    stats = _stats()
    cells = [(g, rho, dl) for g in grid_g for rho in grid_rho for dl in grid_delta]
    jobs, owner = [], []
    for ci, (g, rho, dl) in enumerate(cells):
        for lo in range(rep_offset, rep_offset + reps, chunk):
            jobs.append((g, rho, dl, lo, min(rep_offset + reps, lo + chunk), m, psi, margin, iters,
                         method, min_clusters, alpha))
            owner.append(ci)
    acc = [{"cover": 0, "PASS": 0, "FAIL": 0, "INCONCLUSIVE": 0, "widths": [], "n": 0} for _ in cells]
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    if workers == 1:
        results = map(_run_chunk, jobs)
    else:
        ex = ProcessPoolExecutor(max_workers=workers)
        results = ex.map(_run_chunk, jobs)
    for ci, r in zip(owner, results):
        a = acc[ci]
        for k in ("cover", "PASS", "FAIL", "INCONCLUSIVE", "n"):
            a[k] += r[k]
        a["widths"] += r["widths"]
    if workers != 1:
        ex.shutdown()
    rows = []
    for (g, rho, dl), a in zip(cells, acc):
        n = a["n"]
        w = sorted(a["widths"])
        n_items = g * m
        deff = 1.0 + (m - 1) * rho
        predicted = (stats.pass_probability_if_equal(
            margin, psi, n_items / deff, alpha=stats.GATE_ALPHA if alpha is None else alpha)
                     if dl == 0.0 else None)
        rows.append({"G": g, "rho": rho, "true_delta": dl, "reps": n,
                     "method": method or stats.INTERVAL_METHOD,
                     "min_clusters": min_clusters or stats.MIN_CLUSTERS_FOR_VERDICT,
                     "alpha": stats.GATE_ALPHA if alpha is None else alpha,
                     "coverage": a["cover"] / n, "pass": a["PASS"] / n, "fail": a["FAIL"] / n,
                     "inconclusive": a["INCONCLUSIVE"] / n,
                     "median_width": w[len(w) // 2] if w else float("nan"),
                     "n_items": n_items, "design_effect": deff,
                     "predicted_pass_if_equal": predicted})
    return rows


FAMILY_ALPHA = 0.05
#: Below this many replicates per cell the binomial tests in A3 have no power
#: and the pooled rates are too noisy, so acceptance is not evaluated at all.
MIN_REPS_FOR_ACCEPTANCE = 100


def _tag(r: dict) -> str:
    return f"G={r['G']} rho={r['rho']} Δ={r['true_delta']:+.2f}"


def _at_margin(r: dict, margin: float) -> bool:
    return abs(r["true_delta"] + margin) < 1e-12


def _upper_tail(k: int, n: int, p: float) -> float:
    """P(X ≥ k), X ~ Binomial(n, p) — via the harness's own overflow-safe CDF."""
    return 1.0 - _stats()._binom_cdf(k - 1, n, p)


def _lower_tail(k: int, n: int, p: float) -> float:
    """P(X ≤ k)."""
    return _stats()._binom_cdf(k, n, p)


def check_acceptance(rows: list[dict], margin: float = MARGIN) -> list[str]:
    """Return a list of human-readable failures (empty = accepted). See the
    module docstring for A1-A3 and why a bare per-cell rule is not used."""
    bad = []
    lo, hi = COVERAGE_BAND
    few = min((r["reps"] for r in rows), default=0)
    if few < MIN_REPS_FOR_ACCEPTANCE:
        return [f"A0: only {few} reps in some cell; acceptance needs ≥ {MIN_REPS_FOR_ACCEPTANCE} "
                f"per cell (not evaluated)"]
    # A1: pooled coverage per true Δ
    for dl in sorted({r["true_delta"] for r in rows}):
        cells = [r for r in rows if r["true_delta"] == dl]
        reps = sum(r["reps"] for r in cells)
        cov = sum(r["coverage"] * r["reps"] for r in cells) / reps
        if not lo <= cov <= hi:
            bad.append(f"A1 Δ={dl:+.2f}: pooled coverage {cov:.3f} outside [{lo}, {hi}] ({reps} reps)")
    # A2: pooled PASS at the margin
    edge = [r for r in rows if _at_margin(r, margin)]
    if edge:
        reps = sum(r["reps"] for r in edge)
        p = sum(r["pass"] * r["reps"] for r in edge) / reps
        if p > MAX_PASS_AT_MARGIN:
            bad.append(f"A2: pooled P(PASS | Δ=-δ) {p:.3f} > {MAX_PASS_AT_MARGIN} ({reps} reps)")
    # A3: per-cell exact binomial tests against the band edges, Bonferroni
    tests = len(rows) + len(edge)
    a = FAMILY_ALPHA / tests if tests else FAMILY_ALPHA
    for r in rows:
        n = r["reps"]
        k = round(r["coverage"] * n)
        if _lower_tail(k, n, lo) < a:
            bad.append(f"A3 {_tag(r)}: coverage {r['coverage']:.3f} significantly below {lo} "
                       f"(p = {_lower_tail(k, n, lo):.2g} < {a:.2g})")
        if _upper_tail(k, n, hi) < a:
            bad.append(f"A3 {_tag(r)}: coverage {r['coverage']:.3f} significantly above {hi} "
                       f"(p = {_upper_tail(k, n, hi):.2g} < {a:.2g})")
        if _at_margin(r, margin):
            kp = round(r["pass"] * n)
            if _upper_tail(kp, n, MAX_PASS_AT_MARGIN) < a:
                bad.append(f"A3 {_tag(r)}: P(PASS) {r['pass']:.3f} significantly above "
                           f"{MAX_PASS_AT_MARGIN} (p = {_upper_tail(kp, n, MAX_PASS_AT_MARGIN):.2g} < {a:.2g})")
    return bad


def cells_outside_band(rows: list[dict], margin: float = MARGIN) -> tuple[list[str], int, int, float, float]:
    """(cells whose point estimate is outside a band, #coverage cells outside,
    #PASS cells outside, and the expected counts of each for a perfectly
    calibrated gate)."""
    lo, hi = COVERAGE_BAND
    out, exp_cov, exp_pass = [], 0.0, 0.0
    n_cov = n_pass = 0
    for r in rows:
        n = r["reps"]
        # a calibrated gate: true coverage 0.90; true P(PASS | Δ = -δ) = α = 0.05
        exp_cov += _lower_tail(math.ceil(lo * n) - 1, n, 0.90) + _upper_tail(math.floor(hi * n) + 1, n, 0.90)
        if not lo <= r["coverage"] <= hi:
            out.append(f"{_tag(r)}: coverage {r['coverage']:.3f}")
            n_cov += 1
        if _at_margin(r, margin):
            exp_pass += _upper_tail(math.floor(MAX_PASS_AT_MARGIN * n) + 1, n, 0.05)
            if r["pass"] > MAX_PASS_AT_MARGIN:
                out.append(f"{_tag(r)}: P(PASS) {r['pass']:.3f}")
                n_pass += 1
    return out, n_cov, n_pass, exp_cov, exp_pass


def pooled_by(rows: list[dict], key: str, margin: float = MARGIN) -> list[tuple]:
    """(value, pooled coverage, pooled P(PASS | Δ=-δ)) for each value of `key`."""
    res = []
    for v in sorted({r[key] for r in rows}):
        cells = [r for r in rows if r[key] == v]
        reps = sum(r["reps"] for r in cells)
        cov = sum(r["coverage"] * r["reps"] for r in cells) / reps
        edge = [r for r in cells if _at_margin(r, margin)]
        er = sum(r["reps"] for r in edge)
        p = sum(r["pass"] * r["reps"] for r in edge) / er if er else float("nan")
        res.append((v, cov, p, reps, er))
    return res


def monotonicity_notes(rows: list[dict]) -> list[str]:
    """Informational: the two shape properties the audit asked for."""
    notes = []
    by = {(r["G"], r["rho"], r["true_delta"]): r for r in rows}
    gs = sorted({r["G"] for r in rows})
    rhos = sorted({r["rho"] for r in rows})
    for rho in rhos:
        seq = [by[(g, rho, 0.0)]["pass"] for g in gs if (g, rho, 0.0) in by]
        ok = all(b >= a - 1e-12 for a, b in zip(seq, seq[1:]))
        notes.append(f"P(PASS | Δ=0) over G={gs} at rho={rho}: "
                     + " → ".join(f"{v:.2f}" for v in seq) + ("  (monotone)" if ok else "  (NOT monotone)"))
    for g in gs:
        seq = [by[(g, rho, 0.0)]["inconclusive"] for rho in rhos if (g, rho, 0.0) in by]
        ok = all(b >= a - 1e-12 for a, b in zip(seq, seq[1:]))
        notes.append(f"P(INCONCLUSIVE | Δ=0) over rho={rhos} at G={g}: "
                     + " → ".join(f"{v:.2f}" for v in seq) + ("  (monotone)" if ok else "  (NOT monotone)"))
    return notes


def _stats_hash() -> str:
    p = _harness_root() / "tcm_eval" / "stats.py"
    try:
        return hashlib.sha256(p.read_bytes()).hexdigest()[:16]
    except OSError:
        return "unknown"


def to_markdown(rows: list[dict], *, meta: dict) -> str:
    reps, iters, m, psi, margin = meta["reps"], meta["iters"], meta["m"], meta["psi"], meta["margin"]
    fails = check_acceptance(rows, margin)
    lines = [
        "# Calibration study · 校准模拟",
        "",
        "Generated by `tools/calibrate.py` — do not edit by hand; re-run the tool. "
        "本文件由 `tools/calibrate.py` 生成，请勿手改。",
        "",
        f"- run at: {meta['run_at']} · python {meta['python']} · wall time {meta['seconds']:.0f} s · "
        f"raw rows: `calibration.json`",
        f"- `tcm_eval/stats.py` sha256[:16]: `{meta['stats_sha256_16']}` (the code under test is the "
        f"harness's own `noninferiority()`)",
        f"- interval method **`{meta.get('method', 'percentile')}`** (the harness default when this "
        f"ran) · min clusters {meta.get('min_clusters', 30)} · one-sided α "
        f"{meta.get('alpha', 0.05)} ({1 - 2 * meta.get('alpha', 0.05):.0%} interval)",
        f"- reps per cell **{reps}** · bootstrap iters **{iters}** (unused by `cluster_t`) · "
        f"items per cluster m = {m} · "
        f"discordance ψ = {psi} · margin δ = {margin} · false-PASS target 5% at Δ = −δ",
        f"- Monte-Carlo standard error of a coverage near 0.90 at {reps} reps: "
        f"±{math.sqrt(0.9 * 0.1 / reps):.3f}; of a rate near 0.05: ±{math.sqrt(0.05 * 0.95 / reps):.3f}",
        "",
        "## Acceptance · 验收",
        "",
        f"Bands: coverage of the true Δ by the gate's interval ∈ [{COVERAGE_BAND[0]}, {COVERAGE_BAND[1]}]; "
        f"P(PASS) ≤ {MAX_PASS_AT_MARGIN:.0%} at Δ = −δ = {-margin:+.2f}. "
        "覆盖率带宽与错放行上限。",
        "",
        "- **A1** pooled coverage for each true Δ inside the band · 每个真实 Δ 的合并覆盖率在带内",
        "- **A2** pooled P(PASS | Δ = −δ) ≤ 6% · 合并错放行率 ≤ 6%",
        f"- **A3** no cell *significantly* outside a band (one-sided exact binomial vs. the band edge, "
        f"Bonferroni over the cells, family-wise α = {FAMILY_ALPHA}) · 单格不得显著越界",
        "",
        ("**Result: ACCEPTED**" if not fails else
         "**Result: NOT ACCEPTED**\n\n" + "\n".join(f"- {f}" for f in fails)),
        "",
    ]
    outside, n_cov, n_pass, exp_cov, exp_pass = cells_outside_band(rows, margin)
    n_edge = sum(1 for r in rows if _at_margin(r, margin))
    lines += [
        f"Cells whose *point estimate* lies outside a band — coverage: **{n_cov}** of {len(rows)}; "
        f"P(PASS | Δ=−δ): **{n_pass}** of {n_edge}. For a perfectly calibrated gate (true coverage "
        f"0.90, true P(PASS | Δ=−δ) = 0.05) at these reps, chance alone puts about **{exp_cov:.1f}** "
        f"and **{exp_pass:.1f}** cells there. 点估计越界的格子数，与完全校准时纯靠运气的期望数对照：",
        "",
    ]
    lines += [f"- {o}" for o in outside] or ["- (none)"]
    lines += ["", "Pooled by G and by ρ · 按 G、ρ 合并:", "",
              "| by | value | pooled coverage | pooled P(PASS \\| Δ=−δ) | reps (all / at −δ) |",
              "|---|---:|---:|---:|---:|"]
    for key, label in (("G", "G"), ("rho", "ρ")):
        for v, cov, p, reps_all, reps_edge in pooled_by(rows, key, margin):
            lines.append(f"| {label} | {v} | {cov:.3f} | {p:.3f} | {reps_all} / {reps_edge} |")
    lines += [
        "",
        "## Results · 结果",
        "",
        "Columns: `n` = G × m items; `DEFF` = 1 + (m−1)ρ; `pred. PASS` = the closed-form "
        "`pass_probability_if_equal(δ, ψ, n/DEFF)` the report prints, shown for Δ = 0 so the "
        "simulated PASS rate can be checked against it. `°` = point estimate outside a band "
        "(not significant); `⚠` = fails A3.",
        "",
        "| G | ρ | true Δ | n | DEFF | coverage | PASS | FAIL | INCONCLUSIVE | median CI width | pred. PASS (Δ=0) |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in rows:
        pred = "" if r["predicted_pass_if_equal"] is None else f"{r['predicted_pass_if_equal']:.2f}"
        tag = _tag(r)
        flag = (" ⚠" if any(tag in f for f in fails)
                else " °" if any(o.startswith(tag) for o in outside) else "")
        lines.append(f"| {r['G']} | {r['rho']:.1f} | {r['true_delta']:+.2f} | {r['n_items']} | "
                     f"{r['design_effect']:.1f} | {r['coverage']:.3f}{flag} | {r['pass']:.3f} | "
                     f"{r['fail']:.3f} | {r['inconclusive']:.3f} | {r['median_width']:.3f} | {pred} |")
    lines += ["", "## Shape checks (informational) · 形状检查（仅报告）", ""]
    lines += [f"- {n}" for n in monotonicity_notes(rows)]
    lines += ["",
              "## How to read this · 怎么读",
              "",
              "- **Δ = −0.03 rows** are a regression sitting exactly on the margin. Every PASS there "
              "is a wrong ship; the acceptance bound caps it at 6%. Δ = −0.03 行是恰好等于边界的退步，"
              "这里的每一个 PASS 都是错放行。",
              "- **Δ = −0.06 rows** are a real regression twice the margin: FAIL should dominate as "
              "G grows. Δ = −0.06 是两倍边界的真实退步，G 越大 FAIL 越多。",
              "- **Δ = 0 rows** are an unchanged model: the PASS rate is the gate's power, and "
              "INCONCLUSIVE is the price of a small slice, not a bug. Δ = 0 是没变的模型，"
              "PASS 率就是功效；INCONCLUSIVE 是切片小的代价。",
              "- Compare the pooled-by-G table above for small-sample behaviour: the v0.4 percentile "
              "interval under-covered at G = 30 (docs/calibration-v0.4-percentile.md); "
              "docs/calibration-followup.md compares the interval methods. "
              "小样本行为看上面按 G 合并的表；各区间方法的对比见 calibration-followup.md。",
              "- The grid has ψ = 0.2 only. At lower discordance (ψ = 0.1) with strong clustering "
              "every method tried passes a regression at −δ more often than 5% at G ≤ 67 "
              "(calibration-followup.md, stress test). 本网格只有 ψ = 0.2；ψ = 0.1 且簇内相关强时，"
              "G ≤ 67 下所有方法的错放行都高于 5%。",
              "- This study models the paired difference only. It does not model re-run noise of "
              "the same model (see `selfcheck`), label noise in the gold answers, or provider "
              "error rows. 本模拟只刻画配对差；不含同模型重跑噪声、金标错误、provider 错误行。",
              ""]
    return "\n".join(lines)


# ───────────────────── interval-method comparison (follow-up) ─────────────────────
#
# The follow-up (docs/calibration-followup.md) found the percentile gate mildly
# liberal at small G. These helpers run the same simulator over a smaller grid
# once per candidate fix, so the fixes are compared on identical data (the
# replicate seeds do not depend on the method).

COMPARE_G = (30, 67, 200)
COMPARE_RHO = (0.0, 0.3)
COMPARE_DELTA = (-MARGIN, 0.0)


def compare_methods(methods=("percentile", "studentized", "bca", "expanded_percentile"),
                    reps: int = 1000, iters: int = 2000, grid_g=COMPARE_G, grid_rho=COMPARE_RHO,
                    grid_delta=COMPARE_DELTA, workers: int | None = None, alpha: float = 0.05,
                    rep_offset: int = 0) -> list[dict]:
    """One `run_study` per interval method, all at the same nominal one-sided
    ``alpha`` (0.05: methods are compared at the textbook level) and the v0.4
    min-cluster floor of 30, which the grid's G ≥ 30 never trips. Rows carry a
    ``method`` key."""
    rows: list[dict] = []
    for meth in methods:
        rows += run_study(reps=reps, iters=iters, grid_g=grid_g, grid_rho=grid_rho,
                          grid_delta=grid_delta, workers=workers, method=meth, min_clusters=30,
                          alpha=alpha, rep_offset=rep_offset)
    return rows


def with_min_clusters(rows: list[dict], floor: int, label: str | None = None) -> list[dict]:
    """Derive the rows a higher `MIN_CLUSTERS_FOR_VERDICT` would give, without
    re-simulating: raising the floor turns every verdict at G < floor into
    INCONCLUSIVE and leaves G ≥ floor untouched (coverage is a property of the
    interval, which the floor does not change)."""
    out = []
    for r in rows:
        r2 = dict(r, method=label or f"{r['method']}+min{floor}", min_clusters=floor)
        if r["G"] < floor:
            r2.update({"pass": 0.0, "fail": 0.0, "inconclusive": 1.0})
        out.append(r2)
    return out


def method_table(rows: list[dict], margin: float = MARGIN) -> list[str]:
    """Markdown: per method, false-PASS at Δ = −δ and PASS at Δ = 0 by G
    (pooled over ρ), plus the pooled numbers and the power lost against the
    percentile interval."""
    methods = list(dict.fromkeys(r["method"] for r in rows))
    gs = sorted({r["G"] for r in rows})

    def pooled(cells, key):
        reps = sum(c["reps"] for c in cells)
        return sum(c[key] * c["reps"] for c in cells) / reps if reps else float("nan"), reps

    def pick(meth, g=None, edge=True):
        return [r for r in rows if r["method"] == meth and (g is None or r["G"] == g)
                and (_at_margin(r, margin) if edge else abs(r["true_delta"]) < 1e-12)]

    head = ("| method | " + " | ".join(f"false PASS G={g}" for g in gs) + " | false PASS pooled | max cell | "
            + " | ".join(f"PASS\\|Δ=0 G={g}" for g in gs) + " | PASS\\|Δ=0 pooled | power vs percentile | "
            "coverage pooled |")
    lines = [head, "|---|" + "---:|" * (2 * len(gs) + 5)]
    base_power, _ = pooled(pick("percentile", edge=False), "pass")
    for meth in methods:
        fp = [pooled(pick(meth, g), "pass")[0] for g in gs]
        fp_all, n_edge = pooled(pick(meth), "pass")
        worst = max((r["pass"] for r in pick(meth)), default=float("nan"))
        pw = [pooled(pick(meth, g, edge=False), "pass")[0] for g in gs]
        pw_all, _ = pooled(pick(meth, edge=False), "pass")
        cov, _ = pooled([r for r in rows if r["method"] == meth], "coverage")
        rel = pw_all / base_power - 1 if base_power == base_power and base_power > 0 else float("nan")
        lines.append(f"| `{meth}` | " + " | ".join(f"{x:.3f}" for x in fp) + f" | **{fp_all:.3f}** | "
                     f"{worst:.3f} | " + " | ".join(f"{x:.3f}" for x in pw) + f" | **{pw_all:.3f}** | "
                     f"{rel:+.0%} | {cov:.3f} |")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reps", type=int, default=200, help="replicates per cell (default 200)")
    ap.add_argument("--iters", type=int, default=2000, help="bootstrap iterations per replicate")
    ap.add_argument("--m", type=int, default=M, help="items per cluster")
    ap.add_argument("--psi", type=float, default=PSI)
    ap.add_argument("--delta", type=float, default=MARGIN, help="non-inferiority margin δ")
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--out", default=None, help="write the markdown here (default docs/calibration.md)")
    ap.add_argument("--json", default=None, help="also write the per-cell rows and run metadata as JSON "
                                                 "(default: next to --out, .json)")
    ap.add_argument("--from-json", default=None, help="re-render the markdown from a saved JSON; no simulation")
    ap.add_argument("--compare-methods", default=None,
                    help="comma-separated interval methods: run the follow-up grid "
                         "(G 30/67/200, rho 0/0.3, Δ −δ/0) once per method and print the comparison "
                         "table; rows go to --json (default docs/calibration-methods.json)")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):   # Windows consoles default to a legacy code page
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    if a.compare_methods:
        t0 = time.time()
        rows = compare_methods(tuple(a.compare_methods.split(",")), reps=a.reps, iters=a.iters,
                               workers=a.workers)
        base = [r for r in rows if r["method"] == "percentile"]
        derived = with_min_clusters(base, 50) + with_min_clusters(base, 67) if base else []
        meta = {"reps": a.reps, "iters": a.iters, "m": a.m, "psi": a.psi, "margin": a.delta,
                "seconds": round(time.time() - t0, 1),
                "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "python": platform.python_version(), "stats_sha256_16": _stats_hash()}
        jpath = Path(a.json) if a.json else (Path(__file__).resolve().parents[1] / "docs"
                                             / "calibration-methods.json")
        jpath.parent.mkdir(parents=True, exist_ok=True)
        jpath.write_text(json.dumps({"meta": meta, "rows": rows, "derived": derived}, indent=1),
                         encoding="utf-8")
        print("\n".join(method_table(rows + derived, a.delta)))
        print(f"→ {jpath} ({meta['seconds']:.0f} s)", file=sys.stderr)
        return 0
    if a.reps < 1 or a.iters < 100:
        ap.error("--reps must be ≥ 1 and --iters ≥ 100")
    out = Path(a.out) if a.out else Path(__file__).resolve().parents[1] / "docs" / "calibration.md"
    jpath = Path(a.json) if a.json else out.with_suffix(".json")
    if a.from_json:
        saved = json.loads(Path(a.from_json).read_text(encoding="utf-8"))
        meta, rows = saved["meta"], saved["rows"]
    else:
        t0 = time.time()
        rows = run_study(reps=a.reps, iters=a.iters, m=a.m, psi=a.psi, margin=a.delta, workers=a.workers)
        meta = {"reps": a.reps, "iters": a.iters, "m": a.m, "psi": a.psi, "margin": a.delta,
                "seconds": round(time.time() - t0, 1),
                "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "python": platform.python_version(), "stats_sha256_16": _stats_hash(),
                "method": _stats().INTERVAL_METHOD, "min_clusters": _stats().MIN_CLUSTERS_FOR_VERDICT,
                "alpha": _stats().GATE_ALPHA}
        jpath.parent.mkdir(parents=True, exist_ok=True)
        jpath.write_text(json.dumps({"meta": meta, "rows": rows}, indent=1), encoding="utf-8")
    md = to_markdown(rows, meta=meta)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"→ {out}", file=sys.stderr)
    return 1 if check_acceptance(rows, meta["margin"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
