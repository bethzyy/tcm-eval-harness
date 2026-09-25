# baseline  ·  glm-air:glm-4.5-air
glm-4.5-air · 200-item stratified MTCMB slice (seed 0)  
scored **150** · overall **0.693** · format failures 0.0% · critical errors 0.7% · truncated 0.0% · provider errors 0 · cache hits 6
critical: polarity 0.7% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 5 (of which rest on a C-grade group: 2)
open items skipped: 50 (kind=open: not sent to the model, not scored, not in any mean) — mtcmb/TCM_SE_A 50
served model(s): `glm-4.5-air` · scorer `cbe9ebf866c726fd` · forcing `off`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 50 | 0.418 | 0.36–0.48 |  |
| mtcmb/TCM_ED_A | 50 | 0.860 | 0.74–0.93 |  |
| mtcmb/TCM_SE_B | 50 | 0.800 | 0.67–0.89 |  |
| **overall** | 150 | **0.693** | 0.63–0.75 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 150 items is worth about **150 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
