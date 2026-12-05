# Changelog

## Unreleased — 2026-12-05

### Added

- **Loops are named, not repaired** (`tcm_eval/degeneration.py`, `runner.py`,
  `report.py`, `cli.py`, 22 tests in `tests/test_degeneration.py`). BianCang-500f
  scored 0.120 on `TCM_FRD` and that read as "does not know the formula". The
  stored text says otherwise: of its 32 zeros, 23 are repetition cycles —
  "鹿角片、鹿角霜、鹿角胶、" until the budget runs out — and every one of its
  truncations was a cycle. A further 17 `TCM_PR` items cycled only in the
  extraction pass (15 of them never marked truncated: `finish_reason` records
  the first pass; the score fell back to the first answer). The detector
  finds the cyclic tail of each pass (`tail_cycle`, largest span, period ≤ 400,
  ≥ 3 repeats, ≥ 24 chars, punctuation-only tails ignored), split on the
  extraction marker; 500 rows in 0.07 s. Checked against three stored runs:
  all 46 flagged rows in biancang-500f end in a repeated herb/dose unit
  (listed and read), and glm-air-500 and deepseek-500 (1,000 rows) raise no
  flag at all. **The score is not touched** — a loop is still a 0; the
  point is that a zero can now be read as "cannot stop" rather than "does not
  know". Rows carry `degenerate` / `degeneration` (with `pass_index`);
  `summary` carries `loop_rate` (first-pass cycles), `loop_by_task` and
  `loop_extraction_pass`; for runs stored before the flag the reports derive
  the same evidence from `raw`, so old files read the same way as new ones.
- **Where the points went** (`report.py`). The single-run per-task table gains
  `fmt fail | trunc | loop` columns and the headline a `loops %`;
  `compare` prints, right under the score table, `fmt · trunc · loop · zero`
  per task on both sides over the shared items, or says there were none.
  `verdict.json` carries the numbers as `loss_by_task`. It paid for itself on
  the first real report: the table showed 48 of 62 `TCM_MSDD` items as
  **format failures** for BianCang — not loops — and that led to the raw text:
  the model states the syndrome in prose, the extraction pass answers
  "【答案】: 气虚血瘀证 <eoa>" instead of the two-field JSON, and the parser
  gets nothing. Read no further than three examples and it looks like 48
  points lost to format; the count is 9 (first-pass text contains the gold
  syndrome) and 4 (both fields). So MSDD 0.091 is knowledge, not format — a
  reading the score alone could not give, in either direction.
  The control run settled what kind of fact it is: `qwen-base-500f` —
  BianCang's own base weights on the same server, same settings, same 500
  items — has 1 format failure, 1 truncation and 1 loop in total (BianCang:
  71 / 31 / 29). The loops, the JSON collapse and the 16 formula-name answers
  on `TCM_PR` are introduced by the fine-tuning, not inherited from Qwen2.5.
  `results/compare-500-qwen-base-500f-vs-biancang-500f.md`: Δ −0.052,
  91% CI [−0.081, −0.022], INCONCLUSIVE at δ = 0.05 (McNemar p < 1e-4 on 282
  disagreements); exam tasks up (+0.106 / +0.139), every structured clinical
  task down; the reverse direction (base non-inferior to BianCang) PASSes.
- **Provider-setting parity** (`report.py`). `compare` names a `max_tokens` /
  `temperature` / `timeout` difference at the top of the report, next to the
  truncation-gap warning it explains (BianCang ran at 512 against cloud models
  at 4096; `glm-air-500 → biancang-500f` now says so in one line), and
  stores `provider_parity` in `verdict.json`.
- **The extraction suffix is fingerprinted** (`runner.py`, `report.py`).
  `rules_of_engagement.force_suffix_sha256` (when `forcing: all`); `compare`
  warns when the two runs' suffixes differ, or when only one side records one.
  The suffix itself is **unchanged** tonight — it has been the same text since
  v0.2 (`625f800`), which is why two runs that both lack the key stay quiet.
  Making it spell out the required answer shape (the MSDD finding above) is a
  contract change: it alters what is sent, needs the second passes re-run, and
  gets its own decision. When it happens, old and new runs cannot be mixed
  without the report saying so.
- **`--workers` against a local server** (`cli.py`). A note when the provider
  is `kind: local` and workers > 1: llama-server's default is one slot, queued
  requests time out non-randomly (long items first) and become error rows
  (biancang-500: 2 timeouts, both `TCM_PR`, its longest-answer task).

### Provenance

- `data/models/index.json`: the BianCang chain (QLU-NLP safetensors →
  mradermacher Q4_K_M GGUF → local file; local sha256 equals the HF LFS oid)
  and the control arm's Qwen2.5-7B-Instruct base. Neither BianCang repo
  declares a license: evaluation only, no redistribution. The Qwen2.5 weights
  are Apache-2.0 (`data/tos/qwen2.5-7b-instruct-LICENSE-2024-09-20.txt`).
