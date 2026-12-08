# biancang-q8-500f  ·  biancang-q8:biancang-q8
  
scored **500** · overall **0.449** · format failures 18.2% · critical errors 1.0% · truncated 7.8% · loops 4.8% · provider errors 0 · cache hits 0
critical: polarity 0.8% · contraindication 0.2% · items with safety warnings 1 · verdicts changed by synonym normalisation 49 (of which rest on a C-grade group: 45)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `biancang-q8` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | fmt fail | trunc | loop | |
|---|---:|---:|:--:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.226 | 0.17–0.28 | 1 | 0 | 0 |  |
| mtcmb/TCM_ED_A | 66 | 0.924 | 0.83–0.97 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_B | 72 | 0.931 | 0.85–0.97 | 0 | 0 | 0 |  |
| mtcmb/TCM_FRD | 63 | 0.094 | 0.05–0.14 | 31 | 14 | 14 |  |
| mtcmb/TCM_LitData | 63 | 0.421 | 0.31–0.53 | 0 | 0 | 0 |  |
| mtcmb/TCM_MSDD | 62 | 0.024 | 0.00–0.05 | 59 | 9 | 4 |  |
| mtcmb/TCM_PR | 62 | 0.184 | 0.14–0.23 | 0 | 16 | 6 |  |
| mtcmb/TCM_SE_B | 50 | 0.740 | 0.60–0.84 | 0 | 0 | 0 |  |
| **overall** | 500 | **0.449** | 0.41–0.49 | 91 | 39 | 24 | |

> Read a task's mean together with its losses. **fmt fail** = no parseable answer after the extraction pass (a format problem; the knowledge may be there). **trunc** = cut off by `max_tokens` (a budget problem). **loop** = the scored response fell into a repetition cycle (the model's problem; no larger budget fixes it). A task whose zeros are mostly loops is not a knowledge gap.

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.35, design effect 1.06, so this slice of 500 items is worth about **472 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.382, after it 0.449. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.243, the same formula after alias+synonym normalisation 0.263 (gap -0.020 is spelling, not prescribing). The scored column above is normalised F1, not task2.
