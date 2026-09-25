# Regression gate

**Verdict: PASS** — Δ +0.098, 90% CI [+0.053, +0.144]; the lower bound clears −0.03 on 147 shared items (147 clusters).

baseline **baseline** (glm-air:glm-4.5-air)  →  candidate **candidate** (glm:glm-4.7)
shared items: 147 · only-in-baseline 3 · only-in-candidate 0 · provider errors excluded: 3 · cache hits 6 / 0

- critical errors, baseline → candidate: polarity 0.7% → 0.7% · contraindication 0.0% → 0.0%
- open items skipped: 50 / 50 (not sent, not scored)
- 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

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

- non-inferiority margin δ = 0.03; 90% paired interval for Δ is [+0.053, +0.144]
- clusters respected: ICC 0.00, design effect 1.00, effective n ≈ 147 (nominal 147, 147 clusters)
- McNemar on the 57 disagreements (14 ✓→✗, 43 ✗→✓): p = 0.0002
- proving non-inferiority at δ=0.03 needs roughly 1374 paired items
- **at this n, a model that is truly equal to the baseline would PASS 28% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model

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
