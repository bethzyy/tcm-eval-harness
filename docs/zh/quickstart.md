# 快速上手

这个工具回答一个问题：**换了模型、改了 prompt 之后，它有没有变差？**
它给三种答案：PASS（证明了没变差）、FAIL（证明了变差）、INCONCLUSIVE（题太少，说不清——默认阻断）。
判决的精确定义见仓库根目录的 [`SPEC.md`](../../SPEC.md)。

> 下面每个命令单独一行、单独复制运行即可。需要 Python 3.11 或更新版本。

## 1. 安装

目前只能从源码安装（PyPI 包尚未发布，发布计划见 `.github/workflows/eval.yml.proposed`）。进入仓库目录后：

```bash
python -m pip install -e .
```

也可以先打一个 wheel 再装（不是 editable，装好后在任何目录都能跑 demo；wheel 里带 MTCMB、TCM-BEST4SDT、
安全表、同义词表和回放数据，**不带** 22 题 TCMBench 样例，因为它的许可还没定）：

```bash
python -m pip wheel . --no-deps -w dist
```

```bash
python -m pip install dist/tcm_eval_harness-0.5.0.dev0-py3-none-any.whl
```

装好的包把结果写到当前目录的 `results/`、把缓存写到用户缓存目录；想放别处就设环境变量 `TCM_EVAL_HOME`。

## 2. 不要 key、不联网：先看一次判决

```bash
python -m tcm_eval demo
```

它回放两次真实发生过的运行（glm-4.5-air → glm-4.7，同一批 200 道 MTCMB 题），从头评分、从头判决。
你应该看到第一行：

```text
**Verdict: PASS** — Δ +0.098, 91% CI [+0.051, +0.145]; the lower bound clears −0.03 on 147 shared items (147 clusters). · report **INCOMPLETE** (SPEC §8.1; missing: `margin_rationale`, `contamination`, `selfcheck_noise_floor`, `tos_versions`)
```

200 题里 50 道是开放题（`kind=open`），**跳过不评**；150 道可评的题里，候选有 3 道是 provider 报错，
**从所有均值里剔除，不算答错**。所以真正比较的是 147 对。退出码 0 = PASS。
后半句「report INCOMPLETE」不是判决的一部分：demo 没有提供 δ 的理由、selfcheck 噪声底、污染卡和服务条款版本，
按 SPEC §8.1 这样的报告不能当证据引用。INCOMPLETE 不改判决、不改退出码。

## 3. 用你自己的 key 跑两次、比一次

key 放在环境变量里（例如智谱是 `ZHIPU_API_KEY`），`providers.yaml` 里写的是变量名，不是 key 本身。

先跑基线：

```bash
python -m tcm_eval run --bench mtcmb --limit 800 --provider glm-air --run-id baseline
```

再跑候选：

```bash
python -m tcm_eval run --bench mtcmb --limit 800 --provider glm --run-id candidate
```

然后比较：

```bash
python -m tcm_eval compare baseline candidate --delta 0.03 --out results/compare.md
```

结果写在 `results/compare.md`（给人看）和 `results/verdict.json`（给 CI 看）。

## 4. 退出码

| 退出码 | 意思 | CI 应该怎么办 |
|---:|---|---|
| 0 | PASS（或者 INCONCLUSIVE 被人签字放行） | 通过 |
| 1 | FAIL：证明了退步 | 拦下 |
| 2 | INCONCLUSIVE：说不清 | **拦下**——这不是通过 |
| 3 | 工具本身出错（文件读不了、评分器 bug） | 拦下，但这是管线坏了，不是模型退步 |

CI 里请读 `verdict.json`，不要只看退出码；并且每次运行前先删掉旧的 `verdict.json`（工具出错时不会覆盖它）。

## 5. 先量一下模型自己的噪声

同一个模型、同一批题、关掉缓存跑两次，看它自己和自己差多少：

```bash
python -m tcm_eval selfcheck --provider glm --bench mtcmb --limit 200
```

你设的 δ 必须**大于**这个噪声底，否则门禁量的是噪声（SPEC §6.2）。

## 6. 放到 GitHub Actions 里

复合 Action 已写好但**尚未发布**（`action/`）。发布后用法是三行：

```yaml
- uses: <org>/tcm-eval-action@v1
  id: gate
  with: { version: "0.4.0", baseline: results/baseline.json, candidate: results/candidate.json }
```

`steps.gate.outputs.verdict` 就是 PASS / FAIL / INCONCLUSIVE。
`compare` 本身不联网、不需要 key，所以这一步在 PR 上跑是安全的；真正调用模型的 `run` 只放在 main 分支或定时任务里。

## 下一步

- 接自己的题库：[`loader-contract.md`](loader-contract.md)
- 看懂报告：[`reading-the-report.md`](reading-the-report.md)
- 为什么老是 INCONCLUSIVE、为什么不用 LLM 打分：[`faq.md`](faq.md)
