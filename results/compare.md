# Regression gate

**Verdict: PASS** — Δ +0.098, 91% CI [+0.051, +0.145]; the lower bound clears −0.03 on 147 shared items (147 clusters). · report **INCOMPLETE** (SPEC §8.1; missing: `margin_rationale`, `provider_snapshot`, `rules_of_engagement`, `items_manifest_hash`, `contamination`, `selfcheck_noise_floor`, `tos_versions`)

> 本判决基于执业考试题的自动评分；不评估临床正确性、安全性、开放式回答、诊疗替代性；未经临床审核。**考题非劣 ≠ 临床安全。** 被评模型在中国不得替代医师本人提供诊疗服务、不得自动生成处方（《互联网诊疗监管细则（试行）》国卫办医发〔2022〕2 号第 13、21 条）；本门禁不评估此项。题库为公开考题，污染风险高；本工具只证明相对不退步，不证明临床正确。 / This verdict is based on automatic scoring of licensing-examination questions. It does not assess clinical correctness, safety, open-ended answers, or fitness to replace clinical care, and it has not been clinically reviewed. **Non-inferiority on exam questions is not clinical safety.** In China the evaluated model may not replace a physician or generate prescriptions automatically (Internet Diagnosis and Treatment Supervision Rules (Trial), arts. 13 and 21); this gate does not assess that. The item banks are public exam questions with a high contamination risk; this tool shows relative non-regression only, not clinical correctness.

baseline **baseline** (glm-air:glm-4.5-air)  →  candidate **candidate** (glm:glm-4.7)
shared items: 147 · only-in-baseline 3 · only-in-candidate 0 · provider errors excluded: 3 · cache hits 6 / 0

- critical errors, baseline → candidate: polarity 0.7% → 0.7% · contraindication 0.0% → 0.0%
- open items skipped: 50 / 50 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

> ⚠ baseline is a legacy run file (no `schema_version`, written before 1.0): compared as-is; re-run it to get the provenance fields
> ⚠ candidate is a legacy run file (no `schema_version`, written before 1.0): compared as-is; re-run it to get the provenance fields

> candidate error rows: 3 of 150 (2.0%; limit 2%) — by task: mtcmb/TCM_ED_A 2, mtcmb/TCM_SE_B 1
> **at the limit: one more error row would make this INCONCLUSIVE** (`candidate_error_rate`, 4/150 > 2%)
> on the baseline those 3 items scored **0.667** against **0.693** for the rest (z = 0.12; the heuristic flags z > 1.645 with a gap ≥ 0.1); a large gap means the candidate lost the hard items and the survivors are an easier slice

> for reference only: provider errors on skipped open rows, baseline 0 / candidate 4 — those items are not scored, so they take no part in the error-rate rule

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 50 | 0.418 | 0.546 | +0.129 | 0.001 | 🟢 |
| mtcmb/TCM_ED_A | 48 | 0.875 | 0.938 | +0.062 | 0.257 |  |
| mtcmb/TCM_SE_B | 49 | 0.796 | 0.898 | +0.102 | 0.059 | 🟢 |

| **overall** | 147 | **0.693** | **0.791** | **+0.098** | | 🟢 |

- non-inferiority margin δ = 0.03 (no rationale given: `--margin-rationale`); 91% paired interval for Δ is [+0.051, +0.145] (cluster-robust t, CR1 standard error, df = clusters − 1; interval cause `lower_bound_clears_margin`)
- clusters respected: ICC 0.00, design effect 1.00, effective n ≈ 147 (nominal 147, 147 clusters)
- McNemar on the 57 disagreements (14 ✓→✗, 43 ✗→✓): p = 0.0002
- proving non-inferiority at δ=0.03 needs roughly 1431 paired items
- **at this n, a model that is truly equal to the baseline would PASS 26% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model

→ **PASS**

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:155` base 0.70 → cand 0.55
- `mtcmb:TCM_Diagnosis:16` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:184` base 0.18 → cand 0.00
- `mtcmb:TCM_Diagnosis:186` base 0.53 → cand 0.25
- `mtcmb:TCM_Diagnosis:192` base 0.57 → cand 0.50
- `mtcmb:TCM_Diagnosis:195` base 0.40 → cand 0.12
- `mtcmb:TCM_Diagnosis:27` base 0.52 → cand 0.50
- `mtcmb:TCM_Diagnosis:50` base 0.60 → cand 0.50
- `mtcmb:TCM_Diagnosis:57` base 0.47 → cand 0.38
- `mtcmb:TCM_Diagnosis:60` base 0.50 → cand 0.35
- `mtcmb:TCM_Diagnosis:89` base 0.95 → cand 0.47
- `mtcmb:TCM_ED_A:1138` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:160` base 1.00 → cand 0.00
- `mtcmb:TCM_SE_B:48` base 1.00 → cand 0.00
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>

---

```text
benchmarks: MTCMB (Apache-2.0 / CC BY 4.0, doi:10.5281/zenodo.20465629); TCM-BEST4SDT (Apache-2.0 / CC BY 4.0, doi:10.6084/m9.figshare.30615956)
harness: tcm-eval 0.5.0.dev0 (verdict schema 1.0)
```