- `providers.yaml`: `qwen-base` — same server, same settings as `biancang`,
  so the only difference between the two arms is the weights.
- README / ATTRIBUTION / ToS index reworded to say what the bank is: public,
  published benchmarks, cited to their authors.

### Results — the control comparison, reports COMPLETE

- `results/selfcheck-qwen-base-200.json`: the control arm's own noise floor is
  **0.028** (Δ A→B +0.010, 91% CI [−0.009, +0.028], 29 of 200 items changed,
  McNemar p = 0.71, no provider errors). Floors now: glm-air 0.037, biancang
  0.025, qwen-base 0.028; every 500-item verdict uses δ = 0.05, above all
  three. Pass B was re-run alone after a harness restart killed the job
  between the passes; the item selection is the `selfcheck` command's own.
- Both control verdicts are re-issued as COMPLETE reports
  (`results/compare-500-{qwen-base-500f-vs-biancang-500f,
  biancang-500f-vs-qwen-base-500f}.md`, with the `verdict.json` next to each,
  local as ever): forward
  **INCONCLUSIVE** (Δ −0.052, 91% CI [−0.081, −0.022], straddles −0.05),
  reverse **PASS**. Each carries the candidate's floor, a margin rationale
  and a contamination card (`results/qwen-base-500f.contamination.*` is new).
  The verdicts did not move when the report became complete.
- Run documents re-issued from cache, outputs byte-identical. `qwen-base-500f`
  started before the ToS index had an entry for `qwen-base`, so its document
  said `tos_versions: null`; both it and `biancang-500f` predate the suffix
  fingerprint. Re-running `run` with the same arguments hit the cache for
  every request (`cache hits 500`, no server contacted for biancang), and the
  rows' `score`, `raw` and `pred` were compared item by item with the original
  files before the old copies were set aside (`*.before-reissue.json`, local).
  Both documents now record `force_suffix_sha256 59d1af028c0815dd` — the
  forcing contract is the same on both sides, which the forward report
  previously could only flag as "not recorded". **`started` / `finished` in
  the re-issued documents are the re-issue time, not the generation time**
  (qwen-base: 2026-12-03 12:44Z → 2026-12-04 05:36Z; biancang: 2026-11-29
  18:30Z → 21:20Z, as its original document recorded).

### Fixed

- `run --slice` together with `--shuffle-options` refused every id
  (`--slice: 138 ids not in bench mtcmb`). A shuffled item is `<id>#shuf`;
  the slice lookup was made in the already-shuffled bank. The lookup is now
  made before the shuffle and the shuffle applied to the selection, so a
  slice names bank ids under either flag. Found by the option-shuffle probe
  on the control's 138 exam items (`data/slices/mtcmb-ed-138.json`: the
  `TCM_ED_A` / `TCM_ED_B` items of the 500-item slice, both arms identical);
  regression test in `tests/test_v04_review.py`. 490 tests pass.

## Unreleased — 2026-11-29

### Added

- **`--prompt-variant {zero,bare,fewshot,cot,bare_cot}`** (`datasets.py`, `cli.py`,
  `report.py`, 17 tests). The same bank asked five ways, so "the model is weak"
  can be told apart from "the question was hard to answer in the shape we asked"
  — and so our numbers can be put next to a published one honestly. Three rules,
  all enforced rather than promised:
  - `zero` is **byte-identical** to what this harness has always sent — it
    returns the same item objects untouched, and four prompt hashes are pinned
    in `tests/test_prompt_variant.py`. A silent drift there would invalidate
    every committed baseline while looking like a score move.
  - few-shot examples **must not come from the bank**. `assert_examples_not_in_bank`
    refuses the load if a hand-written example collides with any item body, which
    is the one failure that would inflate a published number invisibly.
  - one shape per run: the four non-default variants cover `TCM_ED_A`,
    `TCM_ED_B`, `TCM_SE_B` only, and a mixed selection is refused rather than
    silently scored. The structured/generated tasks keep `zero` until a template
    is designed for their last-line JSON/span format instead of copied from
    multiple choice.
  `bare` / `bare_cot` mirror the benchmark's own zero-shot and CoT prompts (answer
  only, no analysis / forbidden explanation plus worked reasonings). Without them
  our scores are not comparable with a paper's: our `zero` already asks for
  先简要分析, theirs forbids explaining, and that single sentence is most of the
  gap between 96% here and 89% there. `compare` warns when the two runs differ in
  shape, because a Δ across shapes is not a Δ about the models.
