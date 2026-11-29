# glm-air-500  ·  glm-air:glm-4.5-air
  
scored **500** · overall **0.581** · format failures 0.0% · critical errors 0.0% · truncated 0.0% · provider errors 0 · cache hits 257
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 1 · verdicts changed by synonym normalisation 49 (of which rest on a C-grade group: 48)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `glm-4.5-air` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.394 | 0.33–0.46 |  |
| mtcmb/TCM_ED_A | 66 | 0.894 | 0.80–0.95 |  |
| mtcmb/TCM_ED_B | 72 | 0.861 | 0.76–0.92 |  |
| mtcmb/TCM_FRD | 63 | 0.447 | 0.37–0.52 |  |
| mtcmb/TCM_LitData | 63 | 0.437 | 0.32–0.56 |  |
| mtcmb/TCM_MSDD | 62 | 0.538 | 0.47–0.60 |  |
| mtcmb/TCM_PR | 62 | 0.259 | 0.23–0.29 |  |
| mtcmb/TCM_SE_B | 50 | 0.800 | 0.67–0.89 |  |
| **overall** | 500 | **0.581** | 0.55–0.62 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.37, design effect 1.06, so this slice of 500 items is worth about **471 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.581, after it 0.581. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.343, the same formula after alias+synonym normalisation 0.361 (gap -0.018 is spelling, not prescribing). The scored column above is normalised F1, not task2.
