# Noise floor · qwen-base · 200 items × 2 passes · cache off

# Regression gate

**Verdict: INCONCLUSIVE** — Δ +0.010, 91% CI [-0.009, +0.028] straddles −0.0001; 200 shared items (196 clusters) are too few to tell. · report **INCOMPLETE** (SPEC §8.1; missing: `margin_rationale`, `contamination`, `selfcheck_noise_floor`, `tos_versions`)

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **selfcheck-qwen-base-a** (qwen-base:qwen-base)  →  candidate **selfcheck-qwen-base-b** (qwen-base:qwen-base)
shared items: 200 · only-in-baseline 0 · only-in-candidate 0 · cache hits 0 / 0

- critical errors, baseline → candidate: polarity 1.0% → 1.0% · contraindication 0.5% → 0.5%
- open items skipped: 0 / 0 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 25 | 0.232 | 0.228 | -0.004 | 0.336 |  |
| mtcmb/TCM_ED_A | 25 | 0.880 | 0.880 | +0.000 | 1.000 |  |
| mtcmb/TCM_ED_B | 25 | 0.760 | 0.760 | +0.000 | 1.000 |  |
| mtcmb/TCM_FRD | 25 | 0.278 | 0.274 | -0.005 | 0.769 |  |
| mtcmb/TCM_LitData | 25 | 0.280 | 0.280 | +0.000 | 1.000 |  |
| mtcmb/TCM_MSDD | 25 | 0.507 | 0.500 | -0.007 | 0.711 |  |
| mtcmb/TCM_PR | 25 | 0.220 | 0.233 | +0.013 | 0.600 |  |
| mtcmb/TCM_SE_B | 25 | 0.600 | 0.680 | +0.080 | 0.157 |  |

**Where the points went** (same items both sides)

| task | baseline: fmt · trunc · loop · zero | candidate: fmt · trunc · loop · zero |
|---|---|---|
| mtcmb/TCM_Diagnosis | fmt 0 · trunc 0 · loop 0 · zero 4 | fmt 0 · trunc 0 · loop 0 · zero 4 |
| mtcmb/TCM_ED_A | fmt 0 · trunc 0 · loop 0 · zero 3 | fmt 0 · trunc 0 · loop 0 · zero 3 |
| mtcmb/TCM_ED_B | fmt 0 · trunc 0 · loop 0 · zero 6 | fmt 0 · trunc 0 · loop 0 · zero 6 |
| mtcmb/TCM_FRD | fmt 0 · trunc 0 · loop 0 · zero 2 | fmt 0 · trunc 0 · loop 0 · zero 3 |
| mtcmb/TCM_LitData | fmt 0 · trunc 0 · loop 0 · zero 16 | fmt 0 · trunc 0 · loop 0 · zero 16 |
| mtcmb/TCM_MSDD | fmt 0 · trunc 0 · loop 0 · zero 1 | fmt 0 · trunc 0 · loop 0 · zero 1 |
| mtcmb/TCM_PR | fmt 0 · trunc 2 · loop 2 · zero 5 | fmt 0 · trunc 1 · loop 1 · zero 4 |
| mtcmb/TCM_SE_B | fmt 0 · trunc 0 · loop 0 · zero 10 | fmt 0 · trunc 0 · loop 0 · zero 8 |

> **fmt** = no parseable answer after the extraction pass · **trunc** = cut off by `max_tokens` · **loop** = the scored response fell into a repetition cycle (a loop is usually also truncated — the model would still be cycling; a trunc that is not a loop is a budget effect) · **zero** = rows scoring 0. A task whose zeros are mostly loops is a generation failure, not a knowledge gap, and its Δ is not a Δ about TCM.

| **overall** | 200 | **0.470** | **0.479** | **+0.010** | | ⚠ |

- non-inferiority margin δ = 0.0001 (no rationale given: `--margin-rationale`); 91% paired interval for Δ is [-0.009, +0.028] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `straddles_margin`)
- clusters respected: ICC 0.21, design effect 1.01, effective n ≈ 198 (nominal 200, 196 clusters)
- McNemar on the 29 disagreements (16 ✓→✗, 13 ✗→✓): p = 0.7111
- proving non-inferiority at δ=0.0001 needs roughly 128729303 paired items
- **at this n, a model that is truly equal to the baseline would PASS 5% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model
- **the interval straddles −0.0001, so this run neither showed a regression nor ruled one out.** That is a blocking result, not a pass: run a larger slice (≈128729303 items) or accept the risk explicitly with `--allow-inconclusive --reason "…"`.

→ **INCONCLUSIVE**

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:47` base 0.25 → cand 0.23
- `mtcmb:TCM_Diagnosis:97` base 0.20 → cand 0.10
- `mtcmb:TCM_ED_B:1043` base 1.00 → cand 0.00
- `mtcmb:TCM_FRD:12` base 0.04 → cand 0.00
- `mtcmb:TCM_FRD:123` base 0.46 → cand 0.42
- `mtcmb:TCM_FRD:154` base 0.57 → cand 0.37
- `mtcmb:TCM_FRD:159` base 0.13 → cand 0.05
- `mtcmb:TCM_FRD:16` base 0.39 → cand 0.36
- `mtcmb:TCM_FRD:172` base 0.14 → cand 0.13
- `mtcmb:TCM_FRD:196` base 0.59 → cand 0.35
- `mtcmb:TCM_MSDD:64` base 0.50 → cand 0.33
- `mtcmb:TCM_PR:65` base 0.48 → cand 0.41
- `mtcmb:TCM_PR:76` base 0.16 → cand 0.15
- `mtcmb:TCM_PR:8` base 0.09 → cand 0.09
- `mtcmb:TCM_PR:93` base 0.15 → cand 0.00
- `mtcmb:TCM_PR:95` base 0.57 → cand 0.48
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>

---

```text
benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)
harness: tcm-eval 0.5.0.dev0 (verdict schema 1.0)
```
