# deepseek-500  ·  deepseek:deepseek-chat
  
scored **500** · overall **0.654** · format failures 0.0% · critical errors 0.2% · truncated 0.0% · provider errors 0 · cache hits 200
critical: polarity 0.2% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 69 (of which rest on a C-grade group: 61)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `deepseek-flash` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.505 | 0.44–0.57 |  |
| mtcmb/TCM_ED_A | 66 | 0.985 | 0.92–1.00 |  |
| mtcmb/TCM_ED_B | 72 | 0.958 | 0.88–0.99 |  |
| mtcmb/TCM_FRD | 63 | 0.606 | 0.53–0.68 |  |
| mtcmb/TCM_LitData | 63 | 0.421 | 0.32–0.52 |  |
| mtcmb/TCM_MSDD | 62 | 0.582 | 0.52–0.64 |  |
| mtcmb/TCM_PR | 62 | 0.261 | 0.23–0.29 |  |
| mtcmb/TCM_SE_B | 50 | 0.900 | 0.79–0.96 |  |
| **overall** | 500 | **0.654** | 0.62–0.69 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.39, design effect 1.06, so this slice of 500 items is worth about **469 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.639, after it 0.654. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.366, the same formula after alias+synonym normalisation 0.384 (gap -0.018 is spelling, not prescribing). The scored column above is normalised F1, not task2.
