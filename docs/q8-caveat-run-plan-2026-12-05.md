# 扁仓 Q8_0 补测：预注册说明

**写于开跑之前（2026-12-05 22:50，Asia/Shanghai）。本文件先提交，再启动评测。**
结果出来后只在本文件末尾追加「结果」小节，上面的判定规则一个字不改；确需改动，写进修订记录，注明改了什么、为什么、什么时候。

## 0. 一句话

底座对照里扁仓（Q4_K_M）比它的底座（同为 Q4_K_M）低 0.052。两个模型都是 4 比特量化，而「同一档量化」不等于「受到同样的伤害」。
本次只换一个变量——扁仓换成 Q8_0——看这个差距还在不在。

## 1. 要回答的问题

已有结果（`results/compare-500-qwen-base-500f-vs-biancang-500f.md`，判决文件同名 `.verdict.json`）：

| | 读数 |
|---|---|
| 扁仓 Q4_K_M → 底座 Q4_K_M（baseline = 底座） | Δ −0.052，91% 区间 [−0.081, −0.022] |
| 判决 | INCONCLUSIVE（区间跨过 −0.05；δ = 0.05） |
| 逐题不一致 | 282 题：197 题对→错，85 题错→对（McNemar p < 0.0001） |
| 噪声地板 | 扁仓 Q4_K_M 0.025（200 题 × 2 遍） |
| 功效 | 要分清 −0.052 与 −0.05 约需 515 对；真正相等的模型也有约 14% 的时候得到 INCONCLUSIVE |

**问题**：这个差距，是不是 4 比特量化造成的？

## 2. 设计：只换一个变量

| 换的 | 不换的 |
|---|---|
| 扁仓权重文件：`BianCang-Qwen2.5-7B-Instruct.Q4_K_M.gguf` → `…Q8_0.gguf`（同一上游、同一量化者 mradermacher、同一仓库版本 `be1ca328…`） | 500 题（`--bench mtcmb --limit 500 --seed 0`，题单指纹 `64de6743fb8a9a511a416eb975bbc747fa956ce085650c078b677b38ee20a9a2`） |
| | 题面 `prompt-variant zero`、`forcing all`、`workers 1`、温度 0、`max_tokens 512`、超时 600 秒、不加系统提示 |
| | llama-server 参数：`-c 4096 -ngl 99 --parallel 1`（本机无独显，`-ngl 99` 不起作用，纯 CPU 推理） |
| | 同一台机器、同一个评分器（`scorer_version` 应为 `0e4844f137f667e3`，2026-12-05 22:40 核对一致） |
| | δ = 0.05 与门禁默认的区间算法（cluster-robust t，单侧 α = 0.045，即 91% 区间，`iters 20000`、`seed 0`） |

**底座不重跑。** Q8 的底座不在本次范围：底座在 CPU 上跑 500 题要十几到二十小时，且这次要回答的是「扁仓的差距在更高精度下还在不在」，参照物就是已经测过的底座读数。这带来一个已知的不对称，写在 §5。

## 3. 判定规则（开跑前写定）

### R1 主比较：扁仓 Q8 对底座 Q4

`compare qwen-base-500f biancang-q8-500f --delta 0.05`，baseline = 底座 Q4，candidate = 扁仓 Q8。

| 判决 | 条件 | 怎么说 |
|---|---|---|
| **PASS** | 区间下界 > −0.05 | 扁仓 Q8 相对底座 Q4 非劣。「扁仓低于底座」这句话对 Q8 版本不成立。Q4 下的差距**与「量化造成的」相容**，但不是证明（底座在 Q8 下的读数没测，见 §5）。论文里对照实验的每一句都要带「Q4_K_M」限定。 |
| **FAIL** | 区间上界 < −0.05 | 差距在 Q8 下仍然超过 δ。**不是量化假象**，原结论更稳。 |
| **INCONCLUSIVE** | 区间跨过 −0.05 | 原判定不变，量化仍是未解决的局限。**不因此自动加跑**；要不要再做什么，另行决定。 |

### R2 次比较：扁仓 Q8 对扁仓 Q4（只描述，不门禁）

`compare biancang-500f biancang-q8-500f`，同一批题配对。报告 Δ、91% 区间、按题型、翻转计数、fmt / trunc / loop 率。

- 用途：量化对扁仓的分数加了多少、减了多少；对「生成失败」（循环、截断）有没有影响。
- 关系：R1 的 Δ = −0.052 + R2 的 Δ（点估计，同一批题、同一底座读数，严格成立；区间不能这样加）。
- 解释约束：R2 的 Δ 是「Q8 相对 Q4 给扁仓带来的变化」，不是「扁仓与底座的差距」。

