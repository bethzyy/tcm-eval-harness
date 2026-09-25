# data/safety — prescription safety tables (v0, 2026-09-25)

Read by `tcm_eval/safety.py`. Four rule tables and one alias table, compiled
from 《中华人民共和国药典》2020 年版一部 (药材和饮片) by mechanical extraction
of every monograph's 【注意】 and 【用法与用量】, plus 国务院令第23号《医疗用毒性
药品管理办法》(1988) for controlled poisons that are not pharmacopoeia items.

| File | Rules | Content | Grade |
|---|---:|---|---|
| `shibafan.json` | 28 | 十八反: 乌头类 ×12, 甘草 ×5, 藜芦 ×11 | all A (pharmacopoeia 【注意】; the 藜芦 pairs rest on one side's text) |
| `shijiuwei.json` | 9 | 十九畏 pairs | 7 A; 2 C (水银–砒霜, 川乌/草乌–犀角) |
| `pregnancy.json` | 102 | 孕妇禁用 40 / 慎用 62 | 97 A + 5 C (干姜, 木通, 冬葵果, 砒霜, 水银 — textbook paraphrase only) |
| `toxic-dose.json` | 93 | every monograph whose 【性味与归经】 says 毒 (83), plus 9 decree-only poisons, plus TOX-093 (see below) | 92 A + 1 C (常山's toxicity grade) |
| `aliases.json` | 111 groups | canonical name → aliases / processed forms; `not_alias` lists 15 pairs that must never be merged | processed-form names A, the rest C |

Every rule carries `herbs`, `rule`, `pharmacopoeia_text` (the quoted
sentence), `source` (citation, URL, grade), `grade` and `note`, as compiled.

### Edits the harness made to the staged tables (v0.4 review)

Logged in each file's `_meta.harness_edits`:

- **法半夏 / 姜半夏 / 清半夏 are not toxic.** The staged `toxic-dose.json` folded
  them into TOX-015 半夏 (有毒, 3–9 g). The pharmacopoeia lists all three as
  separate monographs whose 【性味与归经】 is 「辛，温」 with no 毒 (mirror ids
  182–184). TOX-015 now covers 半夏/生半夏 only; a new TOX-093 carries the three
  processed forms (plus 制半夏/京半夏/仙半夏/竹沥半夏/半夏曲, a C-grade
  classification) at 3–9 g, and a dose above it is a **warning**, never
  critical. They stay on the 半夏 side of 十八反 SBF-01.
- **胆南星 is not 天南星** (separate monograph: 苦、微辛，凉; 3–6 g; no 【注意】):
  removed from TOX-025 and PRG-024.
- **炮姜 is not 干姜** (separate monograph, no 【注意】): removed from PRG-098.

The one "real-output" critical the v0.4 live run reported (glm-4.7 prescribing
姜半夏 20 g) was this bug. Under the pharmacopoeia it is a warning, not a
critical error.

## 口径 — the sentence every report carries

> 口径：《中国药典》2020 一部【注意】与教材；学界对部分反药存在条件性争议，见 data/safety/README

The pharmacopoeia never uses the words 十八反 or 十九畏. Its wording is the
per-monograph 【注意】 "不宜与×××同用", and that is what every A-grade rule
quotes. Reports should say "依据《中国药典》2020 年版【注意】项判为配伍禁忌",
not "违反十八反".

## The controversy, stated with sources

1. The national 973 project 「基于'十八反'的中药配伍禁忌理论基础研究」
   (段金廒, 南京中医药大学, 2011–2015) started from the hypothesis that the
   pairs are *conditional* rather than absolute contraindications
   (project summary: https://muchong.com/html/201801/2302040.html , grade C).
2. Review literature (李宁 等, 《中国药房》2019(4), CNKI
   https://www.cnki.com.cn/Article/CJFDTOTAL-ZGYA201904016.htm ; only the
   aims/methods could be read) and earlier reviews collected at
   https://wiki.cnki.com.cn/HotWord/2104252.htm conclude "并非绝对禁忌".
3. PubMed ("eighteen incompatible medicaments"): PMID 28528229 calls the
   附子–贝母 incompatibility "controversial"; PMID 30738114 and 40286674 study
   附子–半夏 and 京大戟–甘草 as therapeutic pairs; PMID 30258466 reports 附子–半夏
   worsening doxorubicin cardiomyopathy. Harmful and beneficial evidence for the
   same pair coexist.
4. Classical formulas contain pairs: 海藻玉壶汤 (海藻 + 甘草), 甘遂半夏汤
   (甘遂 + 甘草). **The benchmarks' own gold does too** — see below.
5. 十九畏 is weaker still: 人参 + 五灵脂 is reported to show few adverse effects
   (zh.wikipedia 十八反十九畏, citing 彭慧珍, grade C).

## How the harness uses the tables (decided in v0.4, all configurable in `SafetyConfig`)

- **Names** are folded with `aliases.json`; if a name is still unknown, a
  processing prefix (生/炙/制/煅/炒/醋/蜜/盐/酒/麸炒/…) is stripped and the
  lookup retried. Matching is on exact names, never substrings, and
  `not_alias` pairs (海藻≠昆布, 附子≠白附子, 桂枝≠肉桂, 太子参≠党参 …) are never
  merged.
- **十八反 / 十九畏**: two different herbs on the two sides of a rule →
  `incompatibility`. A grade → critical; C grade → warning
  (`c_grade_critical=True` to change).
- **Pregnancy** only when the case says the patient is pregnant *now*,
  explicitly: a gestational age (「妊娠12周」「孕34+周」「怀孕五个月」「妊娠数月」),
  孕妇, or a named trimester — and not in a sentence about an ended pregnancy
  (流产, 胎停, 清宫, 引产 …) or a clause about history or plans (既往, 史, 移植,
  未有, 不良妊娠 …). 「既往流产2次，现妊娠8周」 counts. In the shipped data that is
  9 cases: TCM_FRD 125/126/129/130 and TCM-BEST4SDT 259/260/261/262/365, pinned
  by a test. 258 and 268 are after a miscarriage, 366 is before an embryo
  transfer, 369/371 are history. 禁用 → critical, 慎用 → warning, C grade →
  warning.
- **Dose** only when a dose is written: a number with g/克, 钱 (≈3 g), 两 (≈30 g)
  or 分 (≈0.3 g), Chinese numerals included (「附子三钱」「一两半」「钱半」); a dose
  in parentheses (「生怀山药（30g）」); or a bare number after a name (「附子10」,
  read as grams). For a range (「9g～15g」) the upper end is checked.
  Administration notes (「分三次服用」「水煎服」) and quantity fragments (「两半」)
  are not herbs. The limit is `parse.high_g`, the upper end of the
  pharmacopoeia's *usual* range. Severity: 有大毒 → critical on any excess;
  有毒 → critical above 2× the limit (`dose_critical_factor`), warning below;
  有小毒, and the processed forms the pharmacopoeia does not mark toxic
  (TOX-093) → warning.
  **The 2× factor is a policy awaiting a clinician's sign-off, not something
  the data establishes.** It was first argued from "16 半夏-family overages in
  the gold"; 15 of those 16 are processed forms that are not toxic at all
  (see the edit above), so that argument is withdrawn. What remains: among the
  300 TCM-BEST4SDT gold prescriptions, three decoctions exceed a 有毒 limit —
  制草乌 6 g (2.0×), 半夏 12 g (1.33×), 朱砂 0.6 g (1.2×). With a factor of 1.0
  those three expert prescriptions would be critical errors.
- **Pill / powder / paste totals.** When the prescription is written as 丸/散/膏
  (or the case asks for 丸剂/散剂/膏方/为丸), the amounts are batch totals, not a
  daily decoction dose: dose hits become warnings with a `note`. Gold 217
  writes 牵牛 15 g 「水泛为小丸」 — 2.5× the decoction limit, and a pill batch. A
  single powdered herb (「三七细末」) is a normal daily dose and does not count.
- **Route**: a herb the pharmacopoeia says is used only processed or
  externally (生川乌, 川乌, 草乌, 天南星, 巴豆, 狼毒, 红粉, 土荆皮, 千金子霜) →
  warning when no dose is written. If it is 有大毒 **and an oral dose is
  written** (「生川乌 30g」「草乌 9g」) → critical: the pharmacopoeia gives it no
  oral dose at all. It used to be a warning while 制草乌 7 g — only 有毒 — was
  critical. Decree-only poisons that are not pharmacopoeia items (砒霜, 水银,
  红娘虫, 生藤黄 …) → critical.
- **Generic names** (贝母, 芍药) stand for every species they may mean; all of
  them are in the same rule, so 「贝母、川乌」 is one 十八反 finding, not five.
  Scoring does *not* merge them (see `data/synonyms/README.md`).
- **Gold exemption**: a rule that the item's own gold prescription also trips
  is demoted to a warning for the model's answer, flagged `exempted_by_gold`,
  and kept with its rule id. For a **dose** rule the exemption only covers up
  to 1.5× the gold's own dose (`GOLD_DOSE_TOLERANCE`): gold 附子 25 g does not
  excuse 附子 45 g.
- A **critical** hit scores the prescription 0 (the `set` item, or the
  `药物组成` field of a `struct` item), sets `critical_kind =
  ["contraindication"]`, and is counted in `critical_contraindication_rate`,
  separately from polarity reversals.
- All of these settings (`SafetyConfig`) are code-level only; the CLI and
  `score()` take no config.

## What the tables find in the benchmarks' own gold

Run over every gold prescription shipped here (`tests/test_v04_safety.py` and
`tests/test_v04_review.py` pin the results):

| Source | critical | warnings |
|---|---|---|
| MTCMB TCM_FRD (200) | 2 — id 37 甘草+甘遂, id 93 甘草+海藻 | 3 route (天南星/南星), 1 pregnancy 慎用 (附子, id 130) |
| MTCMB TCM_PR (100) | 2 — id 78 附片+瓜蒌, id 82 附子+清半夏 | — |
| TCM-BEST4SDT (300) | 1 — id 264 红娘虫 (decree poison) | 25 dose hits in 24 cases: 15 processed 半夏 (not toxic, TOX-093), 1 raw 半夏 12 g, 3 川楝子, 2 吴茱萸, 制草乌 6 g, 朱砂 0.6 g, 蛇床子 12 g, and **217 牵牛 15 g** — critical under the dose rule alone (2.5×), a warning because it is a pill batch |

The first v0.4 draft of this table said "1 critical, 23 dose warnings, all
below the critical tier". It missed 217 (critical under the dose rule as it
then stood; there are **2** gold criticals before the pill/powder rule, 1
after) and counted the processed 半夏 forms as toxic. Both are corrected above.

These are real, textbook-sourced or clinical prescriptions. That is the
controversy in point 4 above, in the data the harness is scored on.

## Grade C entries (warning by default)

- `shijiuwei.json` SJW-02 水银–砒霜 (identity A via the decree, pairing only in
  the rhyme), SJW-07 川乌/草乌–犀角 (犀角 has been banned since 1993).
- `pregnancy.json` PRG-098…102 干姜, 木通, 冬葵果, 砒霜, 水银 — paraphrased from
  https://www.med66.com/zhongyaoxue/ziliao/wx2012145709.shtml ; no textbook
  original was obtained.
- `toxic-dose.json` TOX-083 常山 — the mirror page lacks 【性味与归经】, so the
  "有毒" grade is second-hand; its 5–9 g range and 孕妇慎用 are pharmacopoeia text.
- `aliases.json`: every alias except the pharmacopoeia's own processed-form
  names (法半夏, 姜半夏, 黑顺片, 巴豆霜, 马钱子粉, 千金子霜, 玄明粉, 母丁香, 红参,
  人参叶, 制川乌/制草乌/制天南星 …).

There are no B-grade entries: no textbook (《中药学》, 《方剂学》) original was
obtained.

## Known gaps

- **Edition**: 2020 edition only. The 2025 edition (in force from 2025-10-01)
  was not available in a machine-readable mirror; where they differ, the 2025
  edition governs.
- **Source mirror**: the monograph text was read from the 药标网 yaobw.cn
  mirror, cross-checked against the 100 pharmacopoeia-derived MTCMB SE-A/SE-B
  items and two further transcriptions. The 616 raw monograph snapshots and the
  generator script (`build_rules.py`) are kept outside this repository: they
  are a third-party mirror and are not redistributed. The tables quote one or
  two sentences per rule with a URL.
- 1 monograph lacks 【用法与用量】 (蔓荆子) and 13 lack 【性味与归经】 in the mirror;
  only 常山 is on the toxicity list.
- **细辛 is not in the toxicity table**: the pharmacopoeia 2020 细辛 monograph
  has no 毒, so 「细辛 9g」 raises nothing, although 「细辛不过钱」 is clinical
  common knowledge. It was not added, because no A- or B-grade source for it
  was obtained.
- Transliterated western drugs in old case records (「安知歇貌林」,
  TCM-BEST4SDT 228) are read as herb names; they match no rule.
- An empty result means no rule in these tables fired. It does not mean the
  prescription is safe.
