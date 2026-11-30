# biancang-500  ·  biancang:biancang
  
scored **498** · overall **0.379** · format failures 37.4% · critical errors 0.0% · truncated 5.8% · provider errors 2 · cache hits 380
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 3 (of which rest on a C-grade group: 3)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
errors by kind: timeout 2
served model(s): `D:\models\BianCang-Qwen2.5-7B-Instruct.Q4_K_M.gguf`, `biancang` · scorer `0e4844f137f667e3` · forcing `off`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 62 | 0.000 | 0.00–0.06 |  |
| mtcmb/TCM_ED_A | 66 | 0.924 | 0.83–0.97 |  |
| mtcmb/TCM_ED_B | 72 | 0.931 | 0.85–0.97 |  |
| mtcmb/TCM_FRD | 63 | 0.000 | 0.00–0.06 |  |
| mtcmb/TCM_LitData | 63 | 0.389 | 0.29–0.49 |  |
| mtcmb/TCM_MSDD | 62 | 0.004 | 0.00–0.01 |  |
| mtcmb/TCM_PR | 60 | 0.014 | 0.00–0.03 |  |
| mtcmb/TCM_SE_B | 50 | 0.700 | 0.56–0.81 |  |
| **overall** | 498 | **0.379** | 0.34–0.42 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.61, design effect 1.10, so this slice of 498 items is worth about **451 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.135, the same formula after alias+synonym normalisation 0.137 (gap -0.001 is spelling, not prescribing). The scored column above is normalised F1, not task2.
