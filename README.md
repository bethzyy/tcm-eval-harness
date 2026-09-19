# tcm-eval-harness

**Reproducible, multi-provider evaluation harness for Traditional Chinese Medicine LLM benchmarks — with a regression gate.**
**中医大模型评测 harness：多题源、多模型提供方、结果缓存、版本指纹、基线-候选回归门禁、CI 自动运行。**

Every public TCM benchmark so far is a one-off leaderboard. This project turns them into something an engineering team can live with: change a model or a prompt, run one command, and know in minutes whether it got better or worse.

```
python -m tcm_eval run     --bench all --limit 48 --provider glm-air --run-id baseline
python -m tcm_eval run     --bench all --limit 48 --provider glm     --run-id candidate
python -m tcm_eval compare baseline candidate --threshold 0.05      # exit 1 on regression
```

## What it does · 做什么

| | |
|---|---|
| **Unified item schema** 统一题源 | TCMBench (3 levels, 13 task types) + MTCMB (4 task types) → one `Item(kind ∈ mcq / fill / struct)`; 1,522 items in the repo |
| **Multi-provider** 多提供方 | OpenAI-compatible and Anthropic wire formats; GLM, Qwen (DashScope), Claude, local Ollama pre-configured in `providers.yaml`; keys from env or key files, never committed |
| **Response cache** 结果缓存 | `sha256(provider:model | temperature | max_tokens | prompt)`; re-scoring old runs after a scorer change costs zero tokens |
| **Deterministic scoring** 确定性评分 | MCQ exact letter; fill-in normalised exact/partial; structured diagnosis field-recall. No LLM-as-judge in v0.1 — every number is byte-reproducible |
| **Answer forcing** 补答 | If nothing extractable comes back (truncation, rambling), one short follow-up asks for the final line only; the row is flagged `forced` |
| **Errors ≠ regressions** 错误不计分 | Rate limits, network and auth failures are recorded as error rows with exponential backoff (Retry-After honoured) and excluded from every mean and from `compare` — an infra hiccup can never fail the gate as a "regression" |
| **Manifest & leakage check** 版本指纹 | Per-item SHA-256 in `data/manifest.json`; identical question bodies across benchmarks are reported (a model that saw one has seen the other) |
| **Regression gate** 回归门禁 | `compare` reports per-task Δ on the shared items only, lists items that flipped ✓→✗, fails when any task or overall drops more than the threshold |
| **Robustness probe** 鲁棒性 | `--shuffle-options` permutes MCQ options and remaps the gold letter (same idea as TCMBench's SDT_shuffle) |
| **CI** 持续运行 | `.github/workflows/eval.yml`: weekly + on PR; cache restored across runs; results uploaded as artifacts |

## Layout

```
tcm_eval/
  datasets.py   loaders → Item; stratified sampling; option-shuffle perturbation
  providers.py  Provider(openai | anthropic).complete(); key resolution
  runner.py     cached, threaded run → results/<run>.json
  scoring.py    extract() + score(); all deterministic
  report.py     run markdown · compare (regression) · manifest
  cli.py        list | run | compare | manifest
data/
  tcmbench_demo/   TCMBench data_demo (ECNU) — 22 items across 13 task types
  mtcmb/           MTCMB TCM_ED_A / TCM_SE_A / TCM_SE_B / TCM_Diagnosis — 1,500 items
  manifest.json
providers.yaml
results/           <run>.json (+ .md) — baseline.json is the committed reference
```

## Adding a benchmark

Write one generator that yields `Item`s and register it in `datasets.BENCHES`. That is the whole contract; scoring picks itself from `item.kind`.

## Data sources & credit

- **TCMBench** — Wenjing Yue et al., East China Normal University. https://github.com/ywjawmw/TCMBench (the repo's `data_demo` is vendored here; the full 6,482-item set is distributed by the authors).
- **MTCMB** — https://huggingface.co/datasets/Bunnybeck/MTCMB · https://github.com/Wayyuanyuan/MTCMB. Four of the twelve task files are vendored; the rest drop in unchanged.

If you use the benchmarks, cite the original papers. This harness adds no new questions — only the plumbing.

## Why this exists

Built by an AI-application engineer who spent the last year making a production voice-agent system verifiable (236 routing cases behind one regression entry point, eval console, staged rollout) and who studies TCM and taiji on the side. The TCM-LLM field has plenty of models and benchmarks; what it lacks is the boring machinery that keeps them honest. This is a first cut at that machinery.

Issues and PRs welcome — especially adapters for TCM-Eval, TCM-Ladder and institutional question banks.

MIT for the harness code; benchmark data keeps its original licences.
