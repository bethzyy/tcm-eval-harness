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
python -m tcm_eval demo        # no API key, no network — see the gate reach a verdict
```

That replays two runs that actually happened — `glm-4.5-air` and `glm-4.7` over the
same 200 MTCMB items — and scores and gates them from scratch. Seven of the
candidate's items are provider failures, because that run really did hit seven;
they are recorded as errors and excluded from every mean rather than counted as
zeros. The verdict on this slice is **PASS**, +0.068 with a 90% interval of
[+0.029, +0.106].

With a key, the same pipeline against live models:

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
| **INCONCLUSIVE** | the interval straddles −δ, **or there were too few independent units for the interval to mean anything** |

INCONCLUSIVE **blocks**, and the report prints how many paired items it would
have taken (about 1,370 at δ=0.03). Absence of evidence is not evidence of
absence, and no build should ship on the difference. `--allow-inconclusive`
exists for when you want to take that risk on purpose, in writing.

The second half of the INCONCLUSIVE rule was added after an audit found the
first half was not enough. A percentile bootstrap over four clusters has almost
nothing to resample; when every per-cluster difference happens to be equal it
collapses to a point mass, the interval has **zero width**, and a lower bound
above −δ then reads as proof. Four items where the candidate happened to win one
came back PASS — in the same report that said the claim needed 1,374. So a
verdict now requires at least **30 independent clusters** and a non-degenerate
interval. The one exception is two runs that agree on every single item: there
the evidence is arithmetic rather than statistical — nothing moved, so nothing
regressed — and that case still passes at any size.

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

## Replay: how the demo can be offline without being fake

`kind: replay` is a provider that answers from a recorded file instead of a
network call. The fixtures in `data/replay/` are built by
`tools/build_replay.py` straight out of `results/baseline.json` and
`results/candidate.json`, so the demo's inputs are real model outputs and
everything downstream — extraction, scoring, clustering, the bootstrap, the
verdict — is computed live. The demo prints the same numbers as running
`compare` on the two committed result files, which is the check that it is a
replay and not a recording of the answer.

Two deliberate details:

- **Keyed on the prompt, not the request body.** The recorded body carries the
  live endpoint's `base_url` and `max_tokens`, neither of which means anything
  on replay. Prompts are deterministic because the loaders read committed JSON.
- **A prompt that was not recorded raises.** It does not return an empty string.
  Silently answering "" would score as a wrong answer and the demo would report
  a regression that never happened. `tests/test_replay.py` pins this, and also
  asserts that the shipped fixtures still cover the slice `demo` loads — if a
  loader change moves the slice, the tests fail rather than the demo quietly
  filling with error rows.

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
data/replay/    recorded responses that make `demo` work offline
tools/          build_replay.py — regenerate those fixtures from a recorded run
tests/          120 tests, no network
```

## Adding a benchmark

Write one generator that yields `Item`s and register it in `datasets.BENCHES`.
Set `meta["cluster_id"]` when several items share a case body. That is the whole
contract; scoring picks itself from `item.kind`.

```python
# tcm_eval/datasets.py
def load_my_bench(root: Path | None = None) -> list[Item]:
    rows = json.loads((root or DATA_DIR / "my_bench" / "items.json").read_text("utf-8"))
    out = []
    for i, r in enumerate(rows):
        out.append(Item(
            id=f"mybench:{r['task']}:{i}",
            bench="mybench", task=r["task"],
            kind="mcq",                 # mcq | mcq_multi | fill | struct — picks the scorer
            prompt=f"{MCQ_INSTRUCTION}

{r['question']}",
            options=r.get("options"),
            answer=r["answer"],
            meta={"cluster_id": r.get("case_id")},   # set when items share a case body
        ))
    return out

BENCHES["mybench"] = load_my_bench
```

Then `python -m tcm_eval manifest` to fingerprint it and check for duplicates
across benches, and `python -m tcm_eval list` to see the clusters it produced.
Getting `cluster_id` right matters more than it looks: sub-questions that share
one case body are one observation, and treating them as several is how a slice
of 48 questions starts claiming the precision of 200.

## What an audit found, and what changed

In September 2026 this was put through an adversarial read by someone told to
break it rather than admire it. Nine defects were confirmed with reproductions.
They are listed here because a harness whose selling point is honest statistics
should not be quiet about having got some of them wrong.

| | What was wrong | What it looked like |
|---|---|---|
| **Gate** | A verdict could be reached with almost no evidence | 4 items, candidate ahead on one → **PASS**, printing "needs roughly 1374" in the same report. Now requires 30 clusters and a non-degenerate interval |
| **Loader** | One multi-answer gold reclassified the rest of the file | `kind` was bound outside the row loop and rebound inside it, so after the first `"AB"` gold every later row became a structured-diagnosis item with the wrong prompt and the wrong scorer, scoring near zero, silently |
| **Per-task p-values** | Partial-credit tasks got a fabricated 0.0 or 1.0 | BH always admits 0.0 and never admits 1.0, so the multiplicity correction the README advertised was inert for every `fill` and `struct` task. They now get the bootstrap's achieved significance level |
| **Critical errors** | Compound patterns counted as polarity reversals | 阴阳两虚 → 阴虚 was scored 0 and reported `critical`. That is an incomplete answer, not a reversed treatment principle, and those patterns are common enough to move the headline rate |
| **Format failures** | A correctly tagged answer failed if `<eoa>` was missing | `【答案】: A` followed by a sentence of analysis became unparseable, because the answer pattern ran to end of string. The metric that exists to separate "won't follow format" from "doesn't know" was counting responses that did follow the format |
| **Sample-size planner** | Ignored `alpha` and `power` unless they were the defaults | A two-branch lookup mapped every non-default alpha to the same z, so 0.10 and 0.01 both returned 1745 |
| **`cluster_mean_ci(level=…)`** | Accepted a level and returned 95% regardless | Now raises; the t table behind it is 95% only |
| **Cache** | Written even under `--no-cache`, and not atomically | `selfcheck` exists to measure re-run variance with the cache off, and was poisoning it. A crash mid-write left truncated JSON that the next run recorded as a provider error, quietly shrinking the slice |

Three of the tests that should have caught these were passing vacuously — one
asserted `lo <= d <= hi`, which is true of any bootstrap centred on `d`; two
others exercised only tied pairs, where the interval is a single point. Those
were rewritten, and `tests/test_audit_regressions.py` now holds one test per
defect, each named after the property rather than the bug.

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
