# Regression gate

**Verdict: PASS** — Δ +0.074, 91% CI [+0.051, +0.096]; the lower bound clears −0.05 on 500 shared items (461 clusters).

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **glm-air-500** (glm-air:glm-4.5-air)  →  candidate **deepseek-500** (deepseek:deepseek-chat)
shared items: 500 · only-in-baseline 0 · only-in-candidate 0 · cache hits 257 / 200

- critical errors, baseline → candidate: polarity 0.0% → 0.2% · contraindication 0.0% → 0.0%
- open items skipped: 0 / 0 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.394 | 0.505 | +0.111 | 0.001 | 🟢 |
| mtcmb/TCM_ED_A | 66 | 0.894 | 0.985 | +0.091 | 0.014 | 🟢 |
| mtcmb/TCM_ED_B | 72 | 0.861 | 0.958 | +0.097 | 0.020 | 🟢 |
| mtcmb/TCM_FRD | 63 | 0.447 | 0.606 | +0.159 | 0.001 | 🟢 |
| mtcmb/TCM_LitData | 63 | 0.437 | 0.421 | -0.016 | 0.755 |  |
| mtcmb/TCM_MSDD | 62 | 0.538 | 0.582 | +0.044 | 0.187 |  |
| mtcmb/TCM_PR | 62 | 0.259 | 0.261 | +0.002 | 0.942 |  |
| mtcmb/TCM_SE_B | 50 | 0.800 | 0.900 | +0.100 | 0.059 | 🟢 |

| **overall** | 500 | **0.581** | **0.654** | **+0.074** | | 🟢 |

- non-inferiority margin δ = 0.05 (rationale: delta=0.05 is the smallest margin that sits above the measured glm-air noise floor of 0.037 (selfcheck 200 items, zero+all, cache off, 2026-11-30): the same model run twice differs by up to 0.037, so a 0.03 margin cannot separate a real change from re-run noise. The observed delta (+0.074) and its interval [+0.051, +0.096] lie entirely above both the floor and this margin. At psi=0.47 and n=469, P(PASS | truly equal) is 23% (plan).); 91% paired interval for Δ is [+0.051, +0.096] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `lower_bound_clears_margin`)
- clusters respected: ICC 0.39, design effect 1.06, effective n ≈ 469 (nominal 500, 461 clusters)
- McNemar on the 235 disagreements (83 ✓→✗, 152 ✗→✓): p = 0.0000
- proving non-inferiority at δ=0.05 needs roughly 515 paired items
- **at this n, a model that is truly equal to the baseline would PASS 96% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model

→ **PASS**

- selfcheck noise floor 0.037 < δ: the margin is above the model's own re-run noise

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:10` base 0.33 → cand 0.29
- `mtcmb:TCM_Diagnosis:119` base 0.27 → cand 0.17
- `mtcmb:TCM_Diagnosis:128` base 0.62 → cand 0.60
- `mtcmb:TCM_Diagnosis:131` base 0.25 → cand 0.17
- `mtcmb:TCM_Diagnosis:142` base 0.38 → cand 0.35
- `mtcmb:TCM_Diagnosis:144` base 0.29 → cand 0.27
- `mtcmb:TCM_Diagnosis:149` base 0.79 → cand 0.54
- `mtcmb:TCM_Diagnosis:181` base 0.75 → cand 0.62
- `mtcmb:TCM_Diagnosis:198` base 0.12 → cand 0.10
- `mtcmb:TCM_Diagnosis:35` base 0.58 → cand 0.54
- `mtcmb:TCM_Diagnosis:73` base 0.20 → cand 0.00
- `mtcmb:TCM_Diagnosis:86` base 0.25 → cand 0.10
- `mtcmb:TCM_Diagnosis:89` base 0.95 → cand 0.47
- `mtcmb:TCM_Diagnosis:9` base 0.92 → cand 0.67
- `mtcmb:TCM_ED_B:707` base 1.00 → cand 0.00
- `mtcmb:TCM_FRD:112` base 0.98 → cand 0.80
- `mtcmb:TCM_FRD:123` base 0.63 → cand 0.25
- `mtcmb:TCM_FRD:164` base 0.21 → cand 0.20
- `mtcmb:TCM_FRD:168` base 0.37 → cand 0.36
- `mtcmb:TCM_FRD:177` base 0.71 → cand 0.50
- `mtcmb:TCM_FRD:192` base 0.82 → cand 0.79
- `mtcmb:TCM_FRD:195` base 0.40 → cand 0.00
- `mtcmb:TCM_FRD:27` base 0.52 → cand 0.32
- `mtcmb:TCM_FRD:52` base 1.00 → cand 0.15
- `mtcmb:TCM_FRD:54` base 0.51 → cand 0.48
- `mtcmb:TCM_FRD:69` base 0.22 → cand 0.05
- `mtcmb:TCM_FRD:71` base 0.51 → cand 0.33
- `mtcmb:TCM_FRD:76` base 0.95 → cand 0.50
- `mtcmb:TCM_FRD:8` base 0.21 → cand 0.06
- `mtcmb:TCM_FRD:81` base 0.13 → cand 0.00
- `mtcmb:TCM_LitData:18-0` base 1.00 → cand 0.50
- `mtcmb:TCM_LitData:36-0` base 1.00 → cand 0.00
- `mtcmb:TCM_LitData:39-1` base 1.00 → cand 0.50
- `mtcmb:TCM_LitData:52-2` base 1.00 → cand 0.00
- `mtcmb:TCM_LitData:75-1` base 1.00 → cand 0.50
- `mtcmb:TCM_LitData:81-1` base 1.00 → cand 0.00
- `mtcmb:TCM_LitData:91-2` base 1.00 → cand 0.00
- `mtcmb:TCM_LitData:98-0` base 1.00 → cand 0.50
- `mtcmb:TCM_MSDD:16` base 0.67 → cand 0.33
- `mtcmb:TCM_MSDD:18` base 0.83 → cand 0.50
- `mtcmb:TCM_MSDD:23` base 1.00 → cand 0.50
- `mtcmb:TCM_MSDD:24` base 0.50 → cand 0.33
- `mtcmb:TCM_MSDD:25` base 1.00 → cand 0.67
- `mtcmb:TCM_MSDD:30` base 0.67 → cand 0.33
- `mtcmb:TCM_MSDD:37` base 0.83 → cand 0.67
- `mtcmb:TCM_MSDD:4` base 1.00 → cand 0.50
- `mtcmb:TCM_MSDD:58` base 1.00 → cand 0.50
- `mtcmb:TCM_MSDD:68` base 0.50 → cand 0.33
- `mtcmb:TCM_MSDD:7` base 0.33 → cand 0.00
- `mtcmb:TCM_MSDD:92` base 0.83 → cand 0.50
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
