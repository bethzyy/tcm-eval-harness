# Benchmark data: licences and what that means for this repo

Checked 2026-09-19 by fetching each repository's LICENSE file directly.

This harness adds no questions of its own. Every item comes from someone else's
benchmark, and the licence situation is not uniform — so it is written down
here rather than glossed as "keeps its original licence".

| Vendored here | Source | Licence | Status |
|---|---|---|---|
| `data/mtcmb/` | [MTCMB](https://github.com/Wayyuanyuan/MTCMB) · [HF mirror](https://huggingface.co/datasets/Bunnybeck/MTCMB) | **Apache-2.0** (`LICENSE.txt` present on both `main` and `master`) | ✅ Safe to vendor and redistribute with attribution. Four of the twelve task files are included; the rest drop in unchanged. |
| `data/tcmbench_demo/` | [TCMBench](https://github.com/ywjawmw/TCMBench), East China Normal University | **None.** No `LICENSE`, `LICENSE.md` or `LICENSE.txt` on any branch. | ⚠️ See below. |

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
  recorded here, whichever way it goes.

## Benchmarks deliberately not used

- **LingLan / 灵兰秘典** (Beijing Jiaotong University) has the most thought-through
  metric design in the field, but at the time of checking its repository carried
  no licence, its data files ship without answers, and its evaluation code link
  returned 404. There is nothing to run.
- **中华医典** is a commercial DVD product. Not usable in an open-source project.
- **MedBench** hosts its TCM sets behind a submission platform; the questions are
  not distributed.

## If you publish numbers from this harness

Cite the benchmark authors, not this repository. The plumbing is the
contribution here; the questions are theirs.

- MTCMB — *A Multi-Task Benchmark for Evaluating LLMs on Knowledge, Reasoning
  and Safety in Traditional Chinese Medicine*.
- TCMBench — Wenjing Yue et al., East China Normal University.

The harness code is MIT. The benchmark data keeps whatever licence its authors
gave it, including none.