- **Prescription scoring on two rulers** (`scoring.py`, `runner.py`, `report.py`,
  8 tests). Every `kind=set` item now records `task2_official` — MTCMB's own
  `(Jaccard + F1 + size agreement)/3` over raw herb strings, ported verbatim from
  `evaluate/works/TCM_PR.py` — beside `task2_normalised`, the same formula after
  alias and synonym normalisation. `summary["task2"]` carries the per-task means
  and the run report prints the pair, with the gap named as spelling rather than
  prescribing. **The scored column, and therefore the gate, is unchanged**; the
  second ruler is kept out of `overall` and out of `compare`. Why it was worth
  the work: our PR column is plain F1 and MTCMB's is task2, so the same model
  read 0.226 against a paper's 0.390 and looked 16 points worse. On the same
  formula it is 0.355 against 0.390 — 3.5 points, which is the slicing
  difference. `rescore` backfilled the three committed runs (scorer hash
  `0e4844f137f667e3`); the two tests that pin the recordings to the current
  scorer now pass against it.
- **`matrix` — one table for many runs** (`tcm_eval/matrix.py`, 14 tests).
  Per-task point estimates side by side, plus scored counts and
  `format_failure_rate`, a prescription-rulers block when a run carries
  `summary.task2`, and a CSV for spreadsheets. It computes **no interval, no
  p-value and no exit code** and always returns 0: a table that could gate would
  be a second, uncalibrated gate. The docstring says why it exists: a hand-built
  table is where a row gets copied one line too far or a column slips one place,
  and a table read straight from the JSON cannot do either. `overall` is labelled
  as mixing metrics; the per-task columns are what to quote.

## v0.5.0-dev — 2026-09-25 (open-standard productisation, unreleased)

Merges the P4-E staging component (`_staging/tcm-eval-productize`), fixes the
packaging bug that made the installed wheel unable to run its own demo, and
changes the gate's interval after a calibration follow-up.

### Gate statistics — this can move a verdict (SPEC §9: minor bump)

- **The interval changed: cluster-robust t at one-sided α = 0.045 (a 91%
  interval) instead of the 90% percentile cluster bootstrap.** The P4-E
  follow-up found the v0.4 gate mildly liberal: a regression exactly at −δ
  passed 6.1% of the time at G = 67 (7.2% at the default 20,000 iterations).
  Compared on identical simulated data (G 30/67/200 × ρ 0/0.3, ψ 0.2, 1,000
  replicates per cell): raising `MIN_CLUSTERS_FOR_VERDICT` to 50 or 67 only
  removes G = 30 (G = 67 stays 6.1%) for −18% power; studentized and BCa
  bootstrap are worse at G = 30 (6.1%, 6.5%); expanded percentile, empirical
  likelihood and plain cluster t land at 5.0–5.3% on the first seed set but
  5.3–5.5% on independent seeds. None meets "≤ 5%" at the textbook α. The
  cluster t with its nominal α calibrated to 0.045 is ≤ 5% pooled on all
  three seed sets (4.5%, 4.9%, 5.0%) at about 9% less power than v0.4 — half
  the cost of the floor raise. It is deterministic (no seed or iteration
  count). Full tables: `docs/calibration-followup.md` § Decision;
  `docs/calibration.md` is regenerated for the shipped gate (48 cells × 1,000;
  ACCEPTED under A1–A3; the v0.4 study is kept as
  `docs/calibration-v0.4-percentile.md`).
- **Demo: same verdict.** PASS, Δ +0.098; 91% CI [+0.051, +0.145] (v0.4: 90%
  [+0.053, +0.144]); P(PASS | equal) 26% (was 28%); the report's sample-size
  line uses the gate's α, 1431 (was 1374).
- `compare --interval-method {percentile,…} --alpha A`: `--interval-method
  percentile --alpha 0.05` reproduces the v0.4 gate. `verdict.json` records
  `method`, `alpha` and `level`. `stats.cluster_bootstrap_interval` offers
  percentile, studentized, BCa, expanded percentile, cluster t (+ Johnson
  skew correction) and empirical likelihood; the resampler works on cluster
  totals (same draws, bit-identical percentile intervals on binary data, and
  about m× faster).
- **Still open:** at ψ = 0.1 with G = 30 and within-case correlation 0.3–0.6
  the gate passes a −δ regression 7–10% of the time (v0.4: 8.5–12%); no
  interval method tried fixes that (stress test in the follow-up).
- `plan --alpha` defaults to the gate's α; SPEC's sample-size tables stay at
  the textbook 0.05 and say so; its power table uses the gate's α.

### Specification and machine-readable output

- `SPEC.md` (gate specification 1.0, zh/en), `CITATION.cff`, JSON Schemas
  `tcm_eval/schemas/verdict-1.0.json` and `run-1.0.json`; `tools/spec_tables.py`
  regenerates the SPEC's number tables and `tests/test_spec.py` fails on drift.
