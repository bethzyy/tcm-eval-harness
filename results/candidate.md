# candidate  ·  glm:glm-4.7
glm-4.7 · same slice  
scored **193** · overall **0.700** · format failures 0.0% · critical errors 0.5% · truncated 0.0% · provider errors 7 · cache hits 0
errors by kind: provider 7
served model(s): `glm-4.7` · scorer `9588e1de757d8d53` · forcing `off`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 50 | 0.531 | 0.47–0.59 |  |
| mtcmb/TCM_ED_A | 48 | 0.938 | 0.83–0.98 |  |
| mtcmb/TCM_SE_A | 46 | 0.424 | 0.28–0.57 |  |
| mtcmb/TCM_SE_B | 49 | 0.898 | 0.78–0.96 |  |
| **overall** | 193 | **0.700** | 0.64–0.76 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 193 items is worth about **193 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
