# Regression gate

**Verdict: INCONCLUSIVE** — `candidate_error_rate`: candidate lost 7/200 items to provider errors (3.5% > 2%). The Δ of +0.072 below is measured on the items that survived, not on the slice that was asked; the interval alone would have said PASS.

baseline **baseline** (glm-air:glm-4.5-air)  →  candidate **candidate** (glm:glm-4.7)
shared items: 193 · only-in-baseline 7 · only-in-candidate 0 · provider errors excluded: 7 · cache hits 6 / 0

> candidate error rows: 7 of 200 (3.5%; limit 2%) — by task: mtcmb/TCM_ED_A 2, mtcmb/TCM_SE_A 4, mtcmb/TCM_SE_B 1
> on the baseline those 7 items scored **0.429** against **0.628** for the rest (z = 1.23; the heuristic flags z > 1.645 with a gap ≥ 0.1); a large gap means the candidate lost the hard items and the survivors are an easier slice

| task | n | baseline | candidate | Δ | p | |
|---|---:|---:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 50 | 0.395 | 0.531 | +0.137 | 0.001 | 🟢 |
| mtcmb/TCM_ED_A | 48 | 0.875 | 0.938 | +0.062 | 0.257 |  |
| mtcmb/TCM_SE_A | 46 | 0.446 | 0.424 | -0.022 | 0.736 |  |
| mtcmb/TCM_SE_B | 49 | 0.796 | 0.898 | +0.102 | 0.059 |  |

| **overall** | 193 | **0.628** | **0.700** | **+0.072** | | ⚠ |

- non-inferiority margin δ = 0.03; 90% paired interval for Δ is [+0.033, +0.110]
- clusters respected: ICC 0.00, design effect 1.00, effective n ≈ 193 (nominal 193, 193 clusters)
- McNemar on the 65 disagreements (17 ✓→✗, 48 ✗→✓): p = 0.0002
- proving non-inferiority at δ=0.03 needs roughly 1374 paired items
- **at this n, a model that is truly equal to the baseline would PASS 35% of the time**; the rest of the time this gate says INCONCLUSIVE, which is a statement about the slice, not the model
- the interval alone would have said **PASS**; the reason codes below override it, because the items it was computed on are not the slice that was asked

**INCONCLUSIVE — reason codes:** `candidate_error_rate`
- `candidate_error_rate`: candidate lost 7/200 items (3.5%) to provider errors, over the 2% limit — the rows that scored are not a sample of the slice that was asked
- error rows are still excluded from every mean; this verdict says the means cannot be trusted to compare, not that the candidate regressed. Re-run the errored items (the cache keeps the rest) and compare again.

→ **INCONCLUSIVE**

<details><summary>items that got worse</summary>

- `mtcmb:TCM_Diagnosis:155` base 0.70 → cand 0.55
- `mtcmb:TCM_Diagnosis:16` base 0.12 → cand 0.00
- `mtcmb:TCM_Diagnosis:184` base 0.18 → cand 0.00
- `mtcmb:TCM_Diagnosis:186` base 0.53 → cand 0.25
- `mtcmb:TCM_Diagnosis:192` base 0.33 → cand 0.25
- `mtcmb:TCM_Diagnosis:195` base 0.40 → cand 0.12
- `mtcmb:TCM_Diagnosis:27` base 0.52 → cand 0.50
- `mtcmb:TCM_Diagnosis:57` base 0.47 → cand 0.38
- `mtcmb:TCM_Diagnosis:60` base 0.50 → cand 0.35
- `mtcmb:TCM_Diagnosis:89` base 0.95 → cand 0.47
- `mtcmb:TCM_ED_A:1138` base 1.00 → cand 0.00
- `mtcmb:TCM_ED_A:160` base 1.00 → cand 0.00
- `mtcmb:TCM_SE_A:11` base 1.00 → cand 0.00
- `mtcmb:TCM_SE_A:27` base 1.00 → cand 0.00
- `mtcmb:TCM_SE_A:4` base 0.50 → cand 0.00
- `mtcmb:TCM_SE_A:41` base 0.50 → cand 0.00
- `mtcmb:TCM_SE_B:48` base 1.00 → cand 0.00
- *(gold answers and predictions redacted; pass `--show-gold` to include them)*

</details>
