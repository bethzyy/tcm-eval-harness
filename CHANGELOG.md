# Changelog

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
