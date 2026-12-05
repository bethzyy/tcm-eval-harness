# selfcheck-qwen-base-b  ·  qwen-base:qwen-base
 self-check pass B  
scored **200** · overall **0.479** · format failures 0.0% · critical errors 1.5% · truncated 0.5% · loops 0.5% · provider errors 0 · cache hits 0
critical: polarity 1.0% · contraindication 0.5% · items with safety warnings 0 · verdicts changed by synonym normalisation 22 (of which rest on a C-grade group: 22)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `qwen-base` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | fmt fail | trunc | loop | |
|---|---:|---:|:--:|---:|---:|---:|---|
| mtcmb/TCM_Diagnosis | 25 | 0.228 | 0.16–0.29 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_A | 25 | 0.880 | 0.70–0.96 | 0 | 0 | 0 |  |
| mtcmb/TCM_ED_B | 25 | 0.760 | 0.57–0.89 | 0 | 0 | 0 |  |
| mtcmb/TCM_FRD | 25 | 0.274 | 0.20–0.35 | 0 | 0 | 0 |  |
| mtcmb/TCM_LitData | 25 | 0.280 | 0.11–0.45 | 0 | 0 | 0 |  |
| mtcmb/TCM_MSDD | 25 | 0.500 | 0.41–0.59 | 0 | 0 | 0 |  |
| mtcmb/TCM_PR | 25 | 0.233 | 0.17–0.29 | 0 | 1 | 1 |  |
| mtcmb/TCM_SE_B | 25 | 0.680 | 0.48–0.83 | 0 | 0 | 0 |  |
| **overall** | 200 | **0.479** | 0.42–0.54 | 0 | 1 | 1 | |

> Read a task's mean together with its losses. **fmt fail** = no parseable answer after the extraction pass (a format problem; the knowledge may be there). **trunc** = cut off by `max_tokens` (a budget problem). **loop** = the scored response fell into a repetition cycle (the model's problem; no larger budget fixes it). A task whose zeros are mostly loops is not a knowledge gap.

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.21, design effect 1.01, so this slice of 200 items is worth about **198 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.474, after it 0.479. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.327, the same formula after alias+synonym normalisation 0.350 (gap -0.023 is spelling, not prescribing). The scored column above is normalised F1, not task2.
