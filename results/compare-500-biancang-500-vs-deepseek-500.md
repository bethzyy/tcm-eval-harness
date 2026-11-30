# Regression gate

**Verdict: FAIL** — Δ -0.278, 91% CI [-0.308, -0.248]; the upper bound is below −0.03. · report **INCOMPLETE** (SPEC §8.1; missing: `margin_rationale`, `contamination`, `selfcheck_noise_floor`, `tos_versions`)

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **deepseek-500** (deepseek:deepseek-chat)  →  candidate **biancang-500** (biancang:biancang)
shared items: 498 · only-in-baseline 2 · only-in-candidate 0 · provider errors excluded: 2 · cache hits 200 / 380

- critical errors, baseline → candidate: polarity 0.2% → 0.0% · contraindication 0.0% → 0.0%
- open items skipped: 0 / 0 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

> ⚠ Different answer-forcing settings (all vs off); one run had a second extraction pass and the other did not.
> ⚠ Truncation rate differs (0.0% vs 5.8%): responses cut off by `max_tokens` are a configuration effect, and part of any Δ below is that, not knowledge.

> candidate error rows: 2 of 500 (0.4%; limit 2%) — by task: mtcmb/TCM_PR 2
> on the baseline those 2 items scored **0.143** against **0.657** for the rest (z = 0.00; the heuristic flags z > 1.645 with a gap ≥ 0.1); a large gap means the candidate lost the hard items and the survivors are an easier slice

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.505 | 0.000 | -0.505 | 0.001 | 🔴 |
| mtcmb/TCM_ED_A | 66 | 0.985 | 0.924 | -0.061 | 0.102 | ⚠ unproven |
| mtcmb/TCM_ED_B | 72 | 0.958 | 0.931 | -0.028 | 0.480 |  |
| mtcmb/TCM_FRD | 63 | 0.606 | 0.000 | -0.606 | 0.001 | 🔴 |
| mtcmb/TCM_LitData | 63 | 0.421 | 0.389 | -0.032 | 0.448 |  |
| mtcmb/TCM_MSDD | 62 | 0.582 | 0.004 | -0.578 | 0.001 | 🔴 |
| mtcmb/TCM_PR | 60 | 0.265 | 0.014 | -0.251 | 0.001 | 🔴 |
| mtcmb/TCM_SE_B | 50 | 0.900 | 0.700 | -0.200 | 0.004 | 🔴 |

| **overall** | 498 | **0.657** | **0.379** | **-0.278** | | 🔴 |

- non-inferiority margin δ = 0.03 (no rationale given: `--margin-rationale`); 91% paired interval for Δ is [-0.308, -0.248] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `upper_bound_below_margin`)
- clusters respected: ICC 0.61, design effect 1.10, effective n ≈ 451 (nominal 498, 459 clusters)
- McNemar on the 279 disagreements (264 ✓→✗, 15 ✗→✓): p = 0.0000
- proving non-inferiority at δ=0.03 needs roughly 1431 paired items
- **at this n, a model that is truly equal to the baseline would PASS 36% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model

**Tasks that regressed with evidence** (BH-corrected at q=0.1): mtcmb/TCM_Diagnosis (Δ-0.505, n=62); mtcmb/TCM_FRD (Δ-0.606, n=63); mtcmb/TCM_MSDD (Δ-0.578, n=62); mtcmb/TCM_PR (Δ-0.251, n=60); mtcmb/TCM_SE_B (Δ-0.200, n=50)

→ **FAIL**

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:10` base 0.29 → cand 0.00
- `mtcmb:TCM_Diagnosis:100` base 0.92 → cand 0.00
- `mtcmb:TCM_Diagnosis:109` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:110` base 0.83 → cand 0.00
- `mtcmb:TCM_Diagnosis:112` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:115` base 0.79 → cand 0.00
- `mtcmb:TCM_Diagnosis:119` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:12` base 0.87 → cand 0.00
- `mtcmb:TCM_Diagnosis:120` base 0.33 → cand 0.00
- `mtcmb:TCM_Diagnosis:121` base 0.29 → cand 0.00
- `mtcmb:TCM_Diagnosis:122` base 0.62 → cand 0.00
- `mtcmb:TCM_Diagnosis:128` base 0.60 → cand 0.00
- `mtcmb:TCM_Diagnosis:13` base 0.58 → cand 0.00
- `mtcmb:TCM_Diagnosis:131` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:134` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:135` base 0.35 → cand 0.00
- `mtcmb:TCM_Diagnosis:138` base 0.92 → cand 0.00
- `mtcmb:TCM_Diagnosis:141` base 0.67 → cand 0.00
- `mtcmb:TCM_Diagnosis:142` base 0.35 → cand 0.00
- `mtcmb:TCM_Diagnosis:143` base 0.67 → cand 0.00
- `mtcmb:TCM_Diagnosis:144` base 0.27 → cand 0.00
- `mtcmb:TCM_Diagnosis:148` base 0.50 → cand 0.00
- `mtcmb:TCM_Diagnosis:149` base 0.54 → cand 0.00
- `mtcmb:TCM_Diagnosis:15` base 0.75 → cand 0.00
- `mtcmb:TCM_Diagnosis:156` base 0.29 → cand 0.00
- `mtcmb:TCM_Diagnosis:165` base 0.60 → cand 0.00
- `mtcmb:TCM_Diagnosis:167` base 0.20 → cand 0.00
- `mtcmb:TCM_Diagnosis:168` base 0.62 → cand 0.00
- `mtcmb:TCM_Diagnosis:172` base 0.75 → cand 0.00
- `mtcmb:TCM_Diagnosis:175` base 0.23 → cand 0.00
- `mtcmb:TCM_Diagnosis:178` base 0.45 → cand 0.00
- `mtcmb:TCM_Diagnosis:18` base 0.88 → cand 0.00
- `mtcmb:TCM_Diagnosis:180` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:181` base 0.62 → cand 0.00
- `mtcmb:TCM_Diagnosis:187` base 0.40 → cand 0.00
- `mtcmb:TCM_Diagnosis:198` base 0.10 → cand 0.00
- `mtcmb:TCM_Diagnosis:2` base 0.58 → cand 0.00
- `mtcmb:TCM_Diagnosis:20` base 0.42 → cand 0.00
- `mtcmb:TCM_Diagnosis:24` base 0.63 → cand 0.00
- `mtcmb:TCM_Diagnosis:28` base 1.00 → cand 0.00
- `mtcmb:TCM_Diagnosis:30` base 0.92 → cand 0.00
- `mtcmb:TCM_Diagnosis:31` base 0.67 → cand 0.00
- `mtcmb:TCM_Diagnosis:32` base 0.67 → cand 0.00
- `mtcmb:TCM_Diagnosis:35` base 0.54 → cand 0.00
- `mtcmb:TCM_Diagnosis:42` base 0.92 → cand 0.00
- `mtcmb:TCM_Diagnosis:47` base 0.78 → cand 0.00
- `mtcmb:TCM_Diagnosis:48` base 0.45 → cand 0.00
- `mtcmb:TCM_Diagnosis:5` base 0.75 → cand 0.00
- `mtcmb:TCM_Diagnosis:59` base 0.42 → cand 0.00
- `mtcmb:TCM_Diagnosis:64` base 0.28 → cand 0.00
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>

---

```text
benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)
harness: tcm-eval 0.5.0.dev0 (verdict schema 1.0)
```
