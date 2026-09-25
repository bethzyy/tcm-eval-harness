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
zeros. On the 193 shared items the candidate is ahead by +0.072 with a 90%
interval of [+0.033, +0.110] — and the verdict is still **INCONCLUSIVE**, with
reason code `candidate_error_rate`: 7 of 200 is 3.5%, over the 2% limit, so the
rows that did score are not a fair sample of the slice that was asked. The
report says so, prints which tasks lost items and how the baseline scored on
them, and exits 2. That is the second audit's fix for survivorship bias (a
model that times out on its hardest items would otherwise pass on the easy
ones), and the demo is deliberately left showing it rather than tuned to
stay green.

With a key, the same pipeline against live models:

```bash
python -m tcm_eval run     --bench mtcmb --limit 800 --provider glm-air --run-id baseline
python -m tcm_eval run     --bench mtcmb --limit 800 --provider glm     --run-id candidate
python -m tcm_eval compare baseline candidate --delta 0.03
# exit 0 PASS · 1 FAIL · 2 INCONCLUSIVE · 3 the tool broke (read results/verdict.json in CI)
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
exists for when you want to take that risk on purpose, in writing: it requires
`--reason`, and the override — who, when, why — is appended to the markdown and
written to `verdict.json`, so it cannot be done quietly. Note that it overrides
*every* kind of INCONCLUSIVE: a slice too small to tell, and also a reason-coded
one where the candidate lost too many items to provider errors
(`candidate_error_rate` / `asymmetric_errors`). Those are different risks; the
override line in the report names which one was accepted. If what you actually
mean is "3% error rows is fine for us", say that with `--max-error-rate 0.05`
instead, which is a policy and not an exception.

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
| **Drift refuses to hide** | Runs record the server-reported model id and a hash of `scoring.py`. Comparing across a moved alias or a changed scorer prints a warning instead of quietly mixing them. An endpoint that reports no id gets an empty field, never the configured alias |
| **Errors ≠ regressions, but errors ≠ free** | Rate limits, timeouts and auth failures are error rows (`error_kind`), excluded from every mean. A 429 must never read as the model getting dumber — and a candidate that lost more than 2% of its items, or lost the items the baseline found hardest, gets INCONCLUSIVE rather than a pass on the survivors. Retry-After is capped at 60 s with jitter, and eight consecutive failures stop the run |
| **A bug is not a provider error** | Only `ProviderError` and httpx failures become error rows. A scorer or loader exception aborts the run, writes the partial file marked `aborted`, and exits 3 — it does not become an "infrastructure" row the gate then ignores |
| **Per-task diagnostics** | Seventeen tasks tested at once produce false alarms, so per-task results are Benjamini–Hochberg corrected at q=0.10 and never decide the exit code unless you pass `--strict` |
| **Symmetric answer forcing** | `--forcing all` or nothing. v0.1 re-asked only the items a model fumbled, and forbade analysis in the follow-up — a model-dependent bias sitting under every cross-model comparison |
| **`selfcheck`** | Same model, same slice, twice, cache off. Any δ worth gating on has to be larger than a model's own noise floor, and this is how you find out what that is |
| **Manifest & leakage check** | Per-item SHA-256, cluster structure, and identical question bodies across benchmarks — a model that saw one has seen the other |
| **CI** | `.github/workflows/eval.yml`: weekly and on PR. The cache key includes the provider config and the ISO week, a 50-item `--no-cache` probe checks the served model id each run, and the job reads `verdict.json` rather than an exit code |

## Replay: how the demo can be offline without being fake

`kind: replay` is a provider that answers from a recorded file instead of a
network call. The fixtures in `data/replay/` are built by
`tools/build_replay.py` straight out of `results/baseline.json` and
`results/candidate.json`, so the demo's inputs are real model outputs and
everything downstream — extraction, scoring, clustering, the bootstrap, the
verdict — is computed live. The demo prints the same numbers as running
`compare` on the two committed result files, which is the check that it is a
replay and not a recording of the answer. That only holds while the committed
files carry the current `scorer_version`, so whenever `scoring.py` changes they
are re-scored in place with `python -m tcm_eval rescore results/baseline.json
results/candidate.json` — the raw responses are untouched, only the derived
fields move — and `tests/test_second_audit.py` fails if the hash is stale. The
second audit's scorer fixes moved the baseline from 0.6156 to 0.6211 (4 items:
`TCM_Diagnosis:7`, `:56`, `:57`, `:147`) and the candidate from 0.6901 to
0.6999 (7 items: those four plus `:60`, `:83`, `:85`); every one of the eleven
is a parenthetical alias in the gold or a disease name that starts with a
negation particle, listed in the CHANGELOG.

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
  cli.py        demo | list | run | compare | selfcheck | manifest | rescore
data/           vendored benchmark slices + ATTRIBUTION.md (read it: licences differ)
data/replay/    recorded responses that make `demo` work offline
tools/          build_replay.py — regenerate those fixtures from a recorded run
tests/          213 tests, no network (httpx is mocked; nothing writes into results/)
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

### Second audit (2026-09-25)

A second adversarial read, this time looking for what would surface in
production rather than in a demo. Eighteen findings (B-02 … B-19 in the
auditor's numbering; B-01 was "none of the first round's fixes were committed"
and is fixed by the commit itself). Fixed in v0.3.0-dev; each has one or more
tests in `tests/test_second_audit.py`.

| | What was wrong | What it looked like |
|---|---|---|
| **Gate** (B-02) | Error rows were excluded with no limit | 600 items, 100 provider errors, PASS on the 500 survivors — and the test suite pinned that as the contract. A candidate that times out on its hardest items passes on the easy ones. Now >2% error rows (`--max-error-rate`) or errors concentrated on the baseline's hard items (a heuristic: one-sided z > 1.645 *and* a gap ≥ 0.10) → INCONCLUSIVE with a reason code, stated in a headline on the report's first line; the demo itself now shows this |
| **Runner** (B-03) | `except Exception` made every bug a "provider error" | A `TypeError` in the scorer became `{'error': True}`, the item left every mean, and the run finished green. Only `ProviderError`/httpx are error rows now, each with `error_kind`; anything else aborts with exit 3 |
| **Extraction** (B-04) | `\b([A-E])\b` cannot see a letter next to a Chinese character | 「选A」, 「答案是A。」, full-width 「Ａ」 and 「A。B 不对。」 were all format failures scored 0 — a bias against whichever model writes that way. NFKC + Latin-only lookarounds + first-sentence cut |
| **Loader** (B-05) | No validation at all | Duplicate ids folded 4 rows into 3 pairs; gold `E` on a four-option item loaded fine and could never be answered; a missing `answer` was a `KeyError` for the whole bench. `validate()`, duplicate ids raise, `manifest` fails CI on unscorable items |
| **Cache** (B-06) | Temp-file name was unique per process, not per thread | 105 of 160 concurrent writes of one prompt raised on Windows, each becoming an "error row". `mkstemp`, and identical prompts are asked once |
| **Override** (B-07) | `--allow-inconclusive` left no trace | One stderr line; the markdown pasted into the PR still said INCONCLUSIVE with nothing about who accepted the risk. Now requires `--reason`, appends `OVERRIDDEN by … at …`, writes `verdict.json` |
| **CI cache** (B-08) | Key was the manifest hash alone | `actions/cache` never re-saves a hit, so once the data stopped changing the weekly run replayed the same answers forever and never asked the model. Key adds `providers.yaml` + ISO week; a 50-item `--no-cache` probe checks the served id |
| **Exit codes** (B-09) | 1 meant FAIL *and* any crash | A corrupt result file showed on the dashboard as a detected regression. Crashes are 3, and CI reads `verdict.json` |
| **Aliases** (B-10) | Gold 「疔疮（烂疔）」 never matched 「疔疮」 | Visible in the demo output as a 0.0 field. Either name now matches; synonyms (禁用 / 禁止使用) still do not, and are counted as `near_miss_rate` |
| **Polarity** (B-11) | Single-character matching | 太阳病 vs 少阴病 was "critical" (six-channel names, not principles); 温阳 vs 清热 was not (清 was missing); 不寐 against 不寐 was a negation of itself. Token lexicon, marked 待临床签字. The review of the fix caught that the new treatment tokens (散/固/补/泻/清/温) fired inside formula names — 逍遥散 vs 固冲汤 read as a reversal — so the treatment axes now apply only to treatment/pattern fields and to free text that is not a formula name |
| **Served id** (B-12) | Filled with the configured alias when the server sent none | The drift warning could never fire on such endpoints |
| **Backoff** (B-13) | `Retry-After` honoured without limit, no failure budget | A server saying 3600 slept every worker for an hour, six times. Capped at 60 s + jitter; eight consecutive errors trip a breaker and the partial file is marked `aborted` |
| **Truncation** (B-14) | `finish_reason=length` not reported | Shrinking `max_tokens` looked like the model getting dumber. `truncated_rate`, and `compare` warns on a gap |
| **Power** (B-15) | Nothing said how often an equal model would pass | The auditor's simulation: on 200 items a truly equal model passes about 40% of the time, so INCONCLUSIVE is the norm and teams learn to override it. The report now prints that number, and a negative ICC estimate is printed instead of clipped silently |
| **Clusters** (B-16) | Only cross-bench duplicates were checked | CVR:1-x is SDT:0-x with the same text; MTCMB repeats 39 questions inside TCM_ED_A. 1,522 items are 1,469 clusters, not 1,513 |
| **Gold leak** (B-17) | "Items that got worse" carried the gold into public PR comments | Redacted by default; `--show-gold` |
| **Tests** (B-18) | Wrote into the repo's `results/` | `_test-replay.json` and `demo-*.json` in the working tree; parallel runs could delete each other's files. Every test and the demo write to a temp directory |
| **Struct JSON** (B-19) | `\{.*\}` was greedy | Two brace blocks in an untagged response spanned both and failed to parse. `raw_decode` per block |

Three things the audit found that were *not* wrong are worth stating: the
statistics are calibrated (90% intervals covered a true Δ 91–95% of the time
across 150-replicate simulations; a regression exactly at −δ passed 4%), the
tagged-answer extraction was already correct, and the replay fixtures were
honest. The scorer changes moved the re-scored baseline from 0.6156 to 0.6211
(4 items) and the candidate from 0.6901 to 0.6999 (7 items), which is why
`scorer_version` exists and why `rescore` does.

## Known limits, stated up front

- **Every interval is a lower bound on the real uncertainty.** The statistics
  treat a model's answer to an item as fixed and resample items only. Temperature
  0 does not guarantee determinism and the cache returns identical bytes, so
  re-run variance is invisible. Run `selfcheck` before trusting a small δ.
- **No LLM-as-judge.** Every number here is byte-reproducible, which is what a
  gate needs and what an open-ended answer cannot have. Open-ended TCM tasks
  (herb recommendation, free-text explanation) are skipped rather than scored
  badly.
- **Synonyms are not matched.** 禁用 and 禁止使用 are the same answer to a
  clinician and different strings to this scorer; so are 0.2g and 0.1–0.2g.
  Parenthetical aliases in the gold are handled; nothing else is. The
  `near_miss_rate` in each run summary says how often this bites: about 0.4 of
  *all* `fill` items on the demo slice, which is roughly 70% of the wrong ones
  (19 of 27 on the baseline, 20 of 26 on the candidate). That share also says
  the near-miss heuristic itself is loose. Any direction of bias between models
  is unknown until a clinician-reviewed synonym table exists.
- **The polarity table has not been reviewed by a clinician.** It is marked
  待临床签字 in `scoring.py`; the cases it is tested against are in
  `tests/test_second_audit.py`.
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
