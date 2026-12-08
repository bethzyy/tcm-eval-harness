# Regression gate

**Verdict: INCONCLUSIVE** — Δ -0.055, 91% CI [-0.083, -0.026] straddles −0.05; 500 shared items (461 clusters) are too few to tell.

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **qwen-base-500f** (qwen-base:qwen-base)  →  candidate **biancang-q8-500f** (biancang-q8:biancang-q8)
shared items: 500 · only-in-baseline 0 · only-in-candidate 0 · cache hits 500 / 0

- critical errors, baseline → candidate: polarity 0.8% → 0.8% · contraindication 0.2% → 0.2%
- open items skipped: 0 / 0 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

> ⚠ Truncation rate differs (0.2% vs 7.8%): responses cut off by `max_tokens` are a configuration effect, and part of any Δ below is that, not knowledge.
> ⚠ Provider settings differ between the runs — `timeout` 600.0 → 1800.0 (baseline → candidate). Part of any Δ below measures the setting, not the model.

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.269 | 0.226 | -0.044 | 0.035 |  |
| mtcmb/TCM_ED_A | 66 | 0.818 | 0.924 | +0.106 | 0.052 | 🟢 |
| mtcmb/TCM_ED_B | 72 | 0.792 | 0.931 | +0.139 | 0.004 | 🟢 |
| mtcmb/TCM_FRD | 63 | 0.313 | 0.094 | -0.219 | 0.001 | 🔴 |
| mtcmb/TCM_LitData | 63 | 0.397 | 0.421 | +0.024 | 0.665 |  |
| mtcmb/TCM_MSDD | 62 | 0.492 | 0.024 | -0.468 | 0.001 | 🔴 |
| mtcmb/TCM_PR | 62 | 0.221 | 0.184 | -0.037 | 0.108 |  |
| mtcmb/TCM_SE_B | 50 | 0.700 | 0.740 | +0.040 | 0.564 |  |

**Where the points went** (same items both sides)

| task | baseline: fmt · trunc · loop · zero | candidate: fmt · trunc · loop · zero |
|---|---|---|
| mtcmb/TCM_Diagnosis | fmt 0 · trunc 0 · loop 0 · zero 9 | fmt 1 · trunc 0 · loop 0 · zero 16 |
| mtcmb/TCM_ED_A | fmt 0 · trunc 0 · loop 0 · zero 12 | fmt 0 · trunc 0 · loop 0 · zero 5 |
| mtcmb/TCM_ED_B | fmt 0 · trunc 0 · loop 0 · zero 15 | fmt 0 · trunc 0 · loop 0 · zero 5 |
| mtcmb/TCM_FRD | fmt 0 · trunc 0 · loop 0 · zero 4 | fmt 31 · trunc 14 · loop 14 · zero 39 |
| mtcmb/TCM_LitData | fmt 0 · trunc 0 · loop 0 · zero 31 | fmt 0 · trunc 0 · loop 0 · zero 31 |
| mtcmb/TCM_MSDD | fmt 0 · trunc 0 · loop 0 · zero 2 | fmt 59 · trunc 9 · loop 4 · zero 59 |
| mtcmb/TCM_PR | fmt 0 · trunc 1 · loop 1 · zero 8 | fmt 0 · trunc 16 · loop 6 · zero 21 |
| mtcmb/TCM_SE_B | fmt 1 · trunc 0 · loop 0 · zero 15 | fmt 0 · trunc 0 · loop 0 · zero 13 |

> **fmt** = no parseable answer after the extraction pass · **trunc** = cut off by `max_tokens` · **loop** = the scored response fell into a repetition cycle (a loop is usually also truncated — the model would still be cycling; a trunc that is not a loop is a budget effect) · **zero** = rows scoring 0. A task whose zeros are mostly loops is a generation failure, not a knowledge gap, and its Δ is not a Δ about TCM.

| **overall** | 500 | **0.503** | **0.449** | **-0.055** | | ⚠ |

- non-inferiority margin δ = 0.05 (rationale: delta=0.05 is the smallest round margin above all three measured noise floors: glm-air 0.037, biancang 0.025 and qwen-base 0.028 (selfcheck 200 items each, zero+all, cache off; 2026-11-30, 12-01, 12-05). The harness default 0.03 sits inside the glm-air floor, so it cannot separate a real change from re-run noise on that baseline; 0.05 clears all three. This is the quantisation caveat run planned in docs/q8-caveat-run-plan-2026-12-05.md before the data existed: same server args, same provider settings, same 500 items; the candidate is BianCang at Q8_0 and the baseline is the base model at Q4_K_M, so quantisation is deliberately NOT matched here - the comparison asks whether the Q4_K_M deficit survives at higher precision. The base model was not run at Q8_0. Margin set by bethz on 2026-12-01 for every 500-item verdict and kept unchanged here.); 91% paired interval for Δ is [-0.083, -0.026] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `straddles_margin`)
- clusters respected: ICC 0.35, design effect 1.06, effective n ≈ 472 (nominal 500, 461 clusters)
- McNemar on the 275 disagreements (187 ✓→✗, 88 ✗→✓): p = 0.0000
- proving non-inferiority at δ=0.05 needs roughly 515 paired items
- **at this n, a model that is truly equal to the baseline would PASS 87% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model
- **the interval straddles −0.05, so this run neither showed a regression nor ruled one out.** That is a blocking result, not a pass: run a larger slice (≈515 items) or accept the risk explicitly with `--allow-inconclusive --reason "…"`.

