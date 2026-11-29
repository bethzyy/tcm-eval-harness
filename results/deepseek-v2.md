# deepseek-v2  ·  deepseek:deepseek-chat
  
scored **200** · overall **0.653** · format failures 0.0% · critical errors 0.0% · truncated 0.0% · provider errors 0 · cache hits 0
critical: polarity 0.0% · contraindication 0.0% · items with safety warnings 0 · verdicts changed by synonym normalisation 29 (of which rest on a C-grade group: 25)
open items skipped: 0 (kind=open: not sent to the model, not scored, not in any mean); 350 more open items in the selected tasks were outside this slice
served model(s): `deepseek-flash` · scorer `0e4844f137f667e3` · forcing `all`

| task | n | score | 95% CI | |
|---|---:|---:|:--:|---|
| mtcmb/TCM_Diagnosis | 25 | 0.527 | 0.42–0.63 |  |
| mtcmb/TCM_ED_A | 25 | 0.960 | 0.80–0.99 |  |
| mtcmb/TCM_ED_B | 25 | 0.960 | 0.80–0.99 |  |
| mtcmb/TCM_FRD | 25 | 0.656 | 0.54–0.77 |  |
| mtcmb/TCM_LitData | 25 | 0.400 | 0.23–0.57 |  |
| mtcmb/TCM_MSDD | 25 | 0.577 | 0.47–0.68 |  |
| mtcmb/TCM_PR | 25 | 0.226 | 0.17–0.28 |  |
| mtcmb/TCM_SE_B | 25 | 0.920 | 0.75–0.98 |  |
| **overall** | 200 | **0.653** | 0.60–0.70 | |

> Intervals are cluster-robust at 95%: sub-questions that share one case body are one observation, not several. ICC 0.76, design effect 1.03, so this slice of 200 items is worth about **194 independent items**.
> Proving a 3-point non-regression needs roughly 1374 paired items; a 5-point one about 495.
> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README
> Before the extraction pass the score was 0.638, after it 0.653. That gap is format compliance, not knowledge.
> `mtcmb/TCM_PR` on two rulers: the benchmark's own task2 on raw herb strings 0.355, the same formula after alias+synonym normalisation 0.369 (gap -0.014 is spelling, not prescribing). The scored column above is normalised F1, not task2.
