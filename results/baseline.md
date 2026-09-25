# baseline  ·  glm-air:glm-4.5-air
glm-4.5-air · 200-item stratified MTCMB slice (seed 0)  
scored **200** · overall **0.621** · format failures 0.0% · critical errors 0.5% · truncated 0.0% · provider errors 0 · cache hits 6
served model(s): `glm-4.5-air` · scorer `9588e1de757d8d53` · forcing `off`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 50 | 0.395 | 0.34–0.45 |  |
| mtcmb/TCM_ED_A | 50 | 0.860 | 0.74–0.93 |  |
| mtcmb/TCM_SE_A | 50 | 0.430 | 0.29–0.57 |  |
| mtcmb/TCM_SE_B | 50 | 0.800 | 0.67–0.89 |  |
| **overall** | 200 | **0.621** | 0.56–0.68 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 200 items is worth about **200 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
