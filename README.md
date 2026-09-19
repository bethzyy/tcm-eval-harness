# tcm-eval-harness

**A regression gate for Traditional Chinese Medicine LLM benchmarks — one that
can say "I don't know yet" and mean it.**

中医大模型评测 harness：多题源、多模型提供方、聚类稳健统计、非劣性门禁、CI 自动运行。

Every public TCM benchmark so far is a one-off leaderboard. There are twelve
open TCM models and at least six benchmarks; there is no evaluation harness that
an engineering team could actually live with. This is a first cut at that
machinery: change a model or a prompt, run one command, and find out whether it
got worse — or whether you ran too few questions to tell.

```bash
python -m tcm_eval run     --bench mtcmb --limit 800 --provider glm-air --run-id baseline
python -m tcm_eval run     --bench mtcmb --limit 800 --provider glm     --run-id candidate
python -m tcm_eval compare baseline candidate --delta 0.03
# exit 0 PASS · 1 FAIL · 2 INCONCLUSIVE
```

## The one idea

Most home-grown eval gates ask *"can we prove the candidate got worse?"* and
pass when they can't. On a 48-question slice spread over seventeen tasks the
answer is always no, so the gate passes everything. It is a decoration.

This one asks the question a release actually needs answered — **has the
candidate shown that it is not worse?** — and reports three outcomes:

| | |
|---|---|
| **PASS** | the lower bound of the paired interval is above −δ: non-inferiority shown |
| **FAIL** | the upper bound is below −δ: a regression is shown |
| **INCONCLUSIVE** | the interval straddles −δ: the slice was too small to tell |

INCONCLUSIVE **blocks**, and the report prints how many paired items it would
have taken (about 1,370 at δ=0.03). Absence of evidence is not evidence of
absence, and no build should ship on the difference. `--allow-inconclusive`
exists for when you want to take that risk on purpose, in writing.

## What else it does

| | |
|---|---|
| **Unified item schema** | TCMBench (13 task types) + MTCMB (4) → one `Item(kind ∈ mcq / mcq_multi / fill / struct)`; 1,522 items in the repo |
| **Cluster-aware statistics** | Three sub-questions off one case body are **one** observation. Everything resamples cases, reports ICC and design effect, and prints the effective sample size next to the nominal one |
| **Anti-gaming scorers** | Structured diagnosis is macro-F1, not recall — a model that lists every syndrome element it knows used to score a perfect 1.000 on every case. Multiple-answer questions keep their answer set and pay for over-selection |
| **Critical errors counted separately** | Confusing cold with heat, or deficiency with excess, reverses the treatment principle. Those are scored 0, flagged `critical`, and reported as their own rate instead of being averaged into a mean |
| **Format failure ≠ ignorance** | The report prints `format_failure_rate` beside the score, so "this model doesn't know" and "this model won't follow the answer format" stop looking the same |
| **Honest cache** | Key = sha256 of the **full request body** plus base URL. Turning `thinking` on in `providers.yaml` used to hit the cache on every item and report "no change" |
| **Drift refuses to hide** | Runs record the server-reported model id and a hash of `scoring.py`. Comparing across a moved alias or a changed scorer prints a warning instead of quietly mixing them |
| **Errors ≠ regressions** | Rate limits, timeouts and auth failures are error rows with exponential backoff, excluded from every mean and from the gate. A 429 must never read as the model getting dumber |
| **Per-task diagnostics** | Seventeen tasks tested at once produce false alarms, so per-task results are Benjamini–Hochberg corrected at q=0.10 and never decide the exit code unless you pass `--strict` |
| **Symmetric answer forcing** | `--forcing all` or nothing. v0.1 re-asked only the items a model fumbled, and forbade analysis in the follow-up — a model-dependent bias sitting under every cross-model comparison |
| **`selfcheck`** | Same model, same slice, twice, cache off. Any δ worth gating on has to be larger than a model's own noise floor, and this is how you find out what that is |
| **Manifest & leakage check** | Per-item SHA-256, cluster structure, and identical question bodies across benchmarks — a model that saw one has seen the other |
| **CI** | `.github/workflows/eval.yml`: weekly and on PR, cache restored across runs |

## Layout

```
tcm_eval/
  datasets.py   loaders → Item; clusters; stratified sampling; option-shuffle probe
  providers.py  Provider.complete() → Completion(text, served model, finish reason)
  runner.py     cached, threaded run → results/<run>.json
  scoring.py    extract() + score(); deterministic, and not farmable
  stats.py      Wilson · exact McNemar · cluster bootstrap · ICC/DEFF · BH-FDR · TOST
  report.py     run summary · non-inferiority gate · manifest
  cli.py        list | run | compare | selfcheck | manifest
data/           vendored benchmark slices + ATTRIBUTION.md (read it: licences differ)
tests/          81 tests, no network
```

## Adding a benchmark

Write one generator that yields `Item`s and register it in `datasets.BENCHES`.
Set `meta["cluster_id"]` when several items share a case body. That is the whole
contract; scoring picks itself from `item.kind`.

## Known limits, stated up front

- **Every interval is a lower bound on the real uncertainty.** The statistics
  treat a model's answer to an item as fixed and resample items only. Temperature
  0 does not guarantee determinism and the cache returns identical bytes, so
  re-run variance is invisible. Run `selfcheck` before trusting a small δ.
- **No LLM-as-judge.** Every number here is byte-reproducible, which is what a
  gate needs and what an open-ended answer cannot have. Open-ended TCM tasks
  (herb recommendation, free-text explanation) are skipped rather than scored
  badly.
- **The benchmarks are exam banks.** Licensing-examination gold is not the same
  thing as clinical correctness: editions drift, schools disagree, and some
  questions have known disputes. Nothing here has been reviewed by a clinician.
- **No contamination detection yet.** The TCM question banks are public licensing
  exams, so the leakage risk is high. Min-K%-style detectors need token
  logprobs, which these provider APIs do not return; canary strings cannot be
  inserted into corpora that were published years ago. What is implementable is
  the option-shuffle probe (already here) and a source-date audit (not yet).

## Data sources & credit

See [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md). Short version: **MTCMB is
Apache-2.0 and safe to redistribute; TCMBench has no licence file at all**, so
only the authors' own demo sample is vendored, CI runs on MTCMB alone, and the
loader is registered separately so you can drop it with one flag.

If you publish numbers from this harness, cite the benchmark authors. The
plumbing is the contribution here; the questions are theirs.

MIT for the harness code; benchmark data keeps its original licence, including
none.
