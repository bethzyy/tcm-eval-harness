# glm-v2  ·  glm-air:glm-4.5-air
  
scored **200** · overall **0.576** · format failures 0.0% · critical errors 0.0% · truncated 0.0% · provider errors 0 · cache hits 53
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 19 (of which rest on a C-grade group: 19)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `glm-4.5-air` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 25 | 0.414 | 0.31–0.52 |  |
| mtcmb/TCM_ED_A | 25 | 0.960 | 0.80–0.99 |  |
| mtcmb/TCM_ED_B | 25 | 0.880 | 0.70–0.96 |  |
| mtcmb/TCM_FRD | 25 | 0.454 | 0.32–0.59 |  |
| mtcmb/TCM_LitData | 25 | 0.340 | 0.17–0.51 |  |
| mtcmb/TCM_MSDD | 25 | 0.573 | 0.45–0.69 |  |
| mtcmb/TCM_PR | 25 | 0.224 | 0.18–0.27 |  |
| mtcmb/TCM_SE_B | 25 | 0.760 | 0.57–0.89 |  |
| **overall** | 200 | **0.576** | 0.52–0.63 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.19, design effect 1.01, so this slice of 200 items is worth about **198 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.576, after it 0.576. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.324, the same formula after alias+synonym normalisation 0.340 (gap -0.016 is spelling, not prescribing). The scored column above is normalised F1, not task2.
