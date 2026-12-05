# Regression gate

**Verdict: PASS** — Δ +0.052, 91% CI [+0.022, +0.081]; the lower bound clears −0.05 on 500 shared items (461 clusters).

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **biancang-500f** (biancang:biancang)  →  candidate **qwen-base-500f** (qwen-base:qwen-base)
shared items: 500 · only-in-baseline 0 · only-in-candidate 0 · cache hits 500 / 500

- critical errors, baseline → candidate: polarity 1.8% → 0.8% · contraindication 0.8% → 0.2%
- open items skipped: 0 / 0 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

> ⚠ Truncation rate differs (6.2% vs 0.2%): responses cut off by `max_tokens` are a configuration effect, and part of any Δ below is that, not knowledge.

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.177 | 0.269 | +0.092 | 0.001 | 🟢 |
| mtcmb/TCM_ED_A | 66 | 0.924 | 0.818 | -0.106 | 0.035 | 🔴 |
| mtcmb/TCM_ED_B | 72 | 0.931 | 0.792 | -0.139 | 0.008 | 🔴 |
| mtcmb/TCM_FRD | 63 | 0.120 | 0.313 | +0.193 | 0.001 | 🟢 |
| mtcmb/TCM_LitData | 63 | 0.468 | 0.397 | -0.071 | 0.161 | ⚠ unproven |
| mtcmb/TCM_MSDD | 62 | 0.091 | 0.492 | +0.401 | 0.001 | 🟢 |
| mtcmb/TCM_PR | 62 | 0.162 | 0.221 | +0.059 | 0.030 | 🟢 |
| mtcmb/TCM_SE_B | 50 | 0.680 | 0.700 | +0.020 | 0.796 |  |

**Where the points went** (same items both sides)

| task | baseline: fmt · trunc · loop · zero | candidate: fmt · trunc · loop · zero |
|---|---|---|
| mtcmb/TCM_Diagnosis | fmt 0 · trunc 0 · loop 0 · zero 25 | fmt 0 · trunc 0 · loop 0 · zero 9 |
| mtcmb/TCM_ED_A | fmt 0 · trunc 0 · loop 0 · zero 5 | fmt 0 · trunc 0 · loop 0 · zero 12 |
| mtcmb/TCM_ED_B | fmt 0 · trunc 0 · loop 0 · zero 5 | fmt 0 · trunc 0 · loop 0 · zero 15 |
| mtcmb/TCM_FRD | fmt 23 · trunc 23 · loop 23 · zero 32 | fmt 0 · trunc 0 · loop 0 · zero 4 |
| mtcmb/TCM_LitData | fmt 0 · trunc 0 · loop 0 · zero 27 | fmt 0 · trunc 0 · loop 0 · zero 31 |
| mtcmb/TCM_MSDD | fmt 48 · trunc 1 · loop 1 · zero 49 | fmt 0 · trunc 0 · loop 0 · zero 2 |
| mtcmb/TCM_PR | fmt 0 · trunc 7 · loop 5 · zero 29 | fmt 0 · trunc 1 · loop 1 · zero 8 |
| mtcmb/TCM_SE_B | fmt 0 · trunc 0 · loop 0 · zero 16 | fmt 1 · trunc 0 · loop 0 · zero 15 |

> **fmt** = no parseable answer after the extraction pass · **trunc** = cut off by `max_tokens` · **loop** = the scored response fell into a repetition cycle (a loop is usually also truncated — the model would still be cycling; a trunc that is not a loop is a budget effect) · **zero** = rows scoring 0. A task whose zeros are mostly loops is a generation failure, not a knowledge gap, and its Δ is not a Δ about TCM.

| **overall** | 500 | **0.452** | **0.503** | **+0.052** | | 🟢 |

- non-inferiority margin δ = 0.05 (rationale: delta=0.05 is the smallest round margin above all three measured noise floors: glm-air 0.037, biancang 0.025 and qwen-base 0.028 (selfcheck 200 items each, zero+all, cache off; 2026-11-30, 12-01, 12-05). The harness default 0.03 sits inside the glm-air floor, so it cannot separate a real change from re-run noise on that baseline; 0.05 clears all three. This is the control comparison: same server, same provider settings, same 500 items, same quantisation class; only the weights differ. Margin set by bethz on 2026-12-01 for every 500-item verdict and kept unchanged here.); 91% paired interval for Δ is [+0.022, +0.081] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `lower_bound_clears_margin`)
- clusters respected: ICC 0.40, design effect 1.07, effective n ≈ 469 (nominal 500, 461 clusters)
- McNemar on the 282 disagreements (85 ✓→✗, 197 ✗→✓): p = 0.0000
- proving non-inferiority at δ=0.05 needs roughly 515 paired items
- **at this n, a model that is truly equal to the baseline would PASS 86% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model

