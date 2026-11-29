# demo-candidate  ·  replay-glm:glm-4.7
replay · glm-4.7  
scored **147** · overall **0.791** · format failures 0.0% · critical errors 0.7% · truncated 0.0% · provider errors 3 · cache hits 0
critical: polarity 0.7% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 3 (of which rest on a C-grade group: 2)
open items skipped: 50 (kind=open: not sent to the model, not scored, not in any mean) — mtcmb/TCM_SE_A 50; for reference, 4 of the skipped open rows were provider errors (not part of any rate)
errors by kind: provider 3
served model(s): `glm-4.7` · scorer `0e4844f137f667e3` · forcing `off`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 50 | 0.546 | 0.48–0.61 |  |
| mtcmb/TCM_ED_A | 48 | 0.938 | 0.83–0.98 |  |
| mtcmb/TCM_SE_B | 49 | 0.898 | 0.78–0.96 |  |
| **overall** | 147 | **0.791** | 0.74–0.84 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 147 items is worth about **147 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
