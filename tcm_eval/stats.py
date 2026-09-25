# -*- coding: utf-8 -*-
"""Uncertainty, so the gate stops crying wolf.

A 48-item slice spread over 17 tasks leaves several tasks with n=1. On such a
task a single flipped item is a -1.000 delta, and v0.1 painted that red. That is
noise wearing a regression's clothes. Three tools fix it:

  wilson()    a confidence interval for a proportion that behaves at small n
              and at rates near 0 and 1, where the textbook normal interval
              famously does not (Brown, Cai & DasGupta 2001).
  mcnemar()   the right test for paired binary outcomes: two models scored on
              the *same* items. Only the disagreements carry information, so
              an exact binomial on (b, c) is both correct and cheap.
  bootstrap_delta()  paired percentile interval for the change in mean score,
              which also covers partial credit (fill / struct) where McNemar's
              binary framing does not apply.

No SciPy: everything here is stdlib math so the harness stays installable
anywhere, including a locked-down CI runner.
"""
from __future__ import annotations

import math
import random
from typing import Sequence

# Two-sided z for the default 95% level; kept explicit so the report can say so.
Z95 = 1.959963984540054


def wilson(successes: float, n: int, z: float = Z95) -> tuple[float, float]:
    """Wilson score interval for a proportion. Accepts fractional successes so
    partial-credit tasks can reuse it as an approximation."""
    if n <= 0:
        return (0.0, 1.0)
    p = successes / n
    d = 1.0 + z * z / n
    centre = p + z * z / (2 * n)
    half = z * math.sqrt(max(p * (1 - p) / n + z * z / (4 * n * n), 0.0))
    return (max(0.0, (centre - half) / d), min(1.0, (centre + half) / d))


def _binom_cdf(k: int, n: int, p: float = 0.5) -> float:
    """P(X ≤ k) for X ~ Binomial(n, p), without float overflow.

    The old form ``math.comb(n, i) * p**i`` converted a huge integer to float
    and raised OverflowError from about n = 1,030 discordant pairs — reachable
    once a full MTCMB run (6,956 scored items) is compared. At p = 1/2 the sum
    is exact integer arithmetic (big-int true division is correctly rounded);
    otherwise the terms are summed in log space.
    """
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p == 0.5:
        return sum(math.comb(n, i) for i in range(k + 1)) / (1 << n)
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    lp, lq = math.log(p), math.log1p(-p)
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq
            for i in range(k + 1)]
    m = max(logs)
    return min(1.0, math.exp(m) * sum(math.exp(x - m) for x in logs))


def mcnemar(b: int, c: int) -> float:
    """Exact two-sided p-value for paired binary outcomes.

    b = items the baseline got right and the candidate got wrong
    c = items the candidate got right and the baseline got wrong

    Ties tell us nothing, which is the whole point: 500 items both models ace
    do not make a 3-vs-1 disagreement significant.
    """
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2.0 * _binom_cdf(k, n))


def bootstrap_delta(pairs: Sequence[tuple[float, float]], iters: int = 5000,
                    seed: int = 0, level: float = 0.95) -> tuple[float, float, float]:
    """Paired percentile bootstrap over per-item (baseline, candidate) scores.

    Returns (delta, lo, hi). Resampling *items* (not runs) is what respects the
    pairing: both models saw the same questions, so the same resample must be
    applied to both.
    """
    n = len(pairs)
    if n == 0:
        return (0.0, 0.0, 0.0)
    delta = sum(c - b for b, c in pairs) / n
    rng = random.Random(seed)
    deltas = []
    for _ in range(iters):
        acc = 0.0
        for _ in range(n):
            b, c = pairs[rng.randrange(n)]
            acc += c - b
        deltas.append(acc / n)
    deltas.sort()
    lo_i = int((1 - level) / 2 * iters)
    hi_i = min(iters - 1, int((1 + level) / 2 * iters))
    return (delta, deltas[lo_i], deltas[hi_i])


