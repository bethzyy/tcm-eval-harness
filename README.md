# tcm-eval-harness

**中文** | [English](README.en.md)

**中医药大模型的评测工具：给结论，不只给分。**

换一个模型、改一段提示词，跑一条命令，它回答一个问题：**比上一版变差了吗？**
答案有三种：**过了** · **没过** · **题目太少，判不了**。第三种会真的拦住流程——
因为「没查到差别」不等于「没有差别」，不该拿这个去上线。

它**不是**排行榜，也**不**证明临床安全。考题上的非劣 ≠ 临床上的安全。

```bash
python -m tcm_eval demo        # 不需要 API key、不需要联网，直接看到一个判决
python -m tcm_eval web         # 本地只读网页：报告 + 判决 + 一个 demo 按钮
```

---

## 一、它在回答什么问题

大多数自建评测问的是「能不能证明变差了？」——证明不了就判通过。题太少、任务太散的时候，
这个问题的答案永远是「不能证明」，于是什么都能放行，检查成了摆设。

这个工具问的是另一半：**你有没有证明「不比上一版差」？** 答案有三种：

| 判决 | 含义 |
|---|---|
| **PASS** | 配对区间的下界高于 −δ：非劣性成立 |
| **FAIL** | 区间的上界低于 −δ：不劣性被证伪，确实退步了 |
| **INCONCLUSIVE** | 区间跨过 −δ，**或者独立单元太少、区间没有意义** |

`INCONCLUSIVE` **默认阻断**。报告会直接印出「要证明这个结论还差多少题」——
δ=0.03 时约需 1,430 个配对项（教科书 α=0.05 时是 1,374 个）。
「没有证据」不等于「没有差异」，不该拿两者的差别去发版。

`--allow-inconclusive` 存在，但必须写 `--reason`，且「谁、何时、为什么」会同时写进
markdown 和 `verdict.json`——放行可以，偷偷放行不行。

---

## 二、快速上手

```bash
# 离线 demo：重放两个真实发生过的 run，现场评分 + 判决
python -m tcm_eval demo

# 本地网页（只读）：results/*.md、最新 verdict.json
python -m tcm_eval web

# 接真模型：先按 providers.yaml 配 provider，key 走环境变量或 TCM_EVAL_KEYS
python -m tcm_eval run --bench mtcmb --limit 500 --provider glm-air --run-id baseline
python -m tcm_eval run --bench mtcmb --limit 500 --provider deepseek --run-id candidate

# 门禁（退出码 0 PASS / 1 FAIL / 2 INCONCLUSIVE / 3 工具自己坏了）
python -m tcm_eval compare baseline candidate --delta 0.03

# 多跑对比表（只是一张表，不是判决；永远退出 0）
python -m tcm_eval matrix baseline candidate

# 换问法：zero / bare / fewshot / cot / bare_cot
python -m tcm_eval run --bench mtcmb --tasks TCM_ED_A TCM_ED_B TCM_SE_B \
  --limit 300 --provider deepseek --prompt-variant bare --run-id ds-bare
```

先算样本量再决定跑不跑：

```bash
python -m tcm_eval plan --delta 0.03 --discordance 0.2
```

---

## 三、题库：全部来自公开发表的标准基准，有据可查

本仓库**不自己出题**。所有题目都来自公开发表、被同行使用的中医药基准（MTCMB、TCM-BEST4SDT、
TCMBench），原样收录、不做修改、逐条可追溯到来源，许可各不相同：

| `data/` 下 | 许可 | 说明 |
|---|---|---|
| `mtcmb/`（12 个子集，7,306 条） | Apache-2.0（GitHub）/ CC BY 4.0（Zenodo） | 未修改，md5 与上游逐一核对 |
| `tcm_best4sdt/`（600 例） | Apache-2.0（GitHub）/ CC BY 4.0（Figshare） | 未修改；此处分数**不是**该基准的总分 |
| `tcmbench_demo/`（22 条） | **上游无许可** | 仅作加载器兼容演示，CI 不评分，不是依赖 |
| `safety/`、`synonyms/` | MIT（本仓库整理） | 规则表与别名组，每行注明来源 |
| `replay/` | 模型输出 | 为了让 demo 能离线跑 |

**题目出自各自的基准作者**（考试机构、教材出版社、基准作者），本仓库只做收录与评测。
引用时请引基准作者，而不是本仓库。完整表格、Apache-2.0 §4 要求的 NOTICE、每个基准
「用在哪、没用在哪」都写在 [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md)。

**如果你对这里任何文件持有权利并要求删除，开个 issue 说哪个文件，下一个提交里就删掉**——
不争辩，不谈条件。每个基准的加载器都是单独注册的，删掉一个不影响其余。

---

## 四、它做了什么（挑重点）

- **统一条目模型**：TCMBench（13 类任务）+ MTCMB（12 个子集）+ TCM-BEST4SDT 统一成
  `mcq / mcq_multi / fill / struct / set / open` 六种；仓库内 9,428 条，其中 8,778 条可评分。
