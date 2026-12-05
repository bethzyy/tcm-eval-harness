# biancang-500f  ·  biancang:biancang
  
scored **500** · overall **0.452** · format failures 14.2% · critical errors 2.6% · truncated 6.2% · loops 5.8% · provider errors 0 · cache hits 500
critical: polarity 1.8% · contraindication 0.8% · items with safety warnings 1 · verdicts changed by synonym normalisation 38 (of which rest on a C-grade group: 36)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `D:\models\BianCang-Qwen2.5-7B-Instruct.Q4_K_M.gguf`, `biancang` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | fmt fail | trunc | loop | |
|---|---:|---:|:--:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.177 | 0.13–0.23 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_A | 66 | 0.924 | 0.83–0.97 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_B | 72 | 0.931 | 0.85–0.97 | 0 | 0 | 0 |  |
| mtcmb/TCM_FRD | 63 | 0.120 | 0.08–0.16 | 23 | 23 | 23 |  |
| mtcmb/TCM_LitData | 63 | 0.468 | 0.36–0.58 | 0 | 0 | 0 |  |
| mtcmb/TCM_MSDD | 62 | 0.091 | 0.04–0.14 | 48 | 1 | 1 |  |
| mtcmb/TCM_PR | 62 | 0.162 | 0.12–0.21 | 0 | 7 | 5 |  |
| mtcmb/TCM_SE_B | 50 | 0.680 | 0.54–0.79 | 0 | 0 | 0 |  |
| **overall** | 500 | **0.452** | 0.41–0.49 | 71 | 31 | 29 | |

> Read a task's mean together with its losses. **fmt fail** = no parseable answer after the extraction pass (a format problem; the knowledge may be there). **trunc** = cut off by `max_tokens` (a budget problem). **loop** = the scored response fell into a repetition cycle (the model's problem; no larger budget fixes it). A task whose zeros are mostly loops is not a knowledge gap.

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.41, design effect 1.07, so this slice of 500 items is worth about **468 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.378, after it 0.452. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.221, the same formula after alias+synonym normalisation 0.235 (gap -0.014 is spelling, not prescribing). The scored column above is normalised F1, not task2.