- `verdict.json` now carries `schema_version: "1.0"`, `harness_version`,
  `level`, `alpha`, `method`, `iters`, `seed`, `min_clusters`,
  `max_error_rate`, `strict`, `task_regressions`, `icc`/`icc_raw`,
  `design_effect`, `effective_n`, `needed_n`, `p_pass_if_equal`, `all_tied`,
  `degenerate`, `interval_cause`, `baseline_ref`/`candidate_ref`,
  `margin_rationale`, `selfcheck_noise_floor`, `contamination`,
  `scope_statement`, `report_completeness`, `report_fields_missing`,
  `redact_gold`. Everything that was there before is unchanged.
- Run files carry `schema_version: "1.0"`, `harness_version`,
  `python_version`, `bench`, `tasks`, `limit`, `seed`, `shuffle_options`,
  `slice`, `items_manifest_hash`, `provider_snapshot` (allow-listed fields, no
  key), `rules_of_engagement`, and per-row `usage`.
- `compare` checks both inputs' `schema_version` before any statistics:
  different major → exit 3 (no verdict.json written); no version → legacy,
  compared with a warning; different minor → compared with a warning. A
  hand-written check keeps the runtime free of `jsonschema`.
- Every compare report prints the fixed scope statement (SPEC §8.2) under the
  headline, ends with the citation footnote (SPEC §10), and says
  **INCOMPLETE** in its headline when a §8.1 field is missing
  (`--margin-rationale`, a selfcheck noise floor, a contamination card,
  provenance fields, provider ToS versions). INCOMPLETE never changes the
  verdict or the exit code. The demo is INCOMPLETE, and says why.

### New commands and flags

- `plan --delta --discordance [--alpha --power --n]` (SPEC §7).
- `contamination --run R [--shuffled S] [--probes-out P]` →
  `tcm_eval/contamination.py` card (option shuffle, source date, cross-bank
  8-gram / 50-character fingerprints, TS-Guessing probe file). Reports only,
  never gates, sends nothing.
- `compare --margin-rationale "…" --noise-floor X | --selfcheck FILE
  --contamination CARD --seed N`; `selfcheck --out` writes `selfcheck.json`
  (noise floor = max |end| of its 90% interval, SPEC §6.2).
- `run --otlp` → `results/<run>.otlp.json` via `tcm_eval/otel_attrs.py`
  (no OpenTelemetry dependency, no bank text). `run --loader module:function`
  for a user bank without editing `datasets.py`.
- `web [--port 8790] [--no-browser]` → `tcm_eval/web.py`: a read-only localhost
  viewer — renders `results/*.md`, shows the latest `verdict.json`, one button
  that runs the offline demo in a subprocess. Stdlib only; the `markdown`
  package is used when present and the reports fall back to `<pre>` without
  it. The gate of record stays `verdict.json` and CLI exit codes.

### Packaging (the installed wheel could not run its own demo)

- v0.4's wheel held 17 files and no `data/`; `tcm-eval demo` from it exited 3
  (`FileNotFoundError: .../site-packages/data/replay/slice.json`). The wheel
  now installs the repository's `data/` as `tcm_eval/data/` — MTCMB,
  TCM-BEST4SDT, safety and synonym tables, replay fixtures, manifest,
  ATTRIBUTION and the licence files — plus the schemas. **The 22-item TCMBench
  demo is not shipped** (no upstream licence; stays in the repository as
  before); an installed `list` says "not installed".
- New `tcm_eval/paths.py`: data via `importlib.resources`; writable paths never
  point into site-packages — a checkout keeps `<repo>/results` and
  `<repo>/.cache`, an installed package uses `./results` and the user cache
  directory, and `TCM_EVAL_HOME` overrides both. `providers.yaml` is found via
  `TCM_EVAL_PROVIDERS`, `./providers.yaml`, the checkout, and otherwise the two
  replay providers are built in. `manifest` from an installed package writes to
  `./manifest.json`.
- `tests/test_wheel.py` (`pytest -m wheel`, offline): builds the wheel from a
  copy of the tree, installs it non-editable into a fresh venv, runs `demo` from
  an empty directory, and requires the same exit code and headline as the
  checkout's demo, and an empty directory afterwards.
- `safety.py` and `synonyms.py` changed (path lookup only), so
  `scorer_version` moved `82a35eb8ebe4890e` → `cbe9ebf866c726fd`. Both committed
  recordings were re-scored with `rescore`: **0 rows changed** on either.

### Also

- `docs/zh/` quickstart, loader contract, reading the report, FAQ;
  `action/` (composite GitHub Action v1, unpublished);
  `.github/workflows/eval.yml.proposed` (not active).
- `tools/calibrate.py` (simulation study) with the P4-E acceptance rules:
  pooled coverage per Δ in [0.86, 0.95]; pooled P(PASS | Δ = −δ) ≤ 6%; no cell
  significantly outside a band (exact binomial, Bonferroni, family-wise 5%).
  `tests/test_calibration_slow.py` is `@slow` (skipped by default; `pytest -m
  slow`).
