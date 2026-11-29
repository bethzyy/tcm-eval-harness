# deepseek-var-zero  ·  deepseek:deepseek-chat
  
scored **300** · overall **0.927** · format failures 0.3% · critical errors 0.0% · truncated 0.3% · provider errors 0 · cache hits 113
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 0 (of which rest on a C-grade group: 0)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean)
served model(s): `deepseek-flash` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_ED_A | 109 | 0.954 | 0.90–0.98 |  |
| mtcmb/TCM_ED_B | 141 | 0.915 | 0.86–0.95 |  |
| mtcmb/TCM_SE_B | 50 | 0.900 | 0.79–0.96 |  |
| **overall** | 300 | **0.927** | 0.89–0.95 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.00, design effect 1.00, so this slice of 300 items is worth about **300 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.927, after it 0.927. That gap is format compliance, not knowledge.
