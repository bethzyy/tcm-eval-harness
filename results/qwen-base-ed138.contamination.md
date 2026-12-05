## Contamination card · 污染卡（只报告，不门禁）

> 题库为公开考题，污染风险高。以下各项是暴露风险信号，不是污染证据；不合成单一分数，不进入门禁判决。
> The item banks are public exam questions and the contamination risk is high. The signals below are exposure-risk indicators, not proof of contamination; they are not combined into one score and do not enter the verdict.

| signal | status | reading |
|---|---|---|
| option shuffle 选项重排 | reported | 138 pairs: 0.804 → 0.775, Δ -0.029, 90% CI [-0.080, +0.022]; 11 ✓→✗ / 7 ✗→✓ |
| source date 发布日 vs 训练截止 | reported | 500 items, 500 undated; `qwen-base`: cutoff unknown (500 items unknown) |
| fingerprint 跨题库指纹 | reported | `mtcmb` 9/7306 by 8-gram ≥70%, 2/3442 by 50-char (3864 too short); `tcm_best4sdt` 4/2100 by 8-gram ≥70%, 0/2008 by 50-char (92 too short); `tcmbench` 3/22 by 8-gram ≥70%, 2/18 by 50-char (4 too short) |
| TS-Guessing 遮蔽选项补全 | not_run |  |

Reading guide: a flagged signal is a reason to look, not a finding. 解读：信号亮起是「该去看看」，不是结论。