- **配对 + 聚类稳健统计**：同一病案下的几个子问题算**一个**观测；报告 ICC、设计效应、
  有效样本量。所有区间都重采样病例而不是题目。
- **多任务多重比较校正**：十几个任务同时测会出假警报，按 Benjamini–Hochberg（q=0.10）校正，
  且默认不决定退出码。
- **处方安全判据**：十八反 / 十九畏、妊娠禁用慎用（仅当病案写明怀孕）、毒性药超药典剂量
  （仅当写了剂量）、炮制/外用限定；A 级规则引《中国药典》2020 年版一部，C 级只警告。
- **极性反转单独计**：寒热虚实搞反 → 治法方向错，记 0 分并单独报率，不混进均分。
- **同义词归一**：证候 80 / 治法 79 / 方名 94 组，归一前先记一笔「这条改判靠哪张表、
  是不是 C 级」——别让归一的功劳藏在分数里。
- **格式失败 ≠ 不知道**：`format_failure_rate` 与分数并列印；`--forcing all` 对称地二次抽取
  （只重问答错的题会造成模型相关偏差）。
- **循环 ≠ 截断 ≠ 不知道**：逐任务印 `fmt fail / trunc / loop / zero`（`compare` 两边并排）。
  三种丢分三种补救：格式是提示词问题，截断是预算问题，复现循环是模型自己的问题——
  加预算也没用，分数照记 0，不抢救。BianCang 的方剂题 0.120 看着像"不会开方"，
  其实 32 个零分里 23 个是循环。抽取 pass 的文本指纹也进运行文档（`force_suffix_sha256`）。
- **配置差异写在报告最上面**：两边 `max_tokens` / `temperature` / `timeout` 不同时点名，
  因为那部分 Δ 测的是设置不是模型。
- **错误 ≠ 退化**：限流、超时是 error 行，不进任何均值；候选丢题超 2% 判 `INCONCLUSIVE`，
  而不是「在幸存者身上判 PASS」。
- **可追溯**：缓存键是完整请求体的 sha256；评分器哈希入结果；记录服务端自报模型名；
  每项 SHA-256 进 manifest；评分器抛异常直接 abort 并退出 3，不伪装成「基础设施错误」。
- **离线重放**：`kind: replay` 用录好的响应重跑整条链路，结果逐字节相同。
- **`matrix` 多跑对比表**：只是表，不是判决——不算区间、不给 PASS/FAIL、永远退出 0。

---

## 五、它不做什么

- **不判开放题**：只有裁判模型或临床医生能评的条目（MTCMB 的 SE-A / FT / TCMeEE / CHGD，
  TCM-BEST4SDT 的病因/病机/煎服法等维度）加载为 `kind=open`，**不送模型、不进均值**，
  每份报告都写「跳过 N 条」。
- **不用 LLM 当裁判、不用奖励模型**：这一期不做。每个数字都要能逐字节复现——
  这是门禁的前提，开放式回答给不了。
- **不下临床安全结论**：考题 PASS 不是临床安全；安全表没有报警不等于处方安全。

---

## 六、已知限制（写在明面上）

- **所有区间都是真实不确定度的下界**：温度 0 也不保证确定，缓存返回同样的字节，
  所以重跑方差是看不见的。δ 很小时先跑 `selfcheck`。
- **同义词表是 v0、未经临床审核**：证候/治法/方名三表里 C 级（整理者经验）占比 66%/77%/95%。
- **极性表未经临床签字**：代码里标着 `待临床签字`。
- **题库都是考试题**：版本会变、学派有分歧、个别题本身有争议；本仓库未经临床审核。
- **污染只报告、不检测**：中医题库是公开考题，泄漏风险高；`contamination` 命令并排给出
  四种暴露信号，**从不门禁**。
- **低分歧 + 强聚类会让门禁偏宽松**：ψ=0.2 时刚好落在 −δ 的退化有 4–5% 几率通过；
  ψ=0.1 且 30 例时是 7–10%。试过的区间方法都没修好，见
  [`docs/calibration-followup.md`](docs/calibration-followup.md)。

---

## 七、文档

| 中文 | English |
|---|---|
| [快速上手](docs/zh/quickstart.md) | [`README.en.md`](README.en.md) |
| [接入自己的题库](docs/zh/loader-contract.md) | [`SPEC.md`](SPEC.md) —— 门禁语义、reason code、文件格式 |
| [看懂报告](docs/zh/reading-the-report.md) | [`docs/calibration.md`](docs/calibration.md) —— 48 格 × 1,000 次模拟 |
| [常见问题](docs/zh/faq.md) | [`CHANGELOG.md`](CHANGELOG.md) |

---

## 八、引用与致谢

引用本仓库请用 [`CITATION.cff`](CITATION.cff)，并**同时引用你跑过的每一个基准**
（见 [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md) 的参考文献）。

这里的贡献是**管线与判据**；题目来自公开发表的基准（见第三节），引用时请同时引用基准作者。

代码 MIT。题库保留各自作者给的许可——包括没有许可。
