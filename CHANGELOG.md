# Changelog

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
