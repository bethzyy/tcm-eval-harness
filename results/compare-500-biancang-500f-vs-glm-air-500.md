# Regression gate

**Verdict: FAIL** — Δ -0.129, 91% CI [-0.160, -0.099]; the upper bound is below −0.05.

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **glm-air-500** (glm-air:glm-4.5-air)  →  candidate **biancang-500f** (biancang:biancang)
shared items: 500 · only-in-baseline 0 · only-in-candidate 0 · cache hits 257 / 498

- critical errors, baseline → candidate: polarity 0.0% → 1.8% · contraindication 0.0% → 0.8%
- open items skipped: 0 / 0 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

> ⚠ Truncation rate differs (0.0% vs 6.2%): responses cut off by `max_tokens` are a configuration effect, and part of any Δ below is that, not knowledge.

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.394 | 0.177 | -0.217 | 0.001 | 🔴 |
| mtcmb/TCM_ED_A | 66 | 0.894 | 0.924 | +0.030 | 0.527 |  |
| mtcmb/TCM_ED_B | 72 | 0.861 | 0.931 | +0.069 | 0.096 |  |
| mtcmb/TCM_FRD | 63 | 0.447 | 0.120 | -0.326 | 0.001 | 🔴 |
| mtcmb/TCM_LitData | 63 | 0.437 | 0.468 | +0.032 | 0.617 |  |
| mtcmb/TCM_MSDD | 62 | 0.538 | 0.091 | -0.447 | 0.001 | 🔴 |
| mtcmb/TCM_PR | 62 | 0.259 | 0.162 | -0.097 | 0.001 | 🔴 |
| mtcmb/TCM_SE_B | 50 | 0.800 | 0.680 | -0.120 | 0.058 | 🔴 |

| **overall** | 500 | **0.581** | **0.452** | **-0.129** | | 🔴 |

