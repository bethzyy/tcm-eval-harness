# 接入你自己的题库（loader 合约）

接入一个题库 = 写一个函数，把你的题目变成一串 `Item`，再登记一下名字。评分方式由每道题的 `kind` 自动决定，你不用写评分代码。

## 1. `Item` 的字段

```python
Item(id, bench, task, kind, prompt, answer, options=None, meta={})
```

| 字段 | 要求 | 为什么 |
|---|---|---|
| `id` | 全题库唯一，建议 `"<bench>:<task>:<序号>"` | 重复 id 会让两道题在比较时被折成一道；`load()` 遇到重复直接报错 |
| `bench` | 题库名，和登记名一致 | 报告、manifest、污染卡按它分组 |
| `task` | 子任务名 | 报告按任务出诊断行 |
| `kind` | 下表之一 | 决定评分器 |
| `prompt` | `"<作答指令>\n\n<题干>"` | 空行前是指令，空行后是题干；manifest 和污染检查只看题干 |
| `answer` | 金标，格式见下表 | 格式不对的题会被 `validate()` 剔除并在 manifest 里列出 |
| `options` | 选择题建议给 `{"A": "…", "B": "…"}` | 用来检查金标是否在选项里；选项重排探针和 TS-Guessing 探针都需要它 |
| `meta["cluster_id"]` | **同一病案的几道小题填同一个值** | 这是最重要的一条，见第 3 节 |

`kind` 与金标格式：

| kind | 金标 `answer` | 怎么评 |
|---|---|---|
| `mcq` | 单个字母，如 `"B"`（选项到 J 时可到 J） | 抽取到的字母对不对 |
| `mcq_multi` | 字母列表，如 `["A", "C"]` | 按集合比，多选扣分 |
| `fill` | 短文本 | 规范化后比较 |
| `struct` | 字典，如 `{"证名": "…", "治法": "…"}` | 逐字段比 |
| `set` | 药名列表 | 按集合比，并过一遍配伍禁忌表 |
| `open` | 任意 | **不发给模型、不评分**，只在报告里计数 |

作答指令建议直接用 `datasets.py` 里现成的 `MCQ_INSTRUCTION`、`MCQ_MULTI_INSTRUCTION` 等——评分器靠最后一行的 `【答案】: … <eoa>` 抽答案。

## 2. 写 loader 并登记

今天（v0.4）的做法是改 `tcm_eval/datasets.py`：

```python
def load_my_bench(root: Path | None = None) -> list[Item]:
    rows = json.loads((root or DATA_DIR / "my_bench" / "items.json").read_text("utf-8"))
    out = []
    for i, r in enumerate(rows):
        out.append(Item(
            id=f"mybench:{r['task']}:{i}",
            bench="mybench", task=r["task"], kind="mcq",
            prompt=f"{MCQ_INSTRUCTION}\n\n{r['question']}",
            options=r.get("options"), answer=r["answer"],
            meta={"cluster_id": r.get("case_id")},
        ))
    return out

BENCHES["mybench"] = load_my_bench
```

pip 安装后不方便改包内文件，可以用 `--loader 包.模块:函数`（v0.5 起）：函数不带参数、返回 `Item` 列表，模块要能被 import（放在当前目录或 `PYTHONPATH` 里）。

```bash
tcm-eval run --loader my_bank:load_my_bench --provider qwen --limit 200
```

## 3. `cluster_id`：同一病案的题算一个观察

一个病案下问三道小题，模型把病案读错了，三道一起错。这三道**不是**三个独立观察。
如果不填 `cluster_id`，统计会把 600 道题当 600 个独立样本，区间偏窄，门禁会在证据不够时说 PASS。

- 同一病案（同一段病历、同一个题干）的所有小题：填同一个 `cluster_id`，通常就是病案编号。
- 真正独立的单题：不填，默认用 `id`。
- 同一题库里题干完全相同的题，`load()` 会自动给它们同一个簇。

报告里会印 ICC、设计效应和有效样本量，你能直接看到簇结构让样本"缩水"了多少。

## 4. 检查你的 loader

```bash
python -m tcm_eval manifest
```

它给每道题算指纹，列出重复 id、金标不在选项里、跨题库重复的题；有无法评分的题时退出码为 1。

```bash
python -m tcm_eval list
```

看每个题库、每个任务的题数和 kind。

## 5. 可选：给每道题标发布日期

污染卡里的 source-date 审计会比较题目发布日期和模型训练截止日。
在 manifest 的条目或 `meta` 里提供 `source_date`（`"2025"`、`"2025-05"` 或 `"2025-05-12"`）即可；
不提供的题记为 unknown，工具不会猜。

## 6. 版权

题目的著作权属于原出题方。私有题库不要提交进公开仓库；`compare` 默认 `--redact-gold`，报告里不带金标答案。
