# data/synonyms — canonical names for scoring (v0, 2026-09-25)

Read by `tcm_eval/synonyms.py`. Structured fields are folded to a canonical
name before they are compared, so 「脾气亏虚」 matches a gold of 「脾气虚证」.

| File | Groups | Used for fields | Grades |
|---|---:|---|---|
| `syndromes.json` | 80 | 证名, 证型, 证候, 中医证候诊断 | B (benchmark gold) / C (experience) |
| `treatments.json` | 79 | 治法, 治则, 治则治法 | B / C (中医宝典 治则 entries, experience) |
| `formulas.json` | 94 | 方剂, 方名 | B / C |
| `../safety/aliases.json` | 111 | 药物组成 and `set` (prescription) items | all treated as C in the summary (the table has no per-entry grade) |

Each group has `canonical`, `members` (interchangeable spellings), `near_miss`
(close but **not** merged — 脾胃气虚 is not 脾气虚), `grade` and `source`.

Normalisation applied before the lookup, on both sides:
- syndromes: a trailing 证/症/型 is dropped (MTCMB gold writes 风寒束表,
  TCM-BEST4SDT options write 湿热下注证 — the two benchmarks disagree with each
  other; grade B, measured on the data);
- variant characters 藏→脏, 熄→息, 淤→瘀 …; whitespace, punctuation and
  parenthetical notes removed;
- treatments: a trailing 法 is dropped; element order does not matter (the
  field is compared as a set);
- formulas: a gold written 「A或B」 accepts either; 「A合B」 (after a dosage-form
  character) is two formulas.

Decisions made when wiring the tables in (v0.4):
- **C-grade groups are used.** Every verdict a table changed is counted in the
  run summary (`synonym_changed`) together with how many of those consulted at
  least one C-grade group (`synonym_changed_c_grade`).
- **「加减」「加味」 are not stripped** from formula names, although
  `formulas.json` asks for it: the fill scorer's half-credit rule for a hedge
  (「桂枝汤加减」 against 桂枝汤) is a scoring policy a synonym table must not
  overrule. Two TCM_FRD golds (三子养亲汤加味, 加味清胃散合泻心汤) are affected.
- **A group's own canonical name always maps to that group.** v0 lists 营卫不和
  both as a group and as a member of 卫表不固; membership elsewhere no longer
  folds it away.
- **熟地黄 stays apart from 生地黄** in herb scoring (the alias table folds both
  into 地黄, which is right for safety checks and wrong for grading a
  prescription).
- **Generic and distinct herbs are not merged for scoring** (v0.4 review):
  贝母 stays 贝母 (it used to fold into 川贝母, so gold 浙贝母 against 贝母 scored 0
  and gold 川贝母 scored full), 芍药 stays 芍药 (白芍 or 赤芍), and 胆南星, 炮姜,
  法/姜/清半夏 are no longer folded into 天南星, 干姜, 半夏 in `aliases.json`.
- **Doubtful members moved to `near_miss`** (v0.4 review; logged in
  `_meta.harness_edits`): 热毒蕴结 out of 热毒炽盛证; 化气 out of 行气; 宽胸 and
  宽中 out of 疏郁理气 (chest vs middle burner); 清气凉血 out of 气营两清 (营分 vs
  血分); 泄肝 out of 疏肝.
- Near-miss fallback to character F1 ≥ 0.7 (the LingLan protocol) is **not**
  implemented.

## v0 limits, in numbers

Grade C (compiler's experience or a web transcription) is the majority:
证候 53 of 80 groups (66%), 治法 61 of 79 (77%), 方名 89 of 94 (95%), herb
aliases 100% as far as the summary is concerned. On the demo slice the tables
changed 5 baseline and 3 candidate `TCM_Diagnosis` verdicts (all on 证名), 2 on
each side via a C-grade group. Their net effect on the demo's Δ is −0.003
(+0.101 without them, +0.098 with): the C-grade groups moved both sides by the
same amount, and the other groups helped the baseline slightly more.

Provenance: compiled 2026-09-25 from the MTCMB and TCM-BEST4SDT gold fields,
中医宝典 《中医名词术语》, and the compiler's experience. GB/T 16751.2-2021
(证候) and GB/T 16751.3-2023 (治法) were not obtained, so no group is grade A.
Not reviewed by a clinician.
