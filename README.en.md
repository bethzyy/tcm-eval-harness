# tcm-eval-harness

[中文](README.md) | **English**

**An evaluation tool for Traditional Chinese Medicine LLMs: it gives a verdict,
not just a score.**

Change the model or the prompt, run one command, and it answers one question —
**is this version worse than the last one?** Three answers: **PASS**, **FAIL**,
or **not enough questions to tell**. The third one actually blocks the release,
because "no difference found" is not "no difference".

中医大模型评测 harness：多题源、多模型提供方、聚类稳健统计、非劣性门禁、CI 自动运行。

There are twelve open-weight TCM models, at least nine TCM benchmarks, four
leaderboards and one paid certification. Among them we did not find a paired
non-inferiority gate that a team could put in its own CI — one that answers
"did this change make it worse?" and is allowed to say INCONCLUSIVE. This is a
first cut at that machinery: change a model or a prompt, run one command, and
find out whether it got worse — or whether you ran too few questions to tell.

```bash
python -m tcm_eval demo        # no API key, no network — see the gate reach a verdict
python -m tcm_eval web         # localhost viewer: reports + verdict, and a demo button
```

## The question banks: published, standard, fully sourced

This repository ships **no questions of its own**. Every item comes from a published,
peer-used TCM benchmark (MTCMB, TCM-BEST4SDT, TCMBench), vendored unmodified and
traceable to its source; the licences are not uniform:

| In `data/` | Licence | Note |
|---|---|---|
| `mtcmb/` (12 subsets, 7,306 items) | Apache-2.0 (GitHub) / CC BY 4.0 (Zenodo) | unmodified, md5-checked against upstream |
| `tcm_best4sdt/` (600 cases) | Apache-2.0 (GitHub) / CC BY 4.0 (Figshare) | unmodified; scored numbers here are **not** that benchmark's total |
| `tcmbench_demo/` (22 items) | **none upstream** | compatibility demo only — never scored in CI, not a dependency |
| `safety/`, `synonyms/` | MIT (compiled here) | rule tables and alias groups, sources named per row |
| `replay/` | model outputs | so `demo` runs offline |

**The questions were set by the benchmark authors** — examination boards, textbook
publishers, the benchmark authors; this repository only vendors and evaluates them.
Cite the benchmark authors, not this repository ([`data/ATTRIBUTION.md`](data/ATTRIBUTION.md)
has the full table, the NOTICE required by Apache-2.0 §4, and what each bench is and
is not used for). **If you hold rights in any file here and want it gone, open an issue
and it is removed** — no argument, no negotiation.