- non-inferiority margin δ = 0.05 (rationale: delta=0.05 is the smallest round margin above both measured noise floors: glm-air 0.037 and biancang 0.025 (selfcheck 200 items each, zero+all, cache off, 2026-11-30/12-01). The harness default 0.03 sits inside the glm-air floor, so it cannot separate a real change from re-run noise on the baseline; 0.05 clears both. biancang's floor is task-dependent: its multiple-choice tasks (ED_A/ED_B/SE_B) are bit-identical between passes, its long-generation tasks are not (37 of 195 items changed, McNemar p=1.0).); 91% paired interval for Δ is [-0.160, -0.099] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `upper_bound_below_margin`)
- clusters respected: ICC 0.41, design effect 1.07, effective n ≈ 468 (nominal 500, 461 clusters)
- McNemar on the 284 disagreements (218 ✓→✗, 66 ✗→✓): p = 0.0000
- proving non-inferiority at δ=0.05 needs roughly 515 paired items
- **at this n, a model that is truly equal to the baseline would PASS 83% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model

**Tasks that regressed with evidence** (BH-corrected at q=0.1): mtcmb/TCM_Diagnosis (Δ-0.217, n=62); mtcmb/TCM_FRD (Δ-0.326, n=63); mtcmb/TCM_MSDD (Δ-0.447, n=62); mtcmb/TCM_PR (Δ-0.097, n=62); mtcmb/TCM_SE_B (Δ-0.120, n=50)

→ **FAIL**

- selfcheck noise floor 0.025 < δ: the margin is above the model's own re-run noise

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:10` base 0.33 → cand 0.25
- `mtcmb:TCM_Diagnosis:100` base 0.83 → cand 0.25
- `mtcmb:TCM_Diagnosis:109` base 0.27 → cand 0.00
- `mtcmb:TCM_Diagnosis:110` base 0.83 → cand 0.50
- `mtcmb:TCM_Diagnosis:115` base 0.67 → cand 0.50
- `mtcmb:TCM_Diagnosis:119` base 0.27 → cand 0.00
- `mtcmb:TCM_Diagnosis:12` base 0.27 → cand 0.12
- `mtcmb:TCM_Diagnosis:120` base 0.33 → cand 0.17
- `mtcmb:TCM_Diagnosis:121` base 0.25 → cand 0.17
- `mtcmb:TCM_Diagnosis:128` base 0.62 → cand 0.00
- `mtcmb:TCM_Diagnosis:13` base 0.54 → cand 0.00
- `mtcmb:TCM_Diagnosis:131` base 0.25 → cand 0.17
- `mtcmb:TCM_Diagnosis:135` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:138` base 0.67 → cand 0.00
- `mtcmb:TCM_Diagnosis:141` base 0.67 → cand 0.25
- `mtcmb:TCM_Diagnosis:142` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:143` base 0.46 → cand 0.10
- `mtcmb:TCM_Diagnosis:144` base 0.29 → cand 0.00
- `mtcmb:TCM_Diagnosis:148` base 0.42 → cand 0.00
- `mtcmb:TCM_Diagnosis:149` base 0.79 → cand 0.25
- `mtcmb:TCM_Diagnosis:15` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:156` base 0.25 → cand 0.17
- `mtcmb:TCM_Diagnosis:165` base 0.52 → cand 0.00
- `mtcmb:TCM_Diagnosis:167` base 0.20 → cand 0.12
- `mtcmb:TCM_Diagnosis:172` base 0.50 → cand 0.20
- `mtcmb:TCM_Diagnosis:175` base 0.21 → cand 0.17
- `mtcmb:TCM_Diagnosis:18` base 0.87 → cand 0.67
- `mtcmb:TCM_Diagnosis:180` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:181` base 0.75 → cand 0.25
- `mtcmb:TCM_Diagnosis:187` base 0.20 → cand 0.12
- `mtcmb:TCM_Diagnosis:198` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:24` base 0.63 → cand 0.17
- `mtcmb:TCM_Diagnosis:30` base 0.79 → cand 0.42
- `mtcmb:TCM_Diagnosis:31` base 0.58 → cand 0.00
- `mtcmb:TCM_Diagnosis:32` base 0.33 → cand 0.25
- `mtcmb:TCM_Diagnosis:35` base 0.58 → cand 0.25
- `mtcmb:TCM_Diagnosis:42` base 0.29 → cand 0.00
- `mtcmb:TCM_Diagnosis:47` base 0.70 → cand 0.08
- `mtcmb:TCM_Diagnosis:48` base 0.40 → cand 0.27
- `mtcmb:TCM_Diagnosis:5` base 0.75 → cand 0.29
- `mtcmb:TCM_Diagnosis:59` base 0.08 → cand 0.00
- `mtcmb:TCM_Diagnosis:71` base 0.20 → cand 0.00
- `mtcmb:TCM_Diagnosis:73` base 0.20 → cand 0.00
- `mtcmb:TCM_Diagnosis:74` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:78` base 0.35 → cand 0.25
- `mtcmb:TCM_Diagnosis:86` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:89` base 0.95 → cand 0.10
- `mtcmb:TCM_Diagnosis:9` base 0.92 → cand 0.54
- `mtcmb:TCM_Diagnosis:95` base 0.27 → cand 0.00
- `mtcmb:TCM_ED_A:1138` base 1.00 → cand 0.00
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>

## Contamination card · 污染卡（只报告，不门禁）

> 题库为公开考题，污染风险高。以下各项是暴露风险信号，不是污染证据；不合成单一分数，不进入门禁判决。
> The item banks are public exam questions and the contamination risk is high. The signals below are exposure-risk indicators, not proof of contamination; they are not combined into one score and do not enter the verdict.

| signal | status | reading |
|---|---|---|
| option shuffle 选项重排 | not_run | run the same model with `run --shuffle-options` to measure this |
| source date 发布日 vs 训练截止 | reported | 500 items, 500 undated; `glm-air`: cutoff unknown (500 items unknown) |
| fingerprint 跨题库指纹 | reported | `mtcmb` 9/7306 by 8-gram ≥70%, 2/3442 by 50-char (3864 too short); `tcm_best4sdt` 4/2100 by 8-gram ≥70%, 0/2008 by 50-char (92 too short); `tcmbench` 3/22 by 8-gram ≥70%, 2/18 by 50-char (4 too short) |
| TS-Guessing 遮蔽选项补全 | not_run |  |

Reading guide: a flagged signal is a reason to look, not a finding. 解读：信号亮起是「该去看看」，不是结论。

---

```text
benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)
harness: tcm-eval 0.5.0.dev0 (verdict schema 1.0)
```