def min_n_for_half_width(half_width: float, p: float = 0.5, z: float = Z95) -> int:
    """How many items a task needs before its score means anything.

    Worst case p=0.5: ±10 points needs ~96 items, ±5 points needs ~385. This is
    the number that should govern how a benchmark slice is sized — and the
    reason `compare` must never paint an n=1 task red.
    """
    if half_width <= 0:
        return 0
    return math.ceil(z * z * p * (1 - p) / (half_width * half_width))


# ─────────────────────── clustering ───────────────────────
#
# Several benchmarks ask three or five questions about one case. Those answers
# are not independent draws: a model that misreads the case misses all of them.
# Treating them as independent items inflates the apparent sample size and
# shrinks every interval, so the harness resamples *cases*, not questions.


def _phi(z: float) -> float:
    """Standard normal CDF via the error function."""
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def _z(p: float) -> float:
    """Inverse standard normal CDF, by bisection on erf.

    Written out because the harness keeps a zero-dependency install; sixty
    bisections on [-10, 10] land inside 1e-16, far past what a sample-size
    estimate needs.

    It replaces a two-branch lookup that mapped *every* non-default alpha to the
    same z, so alpha=0.10 (which needs fewer items) and alpha=0.01 (which needs
    more) both returned 1745, and power=0.50 returned the power-0.90 answer. A
    planning function that ignores the arguments it was given is worse than no
    planning function.
    """
    if not 0.0 < p < 1.0:
        raise ValueError(f"p must be in (0, 1), got {p}")
    lo, hi = -10.0, 10.0
    for _ in range(60):
        mid = (lo + hi) / 2.0
        if _phi(mid) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def _t_crit(df: int) -> float:
    """Two-sided 95% critical value for Student's t.

    Written out rather than imported because the harness keeps a zero-dependency
    install. The table covers the range where t and z actually differ; past
    df=200 the normal value is accurate to better than half a percent.

    It takes no `level`: the table holds 95% values only. It used to accept one
    and ignore it, so `cluster_mean_ci(..., level=0.99)` returned a 95% interval
    labelled 99%. An API that silently answers a different question than the one
    asked is worse than one that refuses.
    """
    if df <= 0:
        return float("inf")
    table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365,
             8: 2.306, 9: 2.262, 10: 2.228, 12: 2.179, 15: 2.131, 20: 2.086,
             25: 2.060, 30: 2.042, 40: 2.021, 50: 2.009, 60: 2.000, 80: 1.990,
             100: 1.984, 150: 1.976, 200: 1.972}
    if df in table:
        return table[df]
    keys = sorted(table)
    if df > keys[-1]:
        return Z95
    lo = max(k for k in keys if k < df)
    hi = min(k for k in keys if k > df)
    w = (df - lo) / (hi - lo)
    return table[lo] * (1 - w) + table[hi] * w


def cluster_mean_ci(values: Sequence[float], clusters: Sequence[str] | None = None,
                    level: float = 0.95) -> tuple[float, float, float]:
    """(mean, lo, hi) with a cluster-robust standard error. 95% only.

    `level` exists so the argument list reads honestly, but anything other than
    0.95 raises: the t table backing this is 95%. For other levels use
    `cluster_bootstrap_delta`, which takes a level and means it.

    V = G/(G-1) x (1/N^2) x sum_g (sum_i e_gi)^2, with e the residual from the
    overall mean. The critical value uses df = G-1, because precision is
    governed by how many independent *cases* there are, not how many questions
    were asked about them.
    """
    if abs(level - 0.95) > 1e-9:
        raise ValueError(
            f"cluster_mean_ci implements the 95% interval only (asked for {level}). "
            "Use cluster_bootstrap_delta for other levels.")
    n = len(values)
    if n == 0:
        return (0.0, 0.0, 0.0)
    mean = sum(values) / n
    if clusters is None:
        clusters = [str(i) for i in range(n)]
    groups: dict[str, list[float]] = {}
    for v, c in zip(values, clusters):
        groups.setdefault(c, []).append(v)
    g = len(groups)
    if g < 2:
        return (mean, 0.0, 1.0)
    ss = sum(sum(v - mean for v in vs) ** 2 for vs in groups.values())
    var = (g / (g - 1)) * ss / (n * n)
    half = _t_crit(g - 1) * math.sqrt(max(var, 0.0))   # 95% only; enforced at the top
    return (mean, max(0.0, mean - half), min(1.0, mean + half))