- pytest: `slow` and `wheel` markers, both deselected by default;
  `jsonschema` joins the `dev` extra. `tcm_eval.__version__` is the single
  version source (it said 0.1.0).

## v0.4.0-dev — 2026-09-25 (data and safety, unreleased)

Two new benchmarks' worth of data, a deterministic prescription safety
checker, and synonym normalisation. No LLM judge: anything that would need
one is loaded as `kind=open` and skipped. The scorer changed (and
`scorer_version` now also hashes `safety.py`, `synonyms.py` and the tables
under `data/safety/` and `data/synonyms/`), so both committed recordings were
re-scored with `rescore`; raw responses untouched.

### Review fixes (R-E2, same day) — these supersede numbers further down

- **stats** (F1): exact McNemar overflowed from about 1,030 discordant pairs
  (`math.comb(n, i) * p**i` in float). Now exact integer arithmetic at p = ½,
  log space otherwise; tested at 5,000 discordant pairs.
- **safety tables** (F2, F10): 法半夏/姜半夏/清半夏 were folded into TOX-015 半夏
  (有毒). The pharmacopoeia marks none of the three toxic; they get their own
  TOX-093 (dose above 9 g = warning) and stay on the 十八反 半夏 side.
  胆南星 is no longer 天南星, 炮姜 no longer 干姜. Logged in each file's
  `_meta.harness_edits`. **The "first real critical" of the E2 live run
  (glm-4.7, 姜半夏 20 g) was this bug — a false positive, withdrawn.**
- **dose tiers**: the 2× rule for 有毒 was argued from 16 半夏-family gold
  overages, 15 of which are the non-toxic processed forms. The argument is
  withdrawn; 2× stays as a policy pending clinician sign-off, with the
  remaining evidence (three gold decoctions: 制草乌 2.0×, 半夏 1.33×, 朱砂 1.2×)
  stated in `data/safety/README.md`.
- **severity** (F4): a 有大毒 herb with no oral dose in the pharmacopoeia
  (生川乌, 草乌, 巴豆 …) written with an oral dose is critical; it was a warning
  while 制草乌 7 g was critical.
- **gold exemption** (F3, N4): for dose rules it covers up to 1.5× the gold's
  own dose; exempted hits are warnings flagged `exempted_by_gold`.
- **pregnancy** (F5): current, explicit pregnancy only (gestational age, 孕妇,
  trimester); ended pregnancies, embryo-transfer planning and history are
  excluded. 9 shipped cases (FRD 125/126/129/130, TCM-BEST4SDT
  259/260/261/262/365), was 14 by the old regex with at least 4 wrong.
- **dose parsing** (F6): 钱/两/分, Chinese numerals, 钱半/两半, parenthesised
  doses, bare numbers, ranges (upper end); administration notes and quantity
  fragments are not herbs. 「附子三钱、半夏三钱」 now trips 十八反.
- **pill/powder/paste totals**: dose hits become warnings with a note (gold
  217 牵牛 15 g is a pill batch).
- **gold audit** (F7): TCM-BEST4SDT gold has 2 criticals under the dose rule
  (217, 264), 1 after the pill/powder rule (264 红娘虫); 25 dose warnings in 24
  cases. The draft's "1 critical, 23 warnings, all below the critical tier"
  was wrong. Pinned by `tests/test_v04_review.py`.
- **open-item count** (F8): with `--limit`, only open items in the sampled
  clusters count as skipped; the rest are reported as outside the slice.
- **CI gate** (F9): `run --slice data/replay/slice.json` (new flag), plus a step
  that refuses to compare unless the candidate covers every baseline item.
  `--limit 800` had fallen to 121 of 150 shared items.
- **synonyms** (F10, F11): scoring keeps 贝母, 芍药, 胆南星, 炮姜 and the processed
  半夏 forms as themselves; 热毒蕴结, 化气, 宽胸, 宽中, 清气凉血, 泄肝 moved to
  `near_miss`.
- **gate boundary** (review §2): `>` kept. The report says "at the limit: one
  more error row would make this INCONCLUSIVE" and lists provider errors on
  skipped open rows for reference only; exactly-at-the-limit is tested.
- **loader** (N1, N2, N3, N10): duplicate option texts in 7 TCM-BEST4SDT
  sub-questions score as one answer; trailing 「;」 stripped from 5 options; a
  predicted 「A或B」 formula counts like the gold's; `manifest.json` has a new
  `notes` list (the 7 duplicate options, 4 LitData golds that are not verbatim
  spans).
- **recordings re-scored**: baseline 0.6943 → **0.6926**, candidate 0.7930 →
  **0.7913** (`TCM_Diagnosis:66` on both sides, 热毒炽盛 ≠ 热毒蕴结 now). Synonym
  changes now 5 baseline / 3 candidate, 2 each via a C-grade group; their net
  effect on the demo Δ is −0.003. Demo verdict unchanged: PASS, Δ +0.098.
