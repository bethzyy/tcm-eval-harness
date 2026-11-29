# deepseek-var-barecot  ·  deepseek:deepseek-chat
  
scored **300** · overall **0.917** · format failures 0.0% · critical errors 0.0% · truncated 0.0% · provider errors 0 · cache hits 0
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 0 (of which rest on a C-grade group: 0)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean)
served model(s): `deepseek-flash` · scorer `0e4844f137f667e3` · forcing `all`
prompt variant `bare_cot` — a different question shape; the scores below are **not** comparable with a `zero` run on the same bank

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_ED_A | 109 | 0.963 | 0.91–0.99 |  |
| mtcmb/TCM_ED_B | 141 | 0.908 | 0.85–0.95 |  |
| mtcmb/TCM_SE_B | 50 | 0.840 | 0.71–0.92 |  |
| **overall** | 300 | **0.917** | 0.88–0.94 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 300 items is worth about **300 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.920, after it 0.917. That gap is format compliance, not knowledge.