def icc_estimate(values: Sequence[float], clusters: Sequence[str]) -> float:
    """The raw one-way ANOVA ICC, which can be negative.

    A negative estimate is not an error: it is what maximal within-cluster
    disagreement looks like at finite n. `icc_and_design_effect` clips it to 0
    for the design-effect arithmetic; the reports print this raw value next to
    the clipped one so the clipping is visible rather than silent.
    """
    n = len(values)
    groups: dict[str, list[float]] = {}
    for v, c in zip(values, clusters):
        groups.setdefault(c, []).append(v)
    g = len(groups)
    if n == 0 or g < 2 or g == n or n - g <= 0:
        return 0.0
    grand = sum(values) / n
    msb = sum(len(v) * (sum(v) / len(v) - grand) ** 2 for v in groups.values()) / (g - 1)
    msw = sum(sum((x - sum(v) / len(v)) ** 2 for x in v) for v in groups.values()) / (n - g)
    n0 = (n - sum(len(v) ** 2 for v in groups.values()) / n) / (g - 1)
    denom = msb + (n0 - 1) * msw
    return 0.0 if denom <= 0 else (msb - msw) / denom


def icc_and_design_effect(values: Sequence[float],
                          clusters: Sequence[str]) -> tuple[float, float, float]:
    """(ICC, design effect, effective n) by one-way ANOVA.

    DEFF = 1 + (n_kish - 1) x ICC says how much of the nominal sample size the
    clustering costs. A slice of 800 questions drawn from 200 cases with an ICC
    of 0.3 is worth about 420 independent questions, and the report should print
    that number instead of 800. The ICC is clipped to [0, 1] here; see
    `icc_estimate` for the unclipped value.
    """
    n = len(values)
    groups: dict[str, list[float]] = {}
    for v, c in zip(values, clusters):
        groups.setdefault(c, []).append(v)
    g = len(groups)
    if n == 0 or g < 2 or g == n or n - g <= 0:
        return (0.0, 1.0, float(n))
    rho = max(0.0, min(1.0, icc_estimate(values, clusters)))
    n_kish = sum(len(v) ** 2 for v in groups.values()) / n
    deff = max(1.0, 1 + (n_kish - 1) * rho)
    return (rho, deff, n / deff)


def cluster_bootstrap_delta(pairs: Sequence[tuple[float, float]],
                            clusters: Sequence[str] | None = None,
                            iters: int = 20000, seed: int = 0,
                            level: float = 0.95) -> tuple[float, float, float]:
    """Paired bootstrap that resamples whole clusters.

    This is the single highest-value correction in the statistics layer. It
    absorbs within-case correlation without anyone having to estimate an ICC,
    and it degrades exactly to the item bootstrap when every item is its own
    cluster. Twenty thousand iterations rather than five, because the gate
    thresholds a quantile and the Monte-Carlo wobble of a 2.5% quantile at
    B=5,000 is enough on its own to flip a borderline build.
    """
    return cluster_bootstrap_interval(pairs, clusters, iters=iters, seed=seed, level=level,
                                      method="percentile")


def _cluster_totals(pairs: Sequence[tuple[float, float]],
                    clusters: Sequence[str] | None) -> tuple[list[float], list[int]]:
    """Per-cluster (sum of c − b, item count), in order of first appearance.

    Every bootstrap statistic below is a ratio of resampled totals, so the
    resampling loop only has to touch G numbers per draw instead of N items.
    The draws (one ``randrange(G)`` per cluster) are the same as when the loop
    walked the items, so binary data give bit-identical intervals.
    """
    if clusters is None:
        clusters = [str(i) for i in range(len(pairs))]
    tot: dict[str, float] = {}
    cnt: dict[str, int] = {}
    for (b, c), k in zip(pairs, clusters):
        tot[k] = tot.get(k, 0.0) + (c - b)
        cnt[k] = cnt.get(k, 0) + 1
    keys = list(tot)
    return [tot[k] for k in keys], [cnt[k] for k in keys]


