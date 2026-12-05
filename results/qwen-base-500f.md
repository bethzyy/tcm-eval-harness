# qwen-base-500f  ·  qwen-base:qwen-base
  
scored **500** · overall **0.503** · format failures 0.2% · critical errors 1.0% · truncated 0.2% · loops 0.2% · provider errors 0 · cache hits 500
critical: polarity 0.8% · contraindication 0.2% · items with safety warnings 1 · verdicts changed by synonym normalisation 46 (of which rest on a C-grade group: 45)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `qwen-base` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | fmt fail | trunc | loop | |
|---|---:|---:|:--:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.269 | 0.22–0.32 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_A | 66 | 0.818 | 0.71–0.89 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_B | 72 | 0.792 | 0.68–0.87 | 0 | 0 | 0 |  |
| mtcmb/TCM_FRD | 63 | 0.313 | 0.25–0.38 | 0 | 0 | 0 |  |
| mtcmb/TCM_LitData | 63 | 0.397 | 0.29–0.51 | 0 | 0 | 0 |  |
| mtcmb/TCM_MSDD | 62 | 0.492 | 0.44–0.54 | 0 | 0 | 0 |  |
| mtcmb/TCM_PR | 62 | 0.221 | 0.19–0.26 | 0 | 1 | 1 |  |
| mtcmb/TCM_SE_B | 50 | 0.700 | 0.56–0.81 | 1 | 0 | 0 |  |
| **overall** | 500 | **0.503** | 0.47–0.54 | 1 | 1 | 1 | |

> Read a task's mean together with its losses. **fmt fail** = no parseable answer after the extraction pass (a format problem; the knowledge may be there). **trunc** = cut off by `max_tokens` (a budget problem). **loop** = the scored response fell into a repetition cycle (the model's problem; no larger budget fixes it). A task whose zeros are mostly loops is not a knowledge gap.

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.40, design effect 1.07, so this slice of 500 items is worth about **469 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.499, after it 0.503. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.288, the same formula after alias+synonym normalisation 0.306 (gap -0.018 is spelling, not prescribing). The scored column above is normalised F1, not task2.