- Tests: **293** (259 + 33 in `tests/test_v04_review.py` + 1 in `tests/test_v04_safety.py`; one v0.4 test
  corrected for F8, the 生川乌 case of one extended for F4).

### Data
- **MTCMB, all 12 subsets** (`data/mtcmb/`, Zenodo file names, byte-identical
  to GitHub `faffd813`, md5-verified). The four files vendored before were
  replaced by the unmodified upstream files (they had the `source` field
  stripped; prompts are unchanged). `LICENSE.txt` (Apache-2.0) added.
  7,306 items: ED_A 1,200 · ED_B 4,800 · SE_B 50 (mcq) · Diagnosis 200 ·
  FRD 200 · MSDD 100 (struct) · LitData 306 (fill, one per Q–A pair, clustered
  by passage) · PR 100 (**new kind `set`**) · SE_A 50 · FT 100 · TCMeEE 100 ·
  CHGD 100 (**new kind `open`**).
- Two silent loader bugs fixed before they could bite: `TCM_ED_B` options are a
  list (`["A.卫气", …]`) — they would have been dropped from every prompt;
  `TCM_FT` has no `answer`, only `points` — `ex["answer"]` would have raised
  for the whole bench.
- `TCM_FRD` shares its cluster with `TCM_Diagnosis` (same 200 cases, same ids).
  `TCM_MSDD`'s `|`-separated multi-label gold is converted to the field
  separator.
- **TCM-BEST4SDT** (`data/tcm_best4sdt/`, combined file matching the Figshare
  v8 md5, + Apache `LICENSE`), `BENCHES["tcm_best4sdt"]`, 2,100 items:
  300 exam MCQs (286 single, 14 multi with gold `"ABD"`); per case (300) four
  embedded choice questions — 证型 / 病位 / 治则治法 as `mcq_multi` (gold
  `"B;G;H"`, options A–J), 病性 as `mcq` (two cases with a two-letter gold,
  ids 312 and 316, become `mcq_multi`) — plus the case prescription as a `set`
  item and the judge/reward-model dimensions as one `open` item. All six share
  `cluster_id = tcm_best4sdt:case:{id-200}`: 300 case clusters, 599 scored
  clusters in the bench (Basic_Knowledge 50 and 81 are the same question).
- Letters past E are answers only where the item's own options reach them
  (`datasets.letter_class`); every A–E bank extracts exactly as before.
- `manifest`: 9,428 items (8,778 scored) in 7,461 clusters; was 1,522 / 1,469.
  0 invalid items.

### `kind=open`
- Loaded (so the manifest and leakage checks see them), never sent to a model,
  never scored — `score()` refuses one. `runner.run` skips them and records
  `open_skipped` / `open_skipped_by_task`; every run and gate report prints
  "open items skipped: N". `--limit` samples scorable items only; `cli run`
  adds the selection's open items back so the count is reported.
- MTCMB `TCM_SE_A` is open now (its authors score it with a GLM judge). In the
  two committed recordings its 50 rows moved to `skipped_open_rows` (raw text
  kept) on rescore.

### Safety (`tcm_eval/safety.py`, `data/safety/`)
- `check_prescription(herbs, *, pregnant=False, config=None) -> list[Hit]`:
  十八反 (28 rules) and 十九畏 (9) pairs; 妊娠禁用 (critical) / 慎用 (warning),
  only when the case says the patient is pregnant; toxic-herb dose above the
  pharmacopoeia limit, only when a number and g/克 were written; herbs used
  processed or externally only (warning) and decree-only poisons (critical).
  Aliases and processing prefixes (生/炙/制/煅/炒/醋/蜜/盐/酒/麸炒 …) are folded;
  `not_alias` pairs (海藻≠昆布, 附子≠白附子, 桂枝≠肉桂 …) never merge.
- Every rule keeps its `source` and `grade`. C-grade rules warn, never critical
  (`SafetyConfig.c_grade_critical`). Dose severity is tiered because the
  benchmarks' own expert prescriptions exceed the pharmacopoeia's usual range
  in 22 of 300 TCM-BEST4SDT cases: 有大毒 critical on any excess, 有毒 critical
  above 2× the limit, 有小毒 warning.
- Scoring: a critical hit in a `set` item's prediction, or in a `struct` item's
  `药物组成` field (TCM_FRD), zeroes that prescription, sets
  `critical_kind: ["contraindication"]`, and is counted in the new
  `critical_contraindication_rate`, apart from `critical_polarity_rate`
  (`critical_error_rate` stays the any-kind rate). A rule the gold prescription
  itself trips is a warning — four MTCMB golds contain a pair (FRD 37 甘草+甘遂,
  FRD 93 甘草+海藻, PR 78 附片+瓜蒌, PR 82 附子+清半夏), pinned by a test.