def _cluster_se(s: Sequence[float], n: Sequence[int], d: float) -> float:
    """Cluster-robust (CR1) standard error of the ratio mean Σs / Σn."""
    g = len(s)
    big_n = sum(n)
    if g < 2 or big_n == 0:
        return 0.0
    ss = sum((si - d * ni) ** 2 for si, ni in zip(s, n))
    return math.sqrt(g / (g - 1) * ss) / big_n


def _t_quantile(p: float, df: int) -> float:
    """Student-t quantile by the Cornish–Fisher expansion (Abramowitz & Stegun
    26.7.5). Within 1e-4 of the exact value for df ≥ 5 at the tail
    probabilities used here; the gate never evaluates it below df = 29."""
    if df < 1:
        raise ValueError(f"df must be ≥ 1, got {df}")
    z = _z(p)
    g1 = (z ** 3 + z) / 4
    g2 = (5 * z ** 5 + 16 * z ** 3 + 3 * z) / 96
    g3 = (3 * z ** 7 + 19 * z ** 5 + 17 * z ** 3 - 15 * z) / 384
    g4 = (79 * z ** 9 + 776 * z ** 7 + 1482 * z ** 5 - 1920 * z ** 3 - 945 * z) / 92160
    return z + g1 / df + g2 / df ** 2 + g3 / df ** 3 + g4 / df ** 4


#: Interval methods `cluster_bootstrap_interval` implements. All resample whole
#: clusters with the same draws; they differ only in how the draws become an
#: interval. See docs/calibration-followup.md for the comparison.
INTERVAL_METHODS = ("percentile", "studentized", "bca", "expanded_percentile", "cluster_t",
                    "empirical_likelihood", "empirical_likelihood_t", "cluster_t_skew")


def _el_log_ratio(s: Sequence[float], n: Sequence[int], mu: float) -> float:
    """−2 log R(μ): the empirical likelihood ratio for Σ(s_g − μ n_g) = 0 over
    clusters (Owen 1988; the cluster totals are the independent units).

    The weights that make μ the mean are found by the usual one-dimensional
    search for λ in Σ u_g / (1 + λ u_g) = 0. Returns inf when μ is outside the
    convex hull of the cluster means (no reweighting of the data reaches it)."""
    u = [si - mu * ni for si, ni in zip(s, n)]
    umin, umax = min(u), max(u)
    if umin >= 0 or umax <= 0:
        return 0.0 if (umin == 0 and umax == 0) else math.inf
    lo, hi = -1.0 / umax, -1.0 / umin          # 1 + λu > 0 for every u on (lo, hi)
    eps = 1e-12 * (hi - lo)
    lo, hi = lo + eps, hi - eps
    for _ in range(200):                        # f(λ) = Σ u/(1+λu) is decreasing
        lam = 0.5 * (lo + hi)
        f = sum(x / (1.0 + lam * x) for x in u)
        if f > 0:
            lo = lam
        else:
            hi = lam
        if hi - lo < 1e-14 * max(1.0, abs(lam)):
            break
    lam = 0.5 * (lo + hi)
    return 2.0 * sum(math.log1p(lam * x) for x in u)


def _el_bounds(s: Sequence[float], n: Sequence[int], d: float, c: float) -> tuple[float, float]:
    """(lo, hi) with signed root r(μ) = ±sqrt(−2 log R(μ)) equal to ±c."""
    ratios = [si / ni for si, ni in zip(s, n) if ni]
    rmin, rmax = min(ratios), max(ratios)
    if rmax - rmin < 1e-15:
        return (d, d)
    target = c * c

    def solve(a: float, b: float, inside_is_a: bool) -> float:
        # bisection between a point inside the region (−2logR < c²) and the edge
        inside, outside = (a, b) if inside_is_a else (b, a)
        for _ in range(100):
            mid = 0.5 * (inside + outside)
            if _el_log_ratio(s, n, mid) < target:
                inside = mid
            else:
                outside = mid
            if abs(outside - inside) < 1e-10:
                break
        return 0.5 * (inside + outside)

    return (solve(d, rmin, True), solve(d, rmax, True))


def _pct_index(iters: int, tail: float, upper: bool) -> int:
    if upper:
        return min(iters - 1, max(0, math.ceil((iters + 1) * tail) - 1))
    return min(iters - 1, max(0, math.floor((iters + 1) * tail) - 1))