**Tasks that regressed with evidence** (BH-corrected at q=0.1): mtcmb/TCM_FRD (Δ-0.219, n=63); mtcmb/TCM_MSDD (Δ-0.468, n=62)

→ **INCONCLUSIVE**

- selfcheck noise floor 0.013 < δ: the margin is above the model's own re-run noise

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:10` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:109` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:110` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:112` base 0.42 → cand 0.17
- `mtcmb:TCM_Diagnosis:119` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:12` base 0.38 → cand 0.12
- `mtcmb:TCM_Diagnosis:135` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:148` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:149` base 0.33 → cand 0.17
- `mtcmb:TCM_Diagnosis:15` base 0.38 → cand 0.17
- `mtcmb:TCM_Diagnosis:165` base 0.52 → cand 0.42
- `mtcmb:TCM_Diagnosis:168` base 0.50 → cand 0.25
- `mtcmb:TCM_Diagnosis:172` base 0.25 → cand 0.12
- `mtcmb:TCM_Diagnosis:178` base 0.62 → cand 0.54
- `mtcmb:TCM_Diagnosis:181` base 0.33 → cand 0.25
- `mtcmb:TCM_Diagnosis:187` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:198` base 0.25 → cand 0.00
- `mtcmb:TCM_Diagnosis:24` base 0.55 → cand 0.33
- `mtcmb:TCM_Diagnosis:30` base 0.67 → cand 0.42
- `mtcmb:TCM_Diagnosis:42` base 0.38 → cand 0.00
- `mtcmb:TCM_Diagnosis:47` base 0.25 → cand 0.12
- `mtcmb:TCM_Diagnosis:48` base 0.38 → cand 0.10
- `mtcmb:TCM_Diagnosis:5` base 0.42 → cand 0.33
- `mtcmb:TCM_Diagnosis:71` base 0.33 → cand 0.17
- `mtcmb:TCM_Diagnosis:74` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:78` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:84` base 0.17 → cand 0.00
- `mtcmb:TCM_Diagnosis:9` base 0.88 → cand 0.67
- `mtcmb:TCM_ED_A:1138` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:335` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:422` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_B:744` base 1.00 → cand 0.00
- `mtcmb:TCM_FRD:106` base 0.18 → cand 0.00
- `mtcmb:TCM_FRD:107` base 0.15 → cand 0.00
- `mtcmb:TCM_FRD:115` base 0.24 → cand 0.17
- `mtcmb:TCM_FRD:120` base 0.21 → cand 0.00
- `mtcmb:TCM_FRD:122` base 0.26 → cand 0.00
- `mtcmb:TCM_FRD:123` base 0.46 → cand 0.00
- `mtcmb:TCM_FRD:129` base 0.13 → cand 0.00
- `mtcmb:TCM_FRD:13` base 0.44 → cand 0.00
- `mtcmb:TCM_FRD:132` base 0.28 → cand 0.00
- `mtcmb:TCM_FRD:140` base 0.62 → cand 0.00
- `mtcmb:TCM_FRD:145` base 0.07 → cand 0.00
- `mtcmb:TCM_FRD:151` base 0.67 → cand 0.00
- `mtcmb:TCM_FRD:154` base 0.57 → cand 0.00
- `mtcmb:TCM_FRD:16` base 0.39 → cand 0.17
- `mtcmb:TCM_FRD:164` base 0.39 → cand 0.37
- `mtcmb:TCM_FRD:166` base 0.44 → cand 0.00
- `mtcmb:TCM_FRD:168` base 0.17 → cand 0.00
- `mtcmb:TCM_FRD:170` base 0.03 → cand 0.00
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>

## Contamination card · 污染卡（只报告，不门禁）

> 题库为公开考题，污染风险高。以下各项是暴露风险信号，不是污染证据；不合成单一分数，不进入门禁判决。
> The item banks are public exam questions and the contamination risk is high. The signals below are exposure-risk indicators, not proof of contamination; they are not combined into one score and do not enter the verdict.

| signal | status | reading |
|---|---|---|
| option shuffle 选项重排 | not_run | run the same model with `run --shuffle-options` to measure this |
| source date 发布日 vs 训练截止 | reported | 500 items, 500 undated; `biancang-q8`: cutoff unknown (500 items unknown) |
| fingerprint 跨题库指纹 | reported | `mtcmb` 9/7306 by 8-gram ≥70%, 2/3442 by 50-char (3864 too short); `tcm_best4sdt` 4/2100 by 8-gram ≥70%, 0/2008 by 50-char (92 too short); `tcmbench` 3/22 by 8-gram ≥70%, 2/18 by 50-char (4 too short) |
| TS-Guessing 遮蔽选项补全 | not_run |  |

Reading guide: a flagged signal is a reason to look, not a finding. 解读：信号亮起是「该去看看」，不是结论。

---

```text
benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)
harness: tcm-eval 0.5.0.dev0 (verdict schema 1.0)
```