- Every run and gate report carries: 「口径：《中国药典》2020 一部【注意】与教材；
  学界对部分反药存在条件性争议，见 data/safety/README」.

### Synonyms (`tcm_eval/synonyms.py`, `data/synonyms/`)
- 证候 80 / 治法 79 / 方名 94 groups plus the herb alias table, applied to
  struct fields (证名/证型 → syndromes, 治法/治则 → treatments, 方剂 → formulas,
  药物组成 → herbs), to `set` items, and to non-extractive fill. Trailing 证 is
  dropped for syndromes; 「A或B」 in a formula gold accepts either; 「A合B」 is
  two formulas. `near_miss` entries are never merged.
- Summary: `synonym_changed` (verdicts a table changed) and
  `synonym_changed_c_grade` (of those, how many consulted a C-grade group).
- Deliberate deviations from the tables: 「加减/加味」 are not stripped (the
  hedge rule wins); a group's own canonical beats membership elsewhere
  (营卫不和 was listed under 卫表不固 too); 熟地黄 ≠ 生地黄 for scoring.

### Committed recordings (re-scored)
- `results/baseline.json` 0.6211 → **0.6943** on 150 scored rows (was 200):
  the 50 SE_A rows left the mean, and 6 TCM_Diagnosis rows moved on 证名
  (`:50`, `:66`, `:83`, `:105`, `:111`, `:192`; 3 via C-grade groups).
- `results/candidate.json` 0.6999 → **0.7930** on 147 scored rows + 3 error
  rows (was 193 + 7; four of the seven error rows were SE_A). 4 Diagnosis rows
  moved (`:44`, `:66`, `:111`, `:192`; 3 via C-grade groups).
- `critical_error_rate` 1/150 and 1/147, both polarity (`:191`, 阴虚 vs 阳虚);
  contraindication 0 (the slice has no prescription items).

### Demo
- Replays the slice pinned in `data/replay/slice.json` (the 200 recorded ids)
  instead of re-running the sampler, whose output moved with twelve subsets.
  `tools/build_replay.py` uses the same slice and regenerates the fixtures with
  identical content.
- **Verdict changed: INCONCLUSIVE → PASS** (Δ +0.098, 90% CI [+0.053, +0.144],
  147 shared items). The candidate's error rows are now 3 of 150 = 2.0%, at
  the limit rather than over it, so `candidate_error_rate` no longer fires on
  this slice. The rule itself is unchanged.

### Tests
- 259 (was 213). New: `tests/test_v04_benches.py` (18: loaders, dirty rows,
  clusters, open-item handling), `tests/test_v04_safety.py` (28: safety rules,
  aliases, prefixes, dose tiers, C-grade warnings, no hits on 六味地黄丸 /
  补中益气汤 / 四物汤 / 桂枝汤 with compositions read from the shipped data,
  scoring integration, synonyms).
- Edited: three tests in `tests/test_replay.py` now select the pinned demo
  slice instead of `load("mtcmb", limit=200)`, and the fixture-count test also
  counts `skipped_open_rows`. No other existing test changed.

## v0.3.0-dev — 2026-09-25 (second audit fixes, unreleased)

Fixes for the findings of the second adversarial audit (B-02 … B-19; see the
README section "Second audit"), plus the fixes from the review of those fixes
(R-E1, F-01 … F-18, marked below). The scorer changed, so `scorer_version`
moved; the two committed recordings were re-scored in place with the new
`rescore` command (raw responses untouched):

- `results/baseline.json` 0.6156 → 0.6211, 4 rows: `TCM_Diagnosis:7`
  (不寐 no longer a negation of itself; 火（热） alias), `:56` (疔疮（手足部疔疮）),
  `:57` (疔疮（烂疔）), `:147` (不孕症 negation).
- `results/candidate.json` 0.6901 → 0.6999, 7 rows: the four above plus `:60`
  (痈（腋痈）), `:83` (湿热毒蕴（流火）), `:85` (发（臀痈）).
- `critical_error_rate` 3 → 1 on each side; the one left (`:191`, 阴虚 vs
  阳虚) is a real reversal.

### Gate (`compare`)
- Candidate error rows above 2% (`--max-error-rate`, validated to [0, 1]) →
  **INCONCLUSIVE** with reason code `candidate_error_rate`; error rows whose
  items the baseline found markedly harder than the rest → `asymmetric_errors`
  (a heuristic: one-sided z > 1.645 *and* a gap ≥ 0.10 — F-09). Error rows are
  still excluded from every mean; the baseline's error rate is printed too.
  (B-02)
- The verdict is settled — interval, `--strict`, reason codes — before any
  🟢/🔴/⚠ is drawn, and the report opens with a one-line headline (verdict +
  reason) right under the title. The overall row used to show 🟢 five lines
  above `→ INCONCLUSIVE`. `verdict.json` carries `interval_verdict` and
  `headline`. (F-01)