def cluster_bootstrap_interval(pairs: Sequence[tuple[float, float]],
                               clusters: Sequence[str] | None = None,
                               iters: int = 20000, seed: int = 0, level: float = 0.95,
                               method: str = "percentile") -> tuple[float, float, float]:
    """(Δ, lo, hi): a two-sided `level` interval for the mean paired difference,
    by a cluster bootstrap.

    ``percentile``           the plain percentile interval (v0.1–v0.4).
    ``studentized``          bootstrap-t: pivots on (Δ* − Δ)/SE*, with the
                             cluster-robust SE recomputed in every resample.
    ``bca``                  bias-corrected and accelerated; acceleration from
                             the delete-one-cluster jackknife.
    ``expanded_percentile``  the percentile interval at a widened level, chosen
                             so that the normal quantile matches
                             sqrt(G/(G−1))·t_{G−1} (Hesterberg 2015): the
                             small-sample correction the t interval has and the
                             percentile interval lacks.
    """
    if method not in INTERVAL_METHODS:
        raise ValueError(f"unknown interval method {method!r}; one of {INTERVAL_METHODS}")
    n_items = len(pairs)
    if n_items == 0:
        return (0.0, 0.0, 0.0)
    delta = sum(c - b for b, c in pairs) / n_items
    s, n = _cluster_totals(pairs, clusters)
    g = len(s)
    tail_lo, tail_hi = (1 - level) / 2, (1 + level) / 2
    if method in ("empirical_likelihood", "empirical_likelihood_t"):
        if g < 2:
            return (delta, delta, delta)
        c = (_t_quantile(tail_hi, g - 1) if method == "empirical_likelihood_t" else _z(tail_hi))
        lo, hi = _el_bounds(s, n, delta, c)
        return (delta, lo, hi)
    if method == "cluster_t":
        # No resampling: Δ ± t_{G−1} · SE_CR1. Deterministic, and its bounds do
        # not snap to the lattice of attainable means the way bootstrap
        # quantiles of binary data do.
        if g < 2:
            return (delta, delta, delta)
        half = _t_quantile(tail_hi, g - 1) * _cluster_se(s, n, delta)
        return (delta, max(-1.0, delta - half), min(1.0, delta + half))
    if method == "cluster_t_skew":
        # Johnson's (1978) skewness-corrected t on the cluster residuals: the
        # interval is shifted by μ̂₃ / (6 σ̂² G). A regression makes the paired
        # differences skewed towards −1, and a sample with fewer −1s than
        # expected then has both a higher mean *and* a smaller SE — the reason
        # the plain t and percentile intervals pass slightly too often at −δ.
        if g < 2:
            return (delta, delta, delta)
        big_n = sum(n)
        x = [(si - delta * ni) * g / big_n for si, ni in zip(s, n)]
        m2 = sum(v * v for v in x) / g
        m3 = sum(v * v * v for v in x) / g
        shift = m3 / (6.0 * m2 * g) if m2 > 0 else 0.0
        half = _t_quantile(tail_hi, g - 1) * _cluster_se(s, n, delta)
        centre = delta + shift
        return (delta, max(-1.0, centre - half), min(1.0, centre + half))
    if method == "expanded_percentile" and g >= 2:
        # Widen the tail so the percentile interval carries the t interval's
        # small-sample factor; G ≥ 30 wherever the gate reads it.
        zt = math.sqrt(g / (g - 1)) * _t_quantile(tail_hi, g - 1)
        tail_hi = _phi(zt)
        tail_lo = 1.0 - tail_hi
    rng = random.Random(seed)
    se = _cluster_se(s, n, delta) if method == "studentized" else 0.0
    stat = []
    for _ in range(iters):
        idx = [rng.randrange(g) for _ in range(g)]
        tot = 0.0
        cnt = 0
        for i in idx:
            tot += s[i]
            cnt += n[i]
        d_star = tot / cnt if cnt else 0.0
        if method == "studentized":
            ss = 0.0
            for i in idx:
                e = s[i] - d_star * n[i]
                ss += e * e
            se_star = math.sqrt(g / (g - 1) * ss) / cnt if (g > 1 and cnt) else 0.0
            if se_star > 0:
                stat.append((d_star - delta) / se_star)
            else:
                diff = d_star - delta
                stat.append(0.0 if abs(diff) < 1e-15 else math.copysign(math.inf, diff))
        else:
            stat.append(d_star)
    stat.sort()
    if method == "studentized":
        if se <= 0:
            return (delta, delta, delta)
        t_hi = stat[_pct_index(iters, tail_hi, True)]
        t_lo = stat[_pct_index(iters, tail_lo, False)]
        lo, hi = delta - t_hi * se, delta - t_lo * se
        lo = -1.0 if math.isinf(lo) else max(-1.0, lo)
        hi = 1.0 if math.isinf(hi) else min(1.0, hi)
        return (delta, lo, hi)
    if method == "bca" and g >= 3:
        below = sum(1 for x in stat if x < delta)
        ties = sum(1 for x in stat if x == delta)
        prop = (below + 0.5 * ties) / iters
        prop = min(max(prop, 1.0 / (iters + 1)), iters / (iters + 1))
        z0 = _z(prop)
        big_s, big_n = sum(s), sum(n)
        jack = [(big_s - si) / (big_n - ni) for si, ni in zip(s, n) if big_n - ni > 0]
        mj = sum(jack) / len(jack)
        num = sum((mj - x) ** 3 for x in jack)
        den = 6.0 * sum((mj - x) ** 2 for x in jack) ** 1.5
        acc = num / den if den > 0 else 0.0

        def adj(t: float) -> float:
            zt = _z(t)
            w = z0 + zt
            return _phi(z0 + w / (1 - acc * w)) if (1 - acc * w) > 0 else (1.0 if w > 0 else 0.0)

        tail_lo, tail_hi = adj(tail_lo), adj(tail_hi)
    return (delta, stat[_pct_index(iters, tail_lo, False)], stat[_pct_index(iters, tail_hi, True)])