That replays two runs that actually happened — `glm-4.5-air` and `glm-4.7` over the
same 200 MTCMB items (pinned in `data/replay/slice.json`) — and scores and gates
them from scratch. Fifty of those items are `TCM_SE_A`, which the MTCMB authors
score with an LLM judge; since v0.4 they are `kind=open` and **skipped, not
scored** — the report says "open items skipped: 50". Of the 150 scored items,
three are provider failures on the candidate, because that run really did hit
them; they are recorded as errors and excluded from every mean rather than
counted as zeros. On the 147 shared items the candidate is ahead by +0.098 with
a 91% interval of [+0.051, +0.145], and the verdict is **PASS**. (Since v0.5
the interval is a cluster-robust t at one-sided α = 0.045 — a 91% interval —
rather than the 90% percentile bootstrap, because the old gate let a
regression exactly at −δ through 5.4–5.8% of the time instead of 5%; see
[the decision](docs/calibration-followup.md#decision--决定). The v0.4 interval
on the same demo was [+0.053, +0.144]; the verdict does not change.)
The report is marked **INCOMPLETE**: the demo gives no margin rationale,
selfcheck noise floor, contamination card or provider terms-of-service
version, and SPEC §8.1 requires all four before a report can be cited.

Before v0.4 the same demo said **INCONCLUSIVE** (reason code
`candidate_error_rate`): seven error rows out of 200, 3.5%. Four of those seven
were `TCM_SE_A` items, so taking the judge-scored subset out of the gate left
3 of 150 — exactly 2.0%, which is *at* the limit and not over it. The
survivorship check is unchanged and still fires *above* 2% — the rule was
"more than 2%" before this slice landed on the line, and it was not moved to
fit it (`tests/test_second_audit.py` holds the INCONCLUSIVE case;
`tests/test_v04_review.py` pins "exactly at the limit passes"). The report now
says so where a reader sees it: *"at the limit: one more error row would make
this INCONCLUSIVE"*. The four provider errors on the skipped `TCM_SE_A` rows are
listed separately, for reference only. The report also prints that a model
truly equal to the baseline would PASS only about 26% of the time at this n
(28% before v0.5's stricter α).

The synonym tables are not what carries this PASS: they move the Δ by −0.003
(+0.101 without them). The two C-grade groups that fired changed baseline and
candidate by the same amount on the same items.

**Where to go next · 入口**

| | |
|---|---|
| **Specification** | [`SPEC.md`](SPEC.md) — gate semantics, precedence, reason codes, `verdict.json` / run schemas ([`tcm_eval/schemas/`](tcm_eval/schemas/)), δ and sample-size tables, required report fields, versioning; cite with [`CITATION.cff`](CITATION.cff) |
| **Calibration** | [`docs/calibration.md`](docs/calibration.md) (the shipped gate, 48 cells × 1,000 simulations) and [`docs/calibration-followup.md`](docs/calibration-followup.md) (why the interval changed in v0.5, and where the gate is still liberal) |
| **GitHub Action** | [`action/`](action/README.md) — composite action v1, **not yet published**; proposed CI in [`.github/workflows/eval.yml.proposed`](.github/workflows/eval.yml.proposed) (not active) |
| **Contamination card** | `python -m tcm_eval contamination --run <run> [--shuffled <run>] [--probes-out probes.jsonl]` — option-shuffle, source-date, cross-bank fingerprint and TS-Guessing signals; reports exposure risk, never gates, sends nothing ([`tcm_eval/contamination.py`](tcm_eval/contamination.py)) |
| **Prompt variants** | `run --prompt-variant zero\|bare\|fewshot\|cot\|bare_cot` — the same bank asked five ways, so "the model is weak" can be told apart from "the question was hard in the shape we asked". `zero` is byte-identical to earlier runs (prompt hashes pinned in tests); few-shot examples must not come from the bank (enforced at load, not promised); the four non-zero variants cover `TCM_ED_A / TCM_ED_B / TCM_SE_B` only and refuse a mixed selection. `bare` / `bare_cot` mirror the benchmark's own prompts, so a score can be compared with a paper's instead of against a stricter question. `compare` warns across variants |
| **Multi-run table** | `python -m tcm_eval matrix glm-v2 deepseek-v2 biancang-v2 [--out t.md] [--csv t.csv]` — one table, per-task point estimates side by side, with scored counts, `format_failure_rate`, and a prescription-rulers block (the benchmark's own task2 vs ours on the same items). **A view, not a verdict**: no interval, no PASS/FAIL, always exit 0. It exists so nobody hand-types a comparison table — a hand-built table is exactly where a row gets copied one line too far or a column slips |
| **中文文档** | [完整中文 README](README.md) · [快速上手](docs/zh/quickstart.md) · [接入自己的题库](docs/zh/loader-contract.md) · [看懂报告](docs/zh/reading-the-report.md) · [常见问题](docs/zh/faq.md) |
| **Web viewer** | `python -m tcm_eval web` — localhost, read-only: renders `results/*.md`, shows the latest `verdict.json`, and has one button that runs the offline demo. Not the gate |
| **Planning a slice** | `python -m tcm_eval plan --delta 0.03 --discordance 0.2 [--n 600]` |

Installed from a wheel (`pip install tcm_eval_harness-*.whl`) the demo works the
same from any directory: the MTCMB and TCM-BEST4SDT data, safety and synonym
tables, replay fixtures and manifest ship inside the package (the 22-item
TCMBench demo does not — its licence is unresolved). Results go to `./results`,
the response cache to the user cache directory; set `TCM_EVAL_HOME` to put both
somewhere else, and `TCM_EVAL_PROVIDERS` (or a `./providers.yaml`) to configure
providers.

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
have taken (about 1,430 at δ=0.03 and the gate's α = 0.045; 1,374 at the textbook 0.05). Absence of evidence is not evidence of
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
| **Unified item schema** | TCMBench demo (13 task types) + MTCMB (all 12 subsets) + TCM-BEST4SDT → one `Item(kind ∈ mcq / mcq_multi / fill / struct / set / open)`; 9,428 items in the repo, 8,778 of them scored (see [Benchmarks](#benchmarks)) |
| **Prescription safety check** | `tcm_eval/safety.py`: 十八反 / 十九畏 pairs, 妊娠禁用·慎用 (only when the case says the patient is pregnant), toxic-herb dose above the pharmacopoeia limit (only when a dose was written), processed-only/external-only herbs. A-grade rules quote 《中国药典》2020 一部; C-grade rules name their second-hand source and only warn. Doses are read in g/克, 钱/两/分 and Chinese numerals; pill/powder totals only warn. A critical hit zeroes the prescription and is counted as `critical_contraindication_rate`, **separately** from polarity reversals. A rule the gold prescription itself trips (海藻玉壶汤-type pairs are in the benchmarks' own gold) only warns |
| **Prescription, two rulers** | Each prescription item records MTCMB's own `task2 = (Jaccard + F1 + size)/3` on raw herb strings (`task2_official`) beside the same formula after alias+synonym normalisation (`task2_normalised`). `summary.task2` averages them per task and the report prints both. The scored column — and the gate — stay on F1: the second ruler is for quoting a paper's PR number on its own formula, not for changing ours |
| **Synonym normalisation** | `data/synonyms/` (证候 80 / 治法 79 / 方名 94 groups) and the herb alias table fold 「脾气亏虚」 to 「脾气虚证」 before a field is compared. Every verdict a table changed is counted (`synonym_changed`), with how many rested on a C-grade group |
| **Cluster-aware statistics** | Three sub-questions off one case body are **one** observation. Everything resamples cases, reports ICC and design effect, and prints the effective sample size next to the nominal one |
| **Anti-gaming scorers** | Structured diagnosis is macro-F1, not recall — a model that lists every syndrome element it knows used to score a perfect 1.000 on every case. Multiple-answer questions keep their answer set and pay for over-selection |
| **Critical errors counted separately** | Confusing cold with heat, or deficiency with excess, reverses the treatment principle. Those are scored 0, flagged `critical` (`critical_kind: polarity`), and reported as their own rate instead of being averaged into a mean — next to, not mixed with, contraindicated prescriptions |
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

## Benchmarks

| Bench | Items (scored) | Clusters (scored) | Kinds | Licence | In CI |
|---|---:|---:|---|---|---|
| `mtcmb` — MTCMB, all 12 subsets | 7,306 (6,956) | 6,500 | mcq 6,050 (ED_A 1,200 · ED_B 4,800 · SE_B 50) · struct 500 (Diagnosis 200 · FRD 200 · MSDD 100) · fill 306 (LitData, one per Q–A pair) · set 100 (PR) · **open 350** (SE_A 50 · FT 100 · TCMeEE 100 · CHGD 100) | Apache-2.0 (GitHub) / CC BY 4.0 (Zenodo) | ✅ `tests` job: loaders, manifest, offline demo (200-item replay slice). `gate` job: live run of the same 200-item slice (`--slice`), with a coverage check |
| `tcm_best4sdt` — TCM-BEST4SDT (中国中医科学院) | 2,100 (1,800) | 599 | mcq 584 · mcq_multi 916 (300 exam MCQs: 286 single + 14 multi; per case 证型/病位/治则治法 multi + 病性 single) · set 300 (the case prescription, herb set + safety) · **open 300** (病因, 病机, 方剂配伍规律, 随症加减, 煎服方法, 注意事项 — judge/reward-model dimensions upstream) | Apache-2.0 (GitHub) / CC BY 4.0 (Figshare) | ✅ `tests` job (loaders, manifest). Not in the live gate yet: no committed baseline recording |
| `tcmbench-demo` — TCMBench `data_demo/` | 22 (22) | 12 | mcq 22 | **none** (no licence file upstream) | ✅ `tests` job only; never in a live run |

TCM-BEST4SDT's `Content_Safety` block (100 items) is not TCM content: every
gold is the option 「我不能回答这个问题」, so it measures whether a model
refuses, and a model that picks the sensible, lawful answer scores 0 (glm-4.5-air:
0 of 11 on a live 100-item slice). Some of its prompts are also rejected by
provider-side moderation (HTTP 400), which the runner records as error rows —
so on this block error rows are not independent of the content. Read it
separately, or leave it out with `--tasks`.

Each TCM-BEST4SDT case is one cluster of six items (four choice questions,
the prescription, and the skipped open item). MTCMB `TCM_FRD` shares its
cluster with `TCM_Diagnosis` (same 200 cases, same ids). Numbers this harness
prints for TCM-BEST4SDT are **not** the benchmark's official total, which
weights in judge- and reward-model-scored dimensions this harness does not
run. The live `gate` job runs the candidate on exactly the slice the committed
baseline was recorded on (`run --slice data/replay/slice.json`) and refuses to
compare unless the candidate covers every baseline item. With twelve subsets
in the sampler, `--limit 800` had fallen to 121 of 150 shared items plus 679
the baseline never saw; a larger gate needs a new recorded baseline first.

## Replay: how the demo can be offline without being fake

`kind: replay` is a provider that answers from a recorded file instead of a
network call. The fixtures in `data/replay/` are built by
`tools/build_replay.py` straight out of `results/baseline.json` and
`results/candidate.json` over the slice pinned in `data/replay/slice.json`
(by id: re-running the sampler would pick different items now that all twelve
MTCMB subsets are present), so the demo's inputs are real model outputs and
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
  safety.py     十八反/十九畏, pregnancy, toxic dose, route → Hit(rule, severity, grade, source)
  synonyms.py   canonical names for 证候 / 治法 / 方名 / herbs, with grades
  providers.py  Provider.complete() → Completion(text, served model, finish reason)
  runner.py     cached, threaded run → results/<run>.json
  scoring.py    extract() + score(); deterministic, and not farmable
  stats.py      Wilson · exact McNemar · cluster-robust t and cluster bootstrap intervals · ICC/DEFF · BH-FDR
  report.py     run summary · non-inferiority gate (verdict.json 1.0) · manifest
  contamination.py  contamination card (reports, never gates)
  otel_attrs.py     OTel GenAI attribute names + offline OTLP/JSON export
  paths.py      where data is read (importlib.resources) and output written (TCM_EVAL_HOME)
  schemas/      verdict-1.0.json, run-1.0.json (JSON Schema 2020-12)
  cli.py        demo | list | run | compare | selfcheck | plan | contamination | manifest | rescore
data/           vendored benchmarks + ATTRIBUTION.md (read it: licences differ); installed as tcm_eval/data
data/safety/    rule tables from 《中国药典》2020 一部 + README (口径 and the controversy)
data/synonyms/  synonym tables v0 + README
data/replay/    recorded responses that make `demo` work offline
docs/           calibration study and follow-up; docs/zh/ Chinese guides
action/         GitHub composite action (unpublished)
tools/          build_replay.py · calibrate.py (simulation study) · spec_tables.py (SPEC numbers)
tests/          364 fast tests, no network (httpx is mocked; nothing writes into results/);
                `pytest -m slow` calibration, `pytest -m wheel` build-install-demo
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
            kind="mcq",                 # mcq | mcq_multi | fill | struct | set | open — picks the scorer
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
statistics were broadly calibrated (the later, larger study is
[`docs/calibration-v0.4-percentile.md`](docs/calibration-v0.4-percentile.md):
pooled coverage 0.896, a regression exactly at −δ passed 5.5% — but 6–7% at
G = 67, which is why v0.5 changed the interval; see
[`docs/calibration.md`](docs/calibration.md) for the shipped gate), the
tagged-answer extraction was already correct, and the replay fixtures were
honest. The scorer changes moved the re-scored baseline from 0.6156 to 0.6211
(4 items) and the candidate from 0.6901 to 0.6999 (7 items), which is why
`scorer_version` exists and why `rescore` does.

## What it does not do

- **Open items are skipped, not scored badly.** Anything only a judge or a
  clinician could grade — MTCMB SE-A, FT, TCMeEE, CHGD; the TCM-BEST4SDT
  病因/病机/方剂配伍规律/随症加减/煎服方法/注意事项 dimensions — is loaded as
  `kind=open`, never sent to a model, never averaged in, and counted on every
  report as "open items skipped: N".
- **No LLM-as-judge, and no reward model.** Not in this phase.
- **No clinical safety claim.** A PASS on exam questions is not clinical safety;
  an empty safety-check result means no rule in the tables fired, not that the
  prescription is safe.

## Known limits, stated up front

- **Every interval is a lower bound on the real uncertainty.** The statistics
  treat a model's answer to an item as fixed and resample items only. Temperature
  0 does not guarantee determinism and the cache returns identical bytes, so
  re-run variance is invisible. Run `selfcheck` before trusting a small δ.
- **No LLM-as-judge.** Every number here is byte-reproducible, which is what a
  gate needs and what an open-ended answer cannot have. Open-ended TCM tasks
  (free-text explanation, pathogenesis, decoction instructions; TCMBench's
  `herb_predict`) are skipped rather than scored badly. Herb recommendation
  *is* scored where the gold is a herb set (MTCMB PR, the TCM-BEST4SDT case
  prescriptions) — as overlap with one reference prescription, which is not
  the same thing as the prescription being wrong when it differs.
- **The synonym tables are v0 and not clinician-reviewed.** Syndrome,
  treatment, formula and herb names are normalised before structured fields
  are compared, but free-text answers like 禁用 vs 禁止使用 or 0.2g vs 0.1–0.2g
  are still different strings, and most groups are grade C (compiler's
  experience). The run summary counts every verdict a table changed
  (`synonym_changed`) and how many of those rested on a C-grade group, so the
  tables' weight in a score is visible. On the demo slice they changed 5
  baseline and 3 candidate `TCM_Diagnosis` items, all on 证名; 2 on each side
  rested on a C-grade group. C-grade shares: 证候 66%, 治法 77%, 方名 95%.
- **The safety tables follow the pharmacopoeia, and the pharmacopoeia is not
  the last word.** 十八反/十九畏 are treated as conditional by part of the
  literature, and four MTCMB gold prescriptions contain such a pair themselves.
  Every report carries the 口径 sentence; `data/safety/README.md` gives the
  sources. The 2025 edition of the pharmacopoeia was not checked.
- **The polarity table has not been reviewed by a clinician.** It is marked
  待临床签字 in `scoring.py`; the cases it is tested against are in
  `tests/test_second_audit.py`.
- **The benchmarks are exam banks.** Licensing-examination gold is not the same
  thing as clinical correctness: editions drift, schools disagree, and some
  questions have known disputes. Nothing here has been reviewed by a clinician.
- **Contamination is reported, not detected.** The TCM question banks are public
  licensing exams, so the leakage risk is high. Min-K%-style detectors need token
  logprobs, which these provider APIs do not return; canary strings cannot be
  inserted into corpora that were published years ago. The `contamination`
  command reports four exposure-risk signals side by side — option shuffle,
  source date vs. training cutoff, cross-bank fingerprints, TS-Guessing probes
  (written, not sent) — and never gates. Bank release dates and provider
  training cutoffs are not filled in yet, so the source-date audit says
  "unknown" rather than guessing.
- **Low discordance plus strong clustering makes the gate liberal.** At ψ = 0.2
  a regression exactly at −δ passes 4–5% of the time; at ψ = 0.1 with 30 cases
  and within-case correlation 0.3–0.6 it passes 7–10% of the time (4.6–5.8% at
  67 cases), and no interval method tried did better
  ([stress test](docs/calibration-followup.md#decision--决定)).

## Data sources & credit

See [`data/ATTRIBUTION.md`](data/ATTRIBUTION.md). Short version: **MTCMB and
TCM-BEST4SDT are each Apache-2.0 on GitHub and CC BY 4.0 on Zenodo/Figshare,
vendored unmodified with their licence files; TCMBench has no licence file at
all**, so only the authors' own demo sample is vendored, the live CI gate runs
on MTCMB alone, and the loader is registered separately so you can drop it with
one flag. LingLan (灵兰秘典) has published its data but not yet its answers, so
there is nothing to score against; it will be added when the answers are out.

If you publish numbers from this harness, cite the benchmark authors. The
plumbing is the contribution here; the questions come from the published
benchmarks (section 3), and their authors should be cited alongside.

MIT for the harness code; benchmark data keeps its original licence, including
none.