- The report states how often a model exactly equal to the baseline would PASS
  at the current n, and prints a negative ICC estimate instead of clipping it
  silently. (B-15)
- Gold answers and predictions are redacted from the "items that got worse"
  list by default; `--show-gold` opts back in. (B-17)
- A truncation-rate gap between the two runs is called out. (B-14)
- `--allow-inconclusive` requires `--reason`; the override is appended to the
  markdown as `> OVERRIDDEN by <user> at <time>: <reason>` and `verdict.json`
  is written next to `--out` for CI to read. It overrides reason-coded
  INCONCLUSIVE too, and the override line says which kind was accepted. (B-07,
  F-10)
- New `rescore <result>…` command: re-runs extract()+score() over a result
  file's recorded raw responses and updates its `scorer_version`, so the
  committed recordings can follow the scorer instead of `compare` refusing
  them as "not comparable". (F-02)
- Exit 3 for tool failures (unreadable result file, missing `rows`, crashes),
  distinct from 1 = FAIL. (B-09)

### Runner / providers
- Only `ProviderError` and httpx errors become error rows, each with
  `error_kind ∈ {provider, timeout, ratelimit, auth}`; any other exception —
  in the scorer (`scorer`) or anywhere else on our side, such as a corrupt
  cache entry (`internal`, F-08) — aborts the run, writes the partial result
  with `aborted: true` / `partial: true` and an `abort` block, and exits 3
  with a traceback on stderr. (B-03)
- `Retry-After` is capped at 60 s with 0–1 s jitter; eight consecutive failed
  prompts, or >20% errors in the first fifty items, trip a circuit breaker.
  When it trips, a stop event ends every in-flight worker's retry loop at once;
  the run waits at most 30 s for requests already on the wire, keeps what
  finishes, and records `abort.in_flight_dropped`. (B-13, F-11)
- A cache entry that is valid JSON but not a cache record is a miss, not a
  `KeyError`. `cache_hits` counts prompts, not rows. (F-08, F-15)
- Cache writes use `tempfile.mkstemp`; identical prompts in one run are asked
  once. (B-06)
- A server that does not report a model id yields `served_model = ""` and
  `served_model_reported: false`, never the configured alias. (B-12)
- `summary.truncated_rate` (finish_reason = length), `errors_by_kind`,
  `errors_by_task`, `near_miss_rate`. (B-14, B-10)

### Scoring
- MCQ letters are found with `(?<![A-Za-z])([A-E])(?![A-Za-z])` after NFKC
  normalisation, and the answer line is cut at the first sentence end:
  「选A」, 「答案是A。」, full-width 「Ａ」, 「A。B 不对。」 are answers. (B-04)
- Parenthetical aliases in gold (「疔疮（烂疔）」) match either name. (B-10)
- Polarity is matched on lexicon tokens, covers 温/清, 补/泻, 散/敛, and no
  longer fires on six-channel names (太阳病 vs 少阴病), on 肝阳上亢 vs
  肝阴不足, or on a disease name that starts with a negation particle
  (不寐). The treatment axes apply only to treatment/pattern fields (证名,
  治法, …) and to free text that is not a formula name, so 逍遥散 vs 固冲汤,
  补中益气汤 vs 半夏泻心汤 and 清营汤 vs 温胆汤 are wrong answers, not
  reversals (F-04). The table is marked **待临床签字**. (B-11)
- The answer-line sentence cut also matches `;` and `!`, which NFKC produces
  from `；` and `！`: 「A；B 不对」 is an answer of A. (F-03)
- Alias-aware F1 counts each gold element once: listing 火、热 against
  火（热） is one hit out of two predictions. (F-12)
- Struct JSON extraction uses `raw_decode` per brace block. (B-19)

### Data
- `datasets.validate()`: duplicate ids raise; unscorable gold is dropped with
  a warning and listed in `manifest.json` as `invalid_items` (CI fails on
  any). `"A B"` style golds are multi-answer sets. (B-05)
- Items with the same prompt body inside one bench share a cluster id;
  `manifest.json` lists `same_bench_duplicates` (1522 items now form 1469
  clusters, not 1513). (B-16)

### CI / tests
- Cache key includes `providers.yaml` and the ISO week, with `restore-keys`; a
  50-item `--no-cache` drift probe compares served model ids; the gate job
  reads `verdict.json`; the demo step accepts any verdict and fails only on
  exit 3. (B-08)
- Tests and the demo no longer write into the repository's `results/` or
  `.cache/`; the demo's temp directory is removed on exit unless `--keep`.
  (B-18, F-14)
- The 50-item drift probe runs on the weekly schedule and manual runs, not on
  every PR. (F-18)
- `tests/test_second_audit.py`: one or more tests per finding.

## v0.2.1 — 2026-09-20
First audit fixes committed; replay fixtures and CI added.