def bootstrap_asl(pairs: Sequence[tuple[float, float]],
                  clusters: Sequence[str] | None = None,
                  iters: int = 20000, seed: int = 0) -> float:
    """Two-sided achieved significance level from the same cluster bootstrap.

    McNemar needs binary outcomes, so partial-credit tasks (`fill`, `struct`)
    have no exact test. They used to be given a sentinel instead: 0.0 when the
    bootstrap interval excluded zero, 1.0 otherwise. Benjamini–Hochberg always
    admits 0.0 and never admits 1.0, so the multiplicity correction the report
    advertises did nothing at all for those tasks — a 1-point drop was printed
    at "p = 0.000" and flagged, with no control of the false-discovery rate, and
    the sentinel zero also pushed the BH cutoff rank around for the binary ones.

    This is the honest version: resample, then ask how much of the resample
    distribution sits on the other side of zero. Floored at 1/iters because a
    bootstrap cannot resolve a p below its own resolution, and reporting 0.0
    claims a precision that 20,000 draws do not have.
    """
    n = len(pairs)
    if n == 0:
        return 1.0
    if clusters is None:
        clusters = [str(i) for i in range(n)]
    groups: dict[str, list[tuple[float, float]]] = {}
    for pr, c in zip(pairs, clusters):
        groups.setdefault(c, []).append(pr)
    keys = list(groups)
    g = len(keys)
    rng = random.Random(seed)
    le = ge = 0
    for _ in range(iters):
        tot, cnt = 0.0, 0
        for _ in range(g):
            for b, c in groups[keys[rng.randrange(g)]]:
                tot += c - b
                cnt += 1
        d = tot / cnt if cnt else 0.0
        if d <= 0.0:
            le += 1
        if d >= 0.0:
            ge += 1
    asl = 2.0 * min(le, ge) / iters
    return max(1.0 / iters, min(1.0, asl))


