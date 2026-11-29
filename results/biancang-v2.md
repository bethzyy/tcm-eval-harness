# biancang-v2  ·  biancang:biancang
  
scored **200** · overall **0.430** · format failures 16.0% · critical errors 1.5% · truncated 8.5% · provider errors 0 · cache hits 0
critical: polarity 0.5% · contraindication 1.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 16 (of which rest on a C-grade group: 16)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `D:\models\BianCang-Qwen2.5-7B-Instruct.Q4_K_M.gguf` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 25 | 0.177 | 0.10–0.26 |  |
| mtcmb/TCM_ED_A | 25 | 0.920 | 0.75–0.98 |  |
| mtcmb/TCM_ED_B | 25 | 0.920 | 0.75–0.98 |  |
| mtcmb/TCM_FRD | 25 | 0.103 | 0.03–0.18 |  |
| mtcmb/TCM_LitData | 25 | 0.460 | 0.25–0.67 |  |
| mtcmb/TCM_MSDD | 25 | 0.100 | 0.02–0.18 |  |
| mtcmb/TCM_PR | 25 | 0.197 | 0.11–0.28 |  |
| mtcmb/TCM_SE_B | 25 | 0.560 | 0.37–0.73 |  |
| **overall** | 200 | **0.430** | 0.37–0.49 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.80, design effect 1.03, so this slice of 200 items is worth about **194 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.346, after it 0.430. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.260, the same formula after alias+synonym normalisation 0.281 (gap -0.021 is spelling, not prescribing). The scored column above is normalised F1, not task2.