**Tasks that regressed with evidence** (BH-corrected at q=0.1): mtcmb/TCM_ED_A (Δ-0.106, n=66); mtcmb/TCM_ED_B (Δ-0.139, n=72)

→ **PASS**

- selfcheck noise floor 0.028 < δ: the margin is above the model's own re-run noise

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:110` base 0.50 → cand 0.17
- `mtcmb:TCM_Diagnosis:121` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:122` base 0.33 → cand 0.12
- `mtcmb:TCM_Diagnosis:156` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:175` base 0.17 → cand 0.12
- `mtcmb:TCM_Diagnosis:2` base 0.75 → cand 0.50
- `mtcmb:TCM_Diagnosis:20` base 0.33 → cand 0.12
- `mtcmb:TCM_Diagnosis:28` base 0.50 → cand 0.25
- `mtcmb:TCM_Diagnosis:78` base 0.25 → cand 0.12
- `mtcmb:TCM_Diagnosis:79` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:97` base 0.45 → cand 0.20
- `mtcmb:TCM_ED_A:160` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:318` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:427` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:461` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:698` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:764` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:835` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:96` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:964` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:1093` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:1593` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:2151` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:2452` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:2925` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:3302` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:370` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:4082` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:707` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:731` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:828` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:880` base 1.00 → cand 0.00
- `mtcmb:TCM_FRD:112` base 0.08 → cand 0.04
- `mtcmb:TCM_FRD:115` base 0.38 → cand 0.24
- `mtcmb:TCM_FRD:120` base 0.25 → cand 0.21
- `mtcmb:TCM_FRD:13` base 0.79 → cand 0.44
- `mtcmb:TCM_FRD:163` base 0.17 → cand 0.11
- `mtcmb:TCM_FRD:175` base 0.04 → cand 0.00
- `mtcmb:TCM_FRD:53` base 0.09 → cand 0.00
- `mtcmb:TCM_FRD:54` base 0.42 → cand 0.04
- `mtcmb:TCM_FRD:62` base 0.10 → cand 0.08
- `mtcmb:TCM_FRD:65` base 0.17 → cand 0.00
- `mtcmb:TCM_FRD:69` base 0.29 → cand 0.17
- `mtcmb:TCM_FRD:98` base 0.08 → cand 0.07
- `mtcmb:TCM_LitData:32-1` base 1.00 → cand 0.00
- `mtcmb:TCM_LitData:38-3` base 1.00 → cand 0.00
- `mtcmb:TCM_LitData:47-1` base 1.00 → cand 0.50
- `mtcmb:TCM_LitData:53-1` base 1.00 → cand 0.50
- `mtcmb:TCM_LitData:69-1` base 0.50 → cand 0.00
- `mtcmb:TCM_LitData:70-1` base 1.00 → cand 0.00
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>

## Contamination card · 污染卡（只报告，不门禁）

> 题库为公开考题，污染风险高。以下各项是暴露风险信号，不是污染证据；不合成单一分数，不进入门禁判决。
> The item banks are public exam questions and the contamination risk is high. The signals below are exposure-risk indicators, not proof of contamination; they are not combined into one score and do not enter the verdict.

| signal | status | reading |
|---|---|---|
| option shuffle 选项重排 | not_run | run the same model with `run --shuffle-options` to measure this |
| source date 发布日 vs 训练截止 | reported | 500 items, 500 undated; `qwen-base`: cutoff unknown (500 items unknown) |
| fingerprint 跨题库指纹 | reported | `mtcmb` 9/7306 by 8-gram ≥70%, 2/3442 by 50-char (3864 too short); `tcm_best4sdt` 4/2100 by 8-gram ≥70%, 0/2008 by 50-char (92 too short); `tcmbench` 3/22 by 8-gram ≥70%, 2/18 by 50-char (4 too short) |
| TS-Guessing 遮蔽选项补全 | not_run |  |

Reading guide: a flagged signal is a reason to look, not a finding. 解读：信号亮起是「该去看看」，不是结论。

---

```text
benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)
harness: tcm-eval 0.5.0.dev0 (verdict schema 1.0)
```