### R3 噪声：Q8 的重跑地板

`selfcheck --provider biancang-q8 --limit 200 --prompt-variant zero --forcing all`（两遍，缓存关闭）→ `results/selfcheck-biancang-q8-200.json`。

- 读法：R2 的 |Δ| 若小于这个地板，就说「量化对扁仓的分数没有可测的影响」。
- R1、R2 两份对比都通过 `--selfcheck` 带上它；报告会拒绝配置不符的地板。

### 顺序

先跑 500 题 → 再跑自检 → 最后做两份对比（对比要带 Q8 自己的地板）。中途不看分数下结论。

## 4. 完整性检查（先于任何解读）

结果文件 `results/biancang-q8-500f.json` 必须同时满足，否则不解读、先查原因：

1. `n = 500`，`errors = 0`，`items_manifest_hash = 64de6743fb8a9a511a416eb975bbc747fa956ce085650c078b677b38ee20a9a2`
2. `served_models` 含 `D:\models\BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf` 与别名 `biancang-q8`
3. `cache_hits = 0`（全新提供方名 = 全新缓存目录，干净的一遍；若因中断续跑则会 > 0，必须在结果小节写明）
4. `scorer_version = 0e4844f137f667e3`
5. `provider_snapshot`：temperature 0.0、max_tokens 512、timeout 600.0；`rules_of_engagement`：forcing `all`、system_prompt_sha256 `null`、force_suffix_sha256 `59d1af028c0815dd`
6. 模型文件：大小 8098525504 字节，sha256 `b8c7fb4098ea64dfc3ed4c37af69a2a681863efa49d755098dabdcd432f4baae`（对上游 LFS 记录）

链式脚本在这六项全过之后才做对比；任何一项不过，只记日志、停链、等人来看。

## 5. 这次补测说明不了什么

- **底座在 Q8 / f16 下没测。** R1 判 PASS 只说明「扁仓 Q8 不比底座 Q4 低超过 δ」，不说明两者在 Q8 下相等；如果底座在 Q8 下也涨，差距可能仍在。
- **f16 没测。** Q8_0 仍是第三方量化，不是原始权重。
- **每个配置只跑一遍。** R3 只给噪声地板，不给区间修正。
- **统计功效不变。** 还是 500 题，真正相等的模型也有约 14% 的时候得到 INCONCLUSIVE。
- **截断 / 循环的疑点不处理。** 扁仓 Q4 有 6.2% 的回答被截断或陷入循环（底座 0.2%），`max_tokens 512` 对两个模型一样；放宽长度是另一个实验。
- **主结果不替换。** 不论结果如何，Q4 的判决是登记在案的主结果；Q8 是稳健性检查，与主结果并列报告。

## 6. 来源链

| 环节 | 记录 |
|---|---|
| 上游权重 | `QLU-NLP/BianCang-Qwen2.5-7B-Instruct`，版本 `cd3e86142ed04a6d2d40b262e8bf36c3c3b267bc`，最后修改 2025-05-13，**未声明许可** |
| 量化版 | `mradermacher/BianCang-Qwen2.5-7B-Instruct-GGUF`，版本 `be1ca328d0da08c795ceec6791a3db9189e2defd`，最后修改 2025-04-05 |
| 文件 | `BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf`，大小 8098525504，LFS sha256 `b8c7fb40…f4baae`（Hugging Face API `tree/main`，2026-12-05 22:40 读） |
| 本地核对 | 下载日志 `results/logs/download-biancang-q8.log`；核对结果记入 `data/models/index.json` |
| 许可处理 | 上游未声明许可：只评测、只链接，不托管、不转发权重 |

上游没有更新：2026-12-05 22:30 核对，两个仓库的版本号与 `data/models/index.json`（2026-12-03 记录）一致。

## 7. 脚本与排期

- 下载：`results/logs/download-biancang-q8.ps1`，日志 `download-biancang-q8.log`（12 路分块、断点续传、下完核大小和 sha256）。线路实测合计约 2.4 MB/s，约 50 分钟。
- 运行：`tools/q8_caveat_chain.ps1`，日志 `results/logs/q8-caveat-chain.log`。脱离会话运行（WMI 创建），会话重启不影响。
- 耗时估算（CPU 推理，Q8 比 Q4 慢）：500 题约 7–9 小时，自检 400 题约 5–7 小时。估算不是承诺。

## 结果

（跑完后追加。）

## 修订记录

- 2026-12-05 v1：开跑前写定。
