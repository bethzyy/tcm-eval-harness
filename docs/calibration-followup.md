# Calibration follow-up · 校准追加实验（2026-09-25）

> **v0.5 decision:** see [Decision · 决定](#decision--决定) at the end — the gate now uses a cluster-robust t interval at one-sided α = 0.045.

The main study (then `calibration.md`, now [`calibration-v0.4-percentile.md`](calibration-v0.4-percentile.md), 200 reps per cell) had a few cells outside the audit's bands. This
follow-up re-ran only those regions with more replicates, to separate Monte-Carlo noise from real
miscalibration. Raw rows: `calibration-followup.json`. Same simulator and the same harness
`noninferiority()` (`stats.py` sha256[:16] `e2f1971581d5aa9f`); m = 3, ψ = 0.2, δ = 0.03.

Reproduce (from the repository root):

```bash
python -c "import sys; sys.path.insert(0,'tools'); import calibrate as c; print(c.run_study(reps=1000, iters=2000, grid_g=(67,), grid_delta=(-0.03,)))"
```

(Since v0.5 `run_study` defaults to the shipped gate; add `method="percentile", alpha=0.05` to reproduce the numbers below. The other two runs: `reps=400, iters=20000, grid_g=(67,), grid_delta=(-0.03,)` and
`reps=1000, iters=2000, grid_g=(30,)`.)

| run | cells | pooled coverage (nominal 0.90) | pooled P(PASS \| Δ = −δ) (nominal 0.05) |
|---|---|---:|---:|
| G = 67, Δ = −0.03, iters 2,000, 1,000 reps/cell | ρ ∈ {0, 0.3, 0.6} | 0.898 (SE 0.005) | **0.061** (SE 0.004) |
| G = 67, Δ = −0.03, iters 20,000 (the gate's default), 400 reps/cell | ρ ∈ {0, 0.3, 0.6} | 0.896 (SE 0.009) | **0.072** (SE 0.006) |
| G = 30, all Δ, iters 2,000, 1,000 reps/cell | 12 cells | **0.873** (SE 0.003) | 0.057 (SE 0.004) |

Per cell (coverage / P(PASS)): G=67 iters 2,000: ρ=0 0.903 / 0.062 · ρ=0.3 0.899 / 0.061 · ρ=0.6
0.892 / 0.060. G=67 iters 20,000: 0.900 / 0.072 · 0.905 / 0.068 · 0.882 / 0.075. G=30 at Δ=−0.03:
0.871 / 0.062 · 0.889 / 0.049 · 0.877 / 0.059.

## What this says · 结论

1. **The 200-rep outliers were mostly noise.** At G = 67 the main study showed P(PASS | −δ) of
   0.095 and 0.105; with 1,000 reps the same cells give 0.060–0.062.
   主研究里 G=67 的 0.095/0.105 主要是抽样噪声。
2. **But the gate is mildly liberal at small G.** At G = 67 the false-PASS rate is 6–7%, not 5%
   (2.8 SE above 0.05 at 3,000 reps; 3.5 SE at the default 20,000 iterations). At G = 30 coverage is
   0.873, below the nominal 0.90, though inside the audit band [0.86, 0.95]. This matches the usual
   small-sample behaviour of percentile-bootstrap intervals; the simulation does not identify the
   cause.
   小 G 时门禁略偏宽松：G=67 错放行约 6–7%（名义 5%）；G=30 覆盖率 0.873（名义 0.90，仍在带内）。
3. **Against the audit's bands** ([0.86, 0.95], ≤ 6%): G = 30 coverage passes; G = 67 false PASS sits
   on the 6% line (0.061) and exceeds it at the default iteration count (0.072).
   按审计带宽：G=67 的错放行率压线（0.061），在默认迭代数下超线（0.072）。
4. **Options, not done here** (they change `stats.py`, which is out of scope for this component):
   a BCa or studentized cluster bootstrap; a small-sample correction to the percentile interval; or
   raising `MIN_CLUSTERS_FOR_VERDICT`. Each needs this study re-run before and after.
   可选修法（均改 stats.py，不在本组件范围）：BCa/studentized bootstrap、小样本校正，或提高最小簇数；改前改后都要重跑本研究。

## Decision · 决定

*(Added 2026-09-25 by E3, harness 0.5.0.dev0. Everything above this heading is the P4-E follow-up
of the v0.4 percentile gate, unchanged.)*

**Shipped in v0.5: the cluster-robust t interval (CR1 standard error, t with G − 1 df) at one-sided
α = 0.045 — a 91% two-sided interval — with the cluster floor left at 30.**
`stats.INTERVAL_METHOD = "cluster_t"`, `stats.GATE_ALPHA = 0.045`.
`compare --interval-method percentile --alpha 0.05` reproduces the v0.4 gate.

v0.5 采用：聚类稳健 t 区间（CR1 标准误，自由度 G − 1），单侧 α = 0.045（即 91% 双侧区间），最小簇数仍为 30。
`--interval-method percentile --alpha 0.05` 可复现 v0.4 门禁。

### What was compared · 比较了什么

The grid asked for: G ∈ {30, 67, 200}, ρ ∈ {0, 0.3}, true Δ ∈ {−δ, 0}, ψ = 0.2, m = 3, δ = 0.03,
**1,000 replicates per cell** (6,000 per method at Δ = −δ), bootstrap methods at 2,000 iterations,
every method on the *same* simulated data (the replicate seed does not depend on the method), all
first at the textbook one-sided α = 0.05. "Power" = P(PASS | Δ = 0) pooled over the six Δ = 0
cells; "vs v0.4" is relative to the percentile row on the same seeds. Raising
`MIN_CLUSTERS_FOR_VERDICT` needs no new simulation: it turns every verdict at G below the floor into
INCONCLUSIVE and changes nothing else.

Reproduce (from the repository root):

- `python tools/calibrate.py --compare-methods percentile,studentized,bca,expanded_percentile --reps 1000 --json docs/calibration-methods.json`
  (38 min on 12 cores; also holds the two derived floor variants)
- `python tools/calibration_decision.py` (11 min → `docs/calibration-decision.json`: the chosen
  interval on three seed sets at both α, m = 1 and m = 5, and the ψ = 0.1 stress test)
- the extra methods and the independent-seed bootstrap runs: `docs/calibration-methods-extra.json`

**Table 1 — first seed set (replicates 0–999), nominal α = 0.05 unless stated** · 第一组种子

| method | false PASS G=30 | G=67 | G=200 | **pooled** | power (PASS \| Δ=0) | vs v0.4 |
|---|---:|---:|---:|---:|---:|---:|
| `percentile` (v0.4 gate) | 0.056 | **0.061** | 0.046 | **0.054** | 0.280 | — |
| `percentile` + MIN_CLUSTERS 50 | 0.000 | **0.061** | 0.046 | 0.036 | 0.231 | −18% |
| `percentile` + MIN_CLUSTERS 67 | 0.000 | **0.061** | 0.046 | 0.036 | 0.231 | −18% |
| `studentized` (bootstrap-t) | **0.061** | 0.051 | 0.049 | **0.054** | 0.275 | −2% |
| `bca` | **0.065** | **0.062** | 0.047 | **0.058** | 0.284 | +1% |
| `expanded_percentile` (Hesterberg 2015) | 0.049 | **0.057** | 0.044 | 0.050 | 0.268 | −4% |
| `cluster_t` | 0.050 | 0.048 | 0.049 | 0.049 | 0.266 | −5% |
| `cluster_t_skew` (Johnson 1978) | 0.051 | 0.051 | 0.050 | 0.051 | 0.268 | −4% |
| `empirical_likelihood` | 0.059 | 0.051 | 0.049 | 0.053 | 0.273 | −2% |
| `empirical_likelihood_t` | 0.056 | 0.048 | 0.049 | 0.051 | 0.266 | −5% |
| **`cluster_t`, α = 0.045 (shipped)** | 0.048 | 0.044 | 0.044 | **0.045** | 0.254 | **−9%** |

MIN_CLUSTERS 67 equals 50 here because the rule is `clusters < floor`: G = 67 still gets a verdict.
Monte-Carlo SE of a pooled rate near 0.05 at 6,000 replicates: ±0.003; of one G (2,000): ±0.005.

**Table 2 — independent seed sets** · 换一批模拟数据复核

| method | seeds | reps / cell | false PASS G=30 | G=67 | G=200 | **pooled** | power | vs v0.4 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `percentile` (v0.4) | 100000– | 1,000 | 0.068 | 0.056 | 0.051 | **0.058** | 0.267 | — |
| `expanded_percentile` | 100000– | 1,000 | 0.057 | 0.052 | 0.050 | **0.053** | 0.255 | −4% |
| `cluster_t` | 100000– | 2,000 | 0.056 | 0.052 | 0.054 | **0.054** | 0.257 | −4% |
| `cluster_t` | 200000– | 2,000 | 0.054 | 0.057 | 0.055 | **0.055** | 0.266 | |
| **`cluster_t`, α = 0.045** | 100000– | 2,000 | 0.052 | 0.046 | 0.048 | **0.049** | 0.243 | −9% |
| **`cluster_t`, α = 0.045** | 200000– | 2,000 | 0.050 | 0.052 | 0.048 | **0.050** | 0.252 | |

("vs v0.4" on the 2,000-replicate rows compares with the percentile row's 1,000 replicates, which
are the first half of the same seeds.)

### Why this one · 为什么选它

1. **No option at the textbook α meets "false PASS ≤ 5%" reliably.** On the first seed set
   `cluster_t` (0.049) and `expanded_percentile` (0.050) do; on independent seeds they come back at
   0.053–0.055. The first-set result was luck. Pooled over 30,000 replicates at −δ, `cluster_t` at
   α = 0.05 runs at 5.3% (SE ±0.13 points) — less liberal than the v0.4 percentile gate (5.6% over
   12,000), not at 5%.
   名义 α = 0.05 下没有方案能稳定做到 ≤ 5%：第一组种子里 cluster_t 与 expanded 过线，换种子后回到 5.3–5.5%。
2. **Raising the cluster floor does not fix it.** MIN_CLUSTERS 50 or 67 only removes G = 30; G = 67
   stays at 6.1% (5.6% on the other seeds), and 18% of the power goes — all of G = 30's.
   提高最小簇数只是把 G = 30 挡掉，G = 67 仍 6.1%，功效损失 18%。
3. **Studentized and BCa are worse at G = 30** (6.1%, 6.5%) — the known small-sample instability of
   both. Empirical likelihood and a skewness-corrected t do not beat the plain t.
4. **The shipped choice** — `cluster_t` with its nominal one-sided α lowered to 0.045 — is the only
   option that is ≤ 5% pooled on all three seed sets (0.045, 0.049, 0.050); single-G values reach
   0.052, within one Monte-Carlo SE. It costs about **9% of power** against the v0.4 gate (0.254 vs
   0.280; 0.243 vs 0.267), half of what the floor raise costs, and small slices stay eligible.
   Setting the nominal level so that the actual rate meets the target is calibration in Loh's (1987)
   sense, and it is calibrated on this grid only (see the stress test). The t interval is also
   deterministic — no seed, no iteration count. The v0.4 gate's false-PASS rate at G = 67 moved from
   0.061 to 0.072 between 2,000 and 20,000 iterations (above): percentile bounds of binary data sit
   on the lattice of attainable means, and at n = 201 the lattice point next to −δ is −6/201, just
   inside the margin.
   现行方案是三组种子合并都 ≤ 5% 的唯一选项（0.045 / 0.049 / 0.050），功效比 v0.4 低约 9%，是提高簇数方案损失的一半；区间是确定性的，不受迭代次数影响。
5. **The full 48-cell audit grid** (1,000 replicates per cell, [`calibration.md`](calibration.md)):
   coverage of the 91% interval 0.903–0.912 pooled by G; P(PASS | Δ = −δ) 0.041–0.048 by G;
   accepted under A1–A3. Other cluster sizes (seeds 100000–, 2,000 per cell): m = 1 pooled 0.048
   (G = 30: 0.059), m = 5 pooled 0.047.

### Stress test: low discordance · 压力测试：低不一致率

ψ = 0.1 (two similar model versions), Δ = −δ; shipped gate 2,000 replicates per cell, v0.4 gate
1,000 (seeds 300000–):

| G | ρ | shipped (t, α 0.045) | v0.4 (percentile, α 0.05) |
|---:|---:|---:|---:|
| 30 | 0 | 0.056 | 0.053 |
| 30 | 0.3 | **0.073** | **0.085** |
| 30 | 0.6 | **0.097** | **0.122** |
| 67 | 0 | 0.046 | **0.072** |
| 67 | 0.3 | 0.052 | **0.081** |
| 67 | 0.6 | 0.058 | **0.091** |
| 200 | 0 / 0.3 / 0.6 | 0.043 / 0.043 / 0.049 | 0.041 / 0.044 / 0.049 |

At ψ = 0.1, G = 30 and ρ = 0.6 **no interval tried stays near 5%** (at nominal α: percentile 12%,
BCa 14%, studentized 13%, empirical likelihood 11%, cluster t 11%; rows in
`calibration-methods-extra.json`). With 10% discordance, 30 cases and strong within-case correlation
there are only a handful of discordant cases, and no interval computed from them can know the truth.
The shipped gate brings G = 67 from 7–9% down to 4.6–5.8% but leaves G = 30 at 7–10%. What would fix
it — an exact or score-type test on the discordant cases, or a floor on *discordant* clusters rather
than on clusters — is not implemented; it is listed as open.
ψ = 0.1、G = 30、簇内相关强时，所有试过的区间都明显偏松（现行 7–10%）：不一致的病案只有几个，任何区间都无从得知真值。列为未决。

### What changed in the demo · demo 的变化

Same verdict. v0.4: **PASS**, Δ +0.098, 90% CI [+0.053, +0.144], P(PASS | equal) 28%, "needs roughly
1374". v0.5: **PASS**, Δ +0.098, **91% CI [+0.051, +0.145]**, P(PASS | equal) **26%**, "needs roughly
**1431**" (the report's sample-size line now uses the gate's α). At the textbook 90% level the t
interval would be [+0.0526, +0.1438], the percentile [+0.0531, +0.1435].
demo 结论不变（PASS，Δ +0.098）；区间由 90% [+0.053, +0.144] 变为 91% [+0.051, +0.145]；等效模型 PASS 概率 28% → 26%；所需样本 1374 → 1431。
