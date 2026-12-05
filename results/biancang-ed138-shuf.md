# biancang-ed138-shuf  ·  biancang:biancang
  
scored **138** · overall **0.920** · format failures 0.0% · critical errors 0.0% · truncated 0.0% · loops 0.0% · provider errors 0 · cache hits 1
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 0 (of which rest on a C-grade group: 0)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean)
served model(s): `D:\models\BianCang-Qwen2.5-7B-Instruct.Q4_K_M.gguf`, `biancang` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | fmt fail | trunc | loop | |
|---|---:|---:|:--:|---:|---:|---:|---|
| mtcmb/TCM_ED_A | 66 | 0.879 | 0.78–0.94 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_B | 72 | 0.958 | 0.88–0.99 | 0 | 0 | 0 |  |
| **overall** | 138 | **0.920** | 0.86–0.95 | 0 | 0 | 0 | |

> Read a task's mean together with its losses. **fmt fail** = no parseable answer after the extraction pass (a format problem; the knowledge may be there). **trunc** = cut off by `max_tokens` (a budget problem). **loop** = the scored response fell into a repetition cycle (the model's problem; no larger budget fixes it). A task whose zeros are mostly loops is not a knowledge gap.

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 138 items is worth about **138 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.920, after it 0.920. That gap is format compliance, not knowledge.