def clustered_mcnemar(pairs: Sequence[tuple[float, float]],
                      clusters: Sequence[str]) -> float:
    """McNemar for clustered paired binary data (Durkalski et al., 2003).

    Discordances are summed inside a cluster before the variance is taken, so a
    case whose five sub-questions all flip counts as one strong observation
    rather than five independent ones.
    """
    groups: dict[str, list[tuple[float, float]]] = {}
    for p, c in zip(pairs, clusters):
        groups.setdefault(c, []).append(p)
    diffs = [sum(1 for b, c in v if b > c) - sum(1 for b, c in v if c > b)
             for v in groups.values()]
    x = sum(diffs)
    var = sum(d * d for d in diffs)
    if var == 0:
        return 1.0
    return max(0.0, min(1.0, 2.0 * (1.0 - _phi(abs(x) / math.sqrt(var)))))


def benjamini_hochberg(pvalues: Sequence[float], q: float = 0.10) -> list[bool]:
    """Which hypotheses survive at false-discovery rate q.

    Per-task results are diagnostics that say where to look, not verdicts.
    Controlling the false-discovery rate is the right trade for that job;
    Bonferroni across seventeen tasks would be so conservative that nothing is
    ever flagged and the diagnostic stops earning its place.
    """
    m = len(pvalues)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: pvalues[i])
    cutoff = 0
    for rank, i in enumerate(order, start=1):
        if pvalues[i] <= q * rank / m:
            cutoff = rank
    keep = [False] * m
    for rank, i in enumerate(order, start=1):
        if rank <= cutoff:
            keep[i] = True
    return keep


#: Below this many independent units the percentile bootstrap has nothing to
#: resample: the distribution of the statistic is coarse, and when every
#: per-cluster difference happens to be equal it collapses to a point mass, so
#: the interval has zero width and the gate reaches a verdict on no evidence at
#: all. Four items where the candidate is better on one used to come back PASS,
#: in the same report that said the claim needs about 1,374. Thirty is the
#: conventional floor for a percentile interval to mean anything; it is a
#: parameter so a caller can lower it, but it should take a written reason.
#: v0.5 kept it at 30: raising it to 50 or 67 was tried (calibration
#: follow-up) and only moves G = 30 to INCONCLUSIVE — the excess at G = 67 is
#: untouched — for an 18% loss of power on the audit grid.
MIN_CLUSTERS_FOR_VERDICT = 30

#: The interval `noninferiority` uses by default (one of INTERVAL_METHODS).
#:
#: v0.5 changed it from ``percentile`` to ``cluster_t`` after the calibration
#: follow-up (docs/calibration-followup.md, "Decision"): on the audit grid the
#: percentile gate let a regression exactly at −δ through 6.1% of the time at
#: G = 67 (7.2% at 20,000 iterations), the cluster-robust t 4.8–5.7% across
#: three independent seed sets, at about 5% less power for an unchanged model.
#: The t interval is also deterministic — no seed, no iteration count, no
#: Monte-Carlo wobble at the margin — and its bounds do not snap to the
#: lattice of attainable means. ``--interval-method percentile`` reproduces
#: v0.4 verdicts.
INTERVAL_METHOD = "cluster_t"

#: The one-sided α the gate computes its interval at: 0.045, i.e. a 91%
#: two-sided interval, for a false-PASS target of 5% at Δ = −δ.
#:
#: The target is the conventional α = 0.05. At nominal 0.05 the cluster-robust
#: t interval passed a regression exactly at −δ 4.9%, 5.4% and 5.5% of the
#: time on three independent seed sets of the audit grid (G 30/67/200,
#: ρ 0/0.3, ψ 0.2, m 3; 6,000–12,000 replicates each); at nominal 0.045 it is
#: 4.5%, 4.9% and 5.0%. Choosing the nominal level so that the actual rate
#: meets the target is calibration in the sense of Loh (1987). It is calibrated
#: on that grid only: at ψ = 0.1 with strong clustering the gate is still
#: liberal (docs/calibration-followup.md). Planning helpers
#: (`paired_n_for_noninferiority`, `pass_probability_if_equal`) keep their
#: α = 0.05 default; the report passes this value.
GATE_ALPHA = 0.045

#: How each method is named in verdict.json `method`.
METHOD_LABELS = {"percentile": "cluster_bootstrap_percentile",
                 "studentized": "cluster_bootstrap_studentized",
                 "bca": "cluster_bootstrap_bca",
                 "expanded_percentile": "cluster_bootstrap_expanded_percentile",
                 "cluster_t": "cluster_robust_t",
                 "cluster_t_skew": "cluster_robust_t_johnson",
                 "empirical_likelihood": "cluster_empirical_likelihood",
                 "empirical_likelihood_t": "cluster_empirical_likelihood_t"}


