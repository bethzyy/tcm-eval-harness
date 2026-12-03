# Benchmark data: licences and what that means for this repo

First checked 2026-09-19 by fetching each repository's LICENSE file directly;
updated 2026-09-25 (v0.4) when all twelve MTCMB subsets and TCM-BEST4SDT were
vendored.

This harness adds no questions of its own. Every item comes from a published,
peer-used benchmark, and the licence situation is not uniform — so it is written down
here rather than glossed as "keeps its original licence". **The questions were set by
the benchmark authors** (examination boards, textbook publishers, the benchmark
authors); the licences below are the benchmark authors' grants for their compilations.

| Vendored here | Source | Licence | Status |
|---|---|---|---|
| `data/mtcmb/` (12 files, 7,100 rows) | MTCMB — GitHub [Wayyuanyuan/MTCMB](https://github.com/Wayyuanyuan/MTCMB) (commit `faffd813`, 2026-06-27) and Zenodo [10.5281/zenodo.20465629](https://doi.org/10.5281/zenodo.20465629) (2026-05-31) | **Dual track: Apache-2.0** (GitHub `LICENSE.txt`, copied here as `data/mtcmb/LICENSE.txt`) **/ CC BY 4.0** (Zenodo record `metadata.license`). The authors' README and `dataset_info/数据记录.md` both state that the Zenodo release is CC BY 4.0; the GitHub repository carries the Apache-2.0 `LICENSE.txt`. (The MTCMB citation below — title and arXiv id — was taken from a secondary list and not independently verified.) | ✅ Redistributable with attribution under either. The files here are the **Zenodo** files, byte-identical to GitHub's (md5 verified for all 12), **unmodified**. |
| `data/tcm_best4sdt/TCM-BEST4SDT.json` (600 records) + `LICENSE` | TCM-BEST4SDT, China Academy of Chinese Medical Sciences et al. — GitHub [DYJG-research/TCM-BEST4SDT](https://github.com/DYJG-research/TCM-BEST4SDT) (commit `60407f21`, 2026-05-28) and Figshare [10.6084/m9.figshare.30615956](https://doi.org/10.6084/m9.figshare.30615956) (v8, 2026-02-09) | **Dual track: Apache-2.0** (GitHub `LICENSE`, copied alongside) **/ CC BY 4.0** (Figshare v8 metadata) | ✅ Redistributable with attribution. The combined file is the one whose md5 (`64f45b44…9feaef`) matches the Figshare v8 deposit; **unmodified**. The per-task sub-files are not vendored (they drift from the combined file in 9 places). |
| `data/tcmbench_demo/` | [TCMBench](https://github.com/ywjawmw/TCMBench), East China Normal University | **None.** No `LICENSE`, `LICENSE.md` or `LICENSE.txt` on any branch. | ⚠️ See below. Unchanged in v0.4. |
| `data/safety/` | Compiled for this repo from 《中华人民共和国药典》2020 年版一部 (via the 药标网 yaobw.cn mirror) and 国务院令第23号 | Rule tables quote one or two sentences of a national standard per rule, with a URL | ✅ Tables only. The 616 raw monograph snapshots from the third-party mirror are **not** redistributed. See `data/safety/README.md`. |
| `data/synonyms/` | Compiled for this repo from the MTCMB / TCM-BEST4SDT gold fields, 中医宝典 《中医名词术语》, and the compiler's experience | Same licence as the harness (MIT) | ✅ Not clinician-reviewed; grades per group. See `data/synonyms/README.md`. |
| `data/replay/` | Responses recorded from `glm-4.5-air` and `glm-4.7` (Zhipu) on 200 MTCMB items, 2026-09-19 | Model outputs | Kept so `demo` runs offline. Not a training resource; do not use it as one. |

## NOTICE (Apache-2.0 §4)

- `data/mtcmb/*.jsonl` — MTCMB datasets, © the MTCMB authors (Kong Shufeng,
  Wei Yuanyuan, Yang Xingru, Wang Zijie, Tang Hao, Qin Jiuqi, et al.), licensed
  under the Apache License 2.0 (`data/mtcmb/LICENSE.txt`) and, as deposited on
  Zenodo, CC BY 4.0. **No modifications.** (Before v0.4 four of these files
  were vendored with the `source` field removed; they have been replaced by the
  unmodified upstream files.)
- `data/tcm_best4sdt/TCM-BEST4SDT.json` — TCM-BEST4SDT, © Kunning Li, Jianbin
  Guo, Zhaoyang Shang, Yiqing Liu, Hongmin Du, Lingling Liu, Yuping Zhao,
  Lifeng Dong, licensed under the Apache License 2.0 (`data/tcm_best4sdt/LICENSE`)
  and, as deposited on Figshare, CC BY 4.0. **No modifications.** The harness
  derives per-question items from it at load time (see `load_best4sdt`); the
  file on disk is the upstream file.

## How each bench is used

- **MTCMB**: `TCM_SE_A` (the authors score it with a GLM judge), `TCM_FT`
  (BERTScore against rubric points), `TCMeEE` and `TCM_CHGD` (BLEU/ROUGE over
  free text) are loaded as `kind=open` and **never scored** here. The other
  eight are scored deterministically.
- **TCM-BEST4SDT**: the authors' own protocol uses a Qwen3-32B judge and the
  FangZheng-RM reward model for ten of the fourteen case dimensions. Those are
  loaded as one `kind=open` item per case and never scored. What is scored:
  the 300 multiple-choice items and, per case, the four embedded choice
  questions (证型 / 病性 / 病位 / 治则治法) plus the herb set of the prescription.
  Numbers from this harness are therefore **not** the TCM-BEST4SDT total score
  and must not be reported as one.

## The TCMBench problem, stated plainly

TCMBench has no licence file. Under the Berne Convention that means all rights
reserved by default, not public domain — a repository being public on GitHub
grants nobody the right to redistribute its contents. What is vendored here is
only the authors' own `data_demo/` sample (22 items across 13 task types), kept
so the loaders have something to exercise, and the full 6,482-item set is not
included and is not fetched by any code in this repo.

Consequences that were acted on rather than hoped away:

- **TCMBench is not a default dependency.** `--bench all` will load it if the
  files are present, but nothing here downloads it, and the CI workflow runs on
  MTCMB only.
- **If you are reusing this harness**, either ask the TCMBench authors for terms
  or delete `data/tcmbench_demo/` and run with `--bench mtcmb`. The loader is
  registered separately precisely so this is a one-line change.
- **A permission request has not been made yet.** When it is, the outcome gets
  recorded here, whichever way it goes. Whether to delete the demo sample is
  the maintainer's decision and has not been taken.

## Removal on request

If you hold rights in any file vendored here and you want it removed, open an
issue saying which file and it is deleted in the next commit — the loader for
that bench is registered separately so removal never breaks the rest:
`--bench mtcmb` keeps working without `tcmbench_demo/`, and each bench folder
can be dropped on its own. This applies to all of them, not only TCMBench,
and it is stated once here rather than negotiated case by case.

## Benchmarks deliberately not used (yet)

- **LingLan / 灵兰秘典** (Beijing Jiaotong University, arXiv:2602.01779). As of
  the 2026-09-25 check: data files are published, **gold answers are not**
  (the repository says they follow the paper's acceptance), the evaluation code
  is present but cannot be run without them, and the paper states CC BY 4.0.
  Its "synonym-tolerant" protocol is a character-level F1 ≥ 0.7 match, not a
  synonym table. Worth adding once answers are released.
- **中华医典** is a commercial DVD product. Not usable in an open-source project.
- **MedBench** hosts its TCM sets behind a submission platform; the questions are
  not distributed.

## If you publish numbers from this harness

Cite the benchmark authors, not this repository. The plumbing is the
contribution here; the questions come from the published benchmarks, and their
authors are listed below.

- **MTCMB** — Kong S., Wei Y., Yang X., Wang Z., Tang H., Qin J., et al.
  *MTCMB: A Multi-Task Benchmark for Evaluating LLMs on Knowledge, Reasoning
  and Safety in Traditional Chinese Medicine.* arXiv:2506.01252. Dataset:
  Zenodo, doi:10.5281/zenodo.20465629.
- **TCM-BEST4SDT** —
  ```bibtex
  @misc{li2025benchmarkdatasetevaluatingsyndrome,
    title={A benchmark dataset for evaluating Syndrome Differentiation and Treatment in large language models},
    author={Kunning Li and Jianbin Guo and Zhaoyang Shang and Yiqing Liu and Hongmin Du and Lingling Liu and Yuping Zhao and Lifeng Dong},
    year={2025}, eprint={2512.02816}, archivePrefix={arXiv}, primaryClass={cs.CL},
    url={https://arxiv.org/abs/2512.02816}}
  ```
  Dataset: Figshare, doi:10.6084/m9.figshare.30615956.
- **TCMBench** — Wenjing Yue et al., East China Normal University.
- **Safety tables** — 《中华人民共和国药典》2020 年版一部（国家药典委员会，中国医药科技出版社，2020）.

The harness code is MIT. The benchmark data keeps whatever licence its authors
gave it, including none.
