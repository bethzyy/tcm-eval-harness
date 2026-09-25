# 怎么读报告（compare.md）

以 `python -m tcm_eval demo` 的输出为例，从上往下读。

## 1. 第一行：结论

```text
**Verdict: PASS** — Δ +0.098, 91% CI [+0.051, +0.145]; the lower bound clears −0.03 on 147 shared items (147 clusters). · report **INCOMPLETE** (SPEC §8.1; missing: `margin_rationale`, `contamination`, `selfcheck_noise_floor`, `tos_versions`)
```

- **Δ**：候选减基线的平均分差。+0.098 就是平均每题高了约 0.1 分。
- **91% CI**：Δ 的 91% 区间（单侧 α = 0.045；v0.4 是 90%，为什么改见 `docs/calibration-followup.md`）。门禁只看它和 **−δ**（这里 −0.03）的相对位置：
  - 下界在 −δ 右边 → **PASS**（证明了没变差）
  - 上界在 −δ 左边 → **FAIL**（证明了变差）
  - 区间跨过 −δ → **INCONCLUSIVE**（说不清）
- **147 shared items (147 clusters)**：实际参与比较的配对题数，以及独立簇（病案）数。簇少于 30 时不下结论。
- **report INCOMPLETE (missing: …)**：报告缺 SPEC §8.1 的必含项（δ 的理由 `--margin-rationale`、selfcheck 噪声底
  `--selfcheck`、污染卡 `--contamination`、服务条款版本等）。**不改判决、不改退出码**，只说明这份报告还不能当证据引用。
- 第一行下面紧跟一段固定的**范围声明**：考题非劣 ≠ 临床安全。每份报告都有，不能删。
- 区间的算法：v0.5 起是 91% 聚类稳健 t 区间（CR1 标准误，自由度 = 簇数 − 1），确定性、没有随机种子；
  v0.4 及以前是 90% percentile bootstrap，`--interval-method percentile --alpha 0.05` 可以复现旧结果。

结论永远在第一行，不用翻到最后找。

## 2. 分析集：哪些题进来了、哪些没进来

```text
shared items: 147 · only-in-baseline 3 · only-in-candidate 0 · provider errors excluded: 3
```

- provider 报错（限流、超时）的题从**两边**都剔除，不算答错。
- 但错太多会让判决变 INCONCLUSIVE：候选错误行超过 2%（`candidate_error_rate`），
  或者丢掉的恰好是基线上分数明显更低的难题（`asymmetric_errors`，幸存者偏差）。
- demo 里是 3/150 = 2.0%，正好在线上，所以报告提示"再多一道错就会 INCONCLUSIVE"。

## 3. 关键错误和跳过的题

- **critical errors**：寒热、虚实等方向反转（polarity）和配伍禁忌（contraindication）单独计率，不和普通答错混在一起。
- **open items skipped**：开放题不发、不评、不进均值，只计数。

## 4. 逐任务表：只是诊断

| 列 | 意思 |
|---|---|
| Δ | 这个任务上的分差 |
| p | 配对检验的 p 值（二值题用聚类 McNemar，部分给分题用 bootstrap） |
| 🟢 / 🔴 | 经 Benjamini–Hochberg（q = 0.10）多重校正后仍显著的升/降 |
| ⚠ unproven | 降了超过任务 δ，但证据不够 |

逐任务行**不决定**判决，除非你加了 `--strict`。它告诉你该去看哪里。

## 5. overall 下面那几行：最该看的数字

- **ICC / design effect / effective n**：簇结构让样本缩水多少。有效 n 远小于名义 n 时，按有效 n 理解精度。
- **McNemar**：两边答案不一致的题有多少、各往哪边。用它算你的不一致率 ψ = 不一致题数 / 配对数，下次规划样本量用。
- **needs roughly N paired items**：在这个 δ 下要证明非劣大约需要多少对题。
- **a model that is truly equal … would PASS X% of the time**：**如果候选和基线完全一样好，这个题量下门禁有多大概率说 PASS。**
  demo 是 26%——也就是说，一个完全没变的模型，这么少的题有七成多的时候会得到 INCONCLUSIVE。这是题量的问题，不是模型的问题。

## 6. 放行记录

如果有人用 `--allow-inconclusive --reason "…"` 放行了 INCONCLUSIVE，报告末尾会有：

```text
> OVERRIDDEN by <谁> at <时间>: <理由>
```

`verdict.json` 里 `verdict` 仍是 `INCONCLUSIVE`，`overridden` 是 `true`。放行只改退出码，不改结论。

## 7. 变差的题

折叠区里列出分数下降的题 id。默认**不带金标答案和模型输出**（报告会被贴进 PR 评论）；
本地排查时可以加 `--show-gold`。

## 8. 这份报告不能说明什么

PASS 的意思是"在这个 δ、这批考试题上，没有显示出变差"。它**不是**临床安全、不是可以上线、不评估开放式回答。
每份报告都会带固定范围声明（SPEC §8.2）。被评模型在中国不得替代医师、不得自动生成处方，本门禁不评估这一点。