def noninferiority(pairs: Sequence[tuple[float, float]], delta: float,
                   clusters: Sequence[str] | None = None,
                   alpha: float = 0.05, iters: int = 20000, seed: int = 0,
                   min_clusters: int = MIN_CLUSTERS_FOR_VERDICT,
                   method: str | None = None) -> tuple[str, float, float, float]:
    """Decide PASS / FAIL / INCONCLUSIVE for a candidate against a baseline.

    The question a CI gate has to answer is not "did we manage to prove a
    regression?" but "have we shown there isn't one?". On a small slice the
    first question always answers no, which is exactly why a threshold-only gate
    waves everything through. So the burden of proof moves to the candidate:

        PASS          lower confidence bound > -delta   non-inferiority shown
        FAIL          upper bound            < -delta   regression shown
        INCONCLUSIVE  the interval straddles -delta     the slice is too small

    INCONCLUSIVE blocks by default. Absence of evidence is not evidence of
    absence, and no build should ship on the difference.
    """
    if not pairs:
        return ("INCONCLUSIVE", 0.0, 0.0, 0.0)
    d, lo, hi = cluster_bootstrap_interval(pairs, clusters, iters=iters, seed=seed,
                                           level=1 - 2 * alpha,
                                           method=method or INTERVAL_METHOD)
    # Two runs that agree on every single item are the one case where a tiny
    # slice still settles the question, because the evidence is not statistical:
    # nothing moved, so nothing regressed. Everything else has to clear the bar.
    identical = all(a == b for a, b in pairs)
    if not identical:
        k = len(set(clusters)) if clusters else len(pairs)
        if k < min_clusters or (hi - lo) < 1e-12:
            return ("INCONCLUSIVE", d, lo, hi)
    if lo > -delta:
        return ("PASS", d, lo, hi)
    if hi < -delta:
        return ("FAIL", d, lo, hi)
    return ("INCONCLUSIVE", d, lo, hi)


def paired_n_for_noninferiority(delta: float, discordance: float = 0.20,
                                alpha: float = 0.05, power: float = 0.80) -> int:
    """How many paired items a non-inferiority claim needs.

    n = (z_{1-alpha} + z_{1-beta})^2 x psi / delta^2, with psi the share of items
    on which the two models disagree. At delta=0.03 and 20% discordance this is
    about 1,370 items, which is the number that should govern how a gate slice is
    sized. A 48-item smoke slice cannot support the claim at any delta, and the
    report says so rather than pretending.
    """
    if delta <= 0:
        return 0
    z_a = _z(1.0 - alpha)             # one-sided
    z_b = _z(power)
    return math.ceil((z_a + z_b) ** 2 * discordance / (delta * delta))


def pass_probability_if_equal(delta: float, msq_diff: float, n_eff: float,
                              alpha: float = 0.05,
                              min_clusters: int = MIN_CLUSTERS_FOR_VERDICT) -> float:
    """P(PASS) for a candidate that is *exactly* as good as the baseline.

    The inverse of `paired_n_for_noninferiority`: given the slice we actually
    have, how often would the gate clear a model that did not change? Under
    equality the mean paired difference is N(0, msq/n_eff), where msq is the
    mean squared per-item difference (for binary scores that is the discordance
    rate psi). PASS requires the lower (1-2 alpha) bound to clear -delta, i.e.
    d_hat > -delta + z_{1-alpha} SE, so

        P(PASS) = Phi(delta / SE - z_{1-alpha}).

    On 200 items with 10% discordance that is about 40%: a report that says
    INCONCLUSIVE most of the time is not broken, it is describing a slice that
    is too small, and this number says so in advance.
    """
    if n_eff < min_clusters or delta <= 0:
        return 0.0
    if msq_diff <= 0:
        return 1.0
    se = math.sqrt(msq_diff / n_eff)
    return _phi(delta / se - _z(1.0 - alpha))
