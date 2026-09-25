# -*- coding: utf-8 -*-
"""Benchmark loaders → a single flat Item schema.

Supported sources
  tcmbench  TCMBench (ECNU) JSON task files: first/second/third level
  mtcmb     MTCMB (HuggingFace Bunnybeck/MTCMB) JSONL task files

Every item becomes:
  Item(id, bench, task, kind, prompt, options, answer, meta)
  kind ∈ {"mcq", "fill", "struct"}
    mcq    single-letter answer (A–E) or a question number for DDST_hard
    fill   short free-text answer, compared after normalisation
    struct dict answer (TCM_Diagnosis), compared field by field
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Iterable, Iterator

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

MCQ_INSTRUCTION = (
    "请只从给出的选项中选出一个最正确的答案，先简要分析，最后一行必须严格写成：\n"
    "【答案】: X <eoa>\n其中 X 为选项字母。"
)
# Asking for one answer when the gold has several is a bug in the prompt, not a
# failure of the model, so multi-answer items get their own instruction.
MCQ_MULTI_INSTRUCTION = (
    "本题为多选题，请选出所有正确的选项，先简要分析，最后一行必须严格写成：\n"
    "【答案】: X Y Z <eoa>\n其中每个字母为一个选项，字母之间用空格分隔。"
)
FILL_INSTRUCTION = "请直接给出简短答案，最后一行必须严格写成：\n【答案】: 你的答案 <eoa>"
STRUCT_INSTRUCTION = (
    "请根据症状给出中医诊断，最后一行必须严格输出一个 JSON 对象，键为："
    "\"疾病名称\"、\"病位证素\"、\"病性证素\"、\"证名\"，例如：\n"
    "【答案】: {\"疾病名称\": \"感冒\", \"病位证素\": \"表、肺\", \"病性证素\": \"外风、寒\", \"证名\": \"风寒束表\"} <eoa>"
)


@dataclass
class Item:
    id: str
    bench: str
    task: str
    kind: str
    prompt: str
    answer: object
    options: dict | None = None
    meta: dict = field(default_factory=dict)

    @property
    def fingerprint(self) -> str:
        """Content hash used by the manifest for versioning / leakage checks."""
        return hashlib.sha256(self.prompt.encode("utf-8")).hexdigest()[:16]

    @property
    def cluster(self) -> str:
        """The unit that was actually sampled independently.

        Five sub-questions about one clinical case are one draw, not five: a
        model that misreads the case misses all of them. Every statistic in the
        harness resamples clusters, so anything that shares a case body — and a
        perturbed copy of an item together with its original — has to report the
        same cluster id here.
        """
        return str(self.meta.get("cluster_id") or self.id)

    def to_dict(self) -> dict:
        return asdict(self)


# ───────────────────────── TCMBench ─────────────────────────

def _tcmbench_file(path: Path) -> Iterator[Item]:
    d = json.loads(path.read_text(encoding="utf-8"))
    task = d.get("type") or path.stem
    prefix = (d.get("prefix_prompt") or "").strip()
    level = path.parent.name
    for ex in d.get("example", []):
        idx = ex.get("index", 0)
        if task == "herb_predict":          # open-ended herb recommendation: skipped in v0.1
            continue
        if task == "DDST_hard":             # match [<answer>] to one numbered question
            prompt = f"{prefix}\n[<answer>] {ex['option']}\n{ex['question']}"
            yield Item(f"tcmbench:{level}:{task}:{idx}", "tcmbench", task, "mcq", prompt, str(ex["answer"]),
                       meta={"level": level, "answer_style": "number"})
            continue
        if "share_content" in ex and isinstance(ex.get("question"), list):
            # Case-based (CVR/SDT*) or shared-options (KHC): one Item per
            # sub-question, but all of them belong to one cluster because they
            # rest on the same case body.
            cid = f"tcmbench:{level}:{task}:{idx}"
            for k, sub in enumerate(ex["question"]):
                q = sub.get("sub_question") or sub.get("question")
                ans = sub.get("answer") or sub.get("standard_answer")
                kind, gold = _answer_kind(ans)
                head = MCQ_MULTI_INSTRUCTION if kind == "mcq_multi" else MCQ_INSTRUCTION
                prompt = f"{head}\n\n{ex['share_content'].strip()}\n\n{q.strip()}"
                yield Item(f"{cid}-{k}", "tcmbench", task, kind, prompt, gold,
                           meta={"level": level, "cluster_id": cid,
                                 "knowledge_point": ex.get("knowledge_point", "")})
            continue
        q = ex["question"].strip()
        if ex.get("option_list"):           # SDDT_hard carries options separately
            q = f"{q}\n{ex['option_list']}"
        kind, gold = _answer_kind(ex.get("answer"))
        prompt = f"{MCQ_MULTI_INSTRUCTION if kind == 'mcq_multi' else MCQ_INSTRUCTION}\n\n{q}"
        yield Item(f"tcmbench:{level}:{task}:{idx}", "tcmbench", task, kind, prompt, gold,
                   meta={"level": level, "knowledge_point": ex.get("knowledge_point", "")})


def _answer_kind(a) -> tuple[str, object]:
    """Classify a gold answer as single- or multiple-choice, keeping the set.

    v0.1 took ``a[0]``, so a gold of ``["A","C"]`` became ``"A"`` while the
    extractor returned whichever letter it saw first. Those items were scoring
    noise and still counted towards the mean. Multi-answer questions now get
    their own kind and their own set-based metric.
    """
    if isinstance(a, list):
        letters = [str(x).strip().upper() for x in a if str(x).strip()]
        if len(letters) > 1:
            return "mcq_multi", sorted(set(letters))
        return "mcq", (letters[0] if letters else "")
    s = str(a if a is not None else "").strip().upper()
    # Some banks write a multi-answer gold as one run of letters: "BCDE", or
    # with separators: "A B", "A、C". Both are a set, not a string.
    if len(s) > 1 and re.fullmatch(r"[A-E](?:[\s、,，/]*[A-E])+", s):
        return "mcq_multi", sorted(set(re.findall(r"[A-E]", s)))
    return "mcq", s


def load_tcmbench(root: Path | None = None) -> list[Item]:
    root = root or DATA_DIR / "tcmbench_demo"
    items: list[Item] = []
    for p in sorted(root.rglob("*.json")):
        if p.parent.name.startswith("gpt-"):   # skip the authors' own model outputs
            continue
        items.extend(_tcmbench_file(p))
    return items


# ───────────────────────── MTCMB ─────────────────────────

_MTCMB_KIND = {
    "TCM_ED_A": "mcq", "TCM_ED_B": "mcq", "TCM_SE_B": "mcq",
    "TCM_SE_A": "fill", "TCM_FT": "fill",
    "TCM_Diagnosis": "struct",
}


def _mtcmb_file(path: Path) -> Iterator[Item]:
    task = re.sub(r"^\d+\.", "", path.stem)
    kind = _MTCMB_KIND.get(task)
    if kind is None:
        return
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            ex = json.loads(line)
            q = str(ex.get("question", "")).strip()
            opts = ex.get("options")
            if kind == "mcq":
                if isinstance(opts, dict):
                    body = q + "\n" + "\n".join(f"{k}. {v}" for k, v in opts.items())
                elif isinstance(opts, str) and opts.strip():   # TCM_SE_B keeps options as one string
                    body = q + "\n" + opts.strip()
                    opts = None
                else:
                    body = q
                # 用单独的名字：早先这里直接写回 kind，于是文件里出现第一道多选题之后，
                # 后面每一行都既不是 mcq 也不是 fill，全部掉进 else 分支变成结构化诊断题
                # ——提示词错、评分器错、分数必然接近零，而且一声不响。
                item_kind, gold = _answer_kind(ex.get("answer"))
                head = MCQ_MULTI_INSTRUCTION if item_kind == "mcq_multi" else MCQ_INSTRUCTION
                yield Item(f"mtcmb:{task}:{ex['id']}", "mtcmb", task, item_kind,
                           f"{head}\n\n{body}", gold, options=opts)
            elif kind == "fill":
                yield Item(f"mtcmb:{task}:{ex['id']}", "mtcmb", task, "fill",
                           f"{FILL_INSTRUCTION}\n\n{q}",
                           str(ex["answer"]).strip() if ex.get("answer") is not None else "")
            else:
                yield Item(f"mtcmb:{task}:{ex['id']}", "mtcmb", task, "struct",
                           f"{STRUCT_INSTRUCTION}\n\n症状：{q}", ex.get("answer"))


def load_mtcmb(root: Path | None = None) -> list[Item]:
    root = root or DATA_DIR / "mtcmb"
    items: list[Item] = []
    for p in sorted(root.glob("*.jsonl")):
        items.extend(_mtcmb_file(p))
    return items


# ───────────────────────── validation / clusters ─────────────────────────

class DatasetError(ValueError):
    """The bank cannot be evaluated as loaded (duplicate ids, for instance)."""


def validate(items: list[Item]) -> list[dict]:
    """Problems that would silently corrupt a score, as `{id, problem}` records.

    A loader used to accept anything: two rows with the same id became two
    Items that `compare` folded into one; a gold of ``E`` on a four-option
    question, or ``"A B"`` on a single-answer one, loaded fine and could never
    be answered correctly by any model; a missing ``answer`` raised ``KeyError``
    and took the whole bench down. None of that was visible in a report.
    """
    problems: list[dict] = []
    seen: set[str] = set()
    for it in items:
        if it.id in seen:
            problems.append({"id": it.id, "problem": "duplicate_id"})
        seen.add(it.id)
        a = it.answer
        if a is None or a == "" or a == [] or a == {}:
            problems.append({"id": it.id, "problem": "missing_answer"})
            continue
        if it.kind == "mcq":
            if it.meta.get("answer_style") == "number":
                if not str(a).strip().isdigit():
                    problems.append({"id": it.id, "problem": "gold_not_a_number"})
            elif not re.fullmatch(r"[A-E]", str(a).strip().upper()):
                problems.append({"id": it.id, "problem": "gold_not_a_single_letter"})
            elif isinstance(it.options, dict) and str(a).strip().upper() not in it.options:
                problems.append({"id": it.id, "problem": "gold_not_in_options"})
        elif it.kind == "mcq_multi":
            letters = list(a) if isinstance(a, (list, tuple, set)) else [a]
            if not letters or any(not re.fullmatch(r"[A-E]", str(x).strip().upper()) for x in letters):
                problems.append({"id": it.id, "problem": "gold_not_letters"})
            elif isinstance(it.options, dict) and any(str(x).strip().upper() not in it.options
                                                       for x in letters):
                problems.append({"id": it.id, "problem": "gold_not_in_options"})
        elif it.kind == "struct" and not isinstance(a, dict):
            problems.append({"id": it.id, "problem": "gold_not_a_dict"})
    return problems


def _body(it: Item) -> str:
    return it.prompt.split("\n\n", 1)[-1].strip()


def share_duplicate_clusters(items: list[Item]) -> list[Item]:
    """Items in one bench with the same prompt body get one cluster id.

    TCMBench repeats a case under several task names (CVR:1-x is SDT:0-x with
    the same text), and MTCMB carries 39 exact repeats inside TCM_ED_A. A model
    answers the same question the same way, so those are one observation. The
    manifest counted them as separate clusters, which inflated the cluster
    count and narrowed every interval. The lowest id in the group lends its
    cluster to the rest; items that already share a cluster are left alone.
    """
    groups: dict[tuple[str, str], list[Item]] = {}
    for it in items:
        groups.setdefault((it.bench, _body(it)), []).append(it)
    for grp in groups.values():
        if len(grp) < 2:
            continue
        lead = min(grp, key=lambda i: i.id)
        for it in grp:
            if it.cluster != lead.cluster:
                it.meta = {**it.meta, "cluster_id": lead.cluster, "duplicate_of": lead.id}
    return items


# ───────────────────────── registry / perturbation ─────────────────────────

BENCHES = {"tcmbench-demo": load_tcmbench, "mtcmb": load_mtcmb}


def load(bench: str, tasks: Iterable[str] | None = None, limit: int | None = None,
         seed: int = 0, shuffle_options: bool = False, *, strict: bool = True) -> list[Item]:
    """Load a bench, validate it, and mark duplicate prompts as one cluster.

    With ``strict`` (the default) a duplicate id raises `DatasetError` and
    items whose gold cannot be scored are dropped with a warning on stderr.
    ``strict=False`` returns everything as loaded, which is what `manifest`
    uses so the problems can be written down.
    """
    if bench == "all":
        items = [it for fn in BENCHES.values() for it in fn()]
    else:
        items = BENCHES[bench]()
    items = share_duplicate_clusters(items)
    if strict:
        problems = validate(items)
        dup = [p["id"] for p in problems if p["problem"] == "duplicate_id"]
        if dup:
            raise DatasetError(f"{bench}: duplicate item ids {dup[:5]}"
                               f"{' …' if len(dup) > 5 else ''}")
        bad = {p["id"] for p in problems}
        if bad:
            print(f"warning: {bench}: {len(bad)} items dropped for unscorable gold "
                  f"(run `python -m tcm_eval manifest` for the list)", file=sys.stderr)
            items = [it for it in items if it.id not in bad]
    if tasks:
        want = set(tasks)
        items = [it for it in items if it.task in want]
    if shuffle_options:
        items = [perturb_shuffle(it, seed) for it in items]
    if limit:
        rnd = random.Random(seed)
        # stratified: keep the per-task mix, sample deterministically
        by_task: dict[str, list[Item]] = {}
        for it in items:
            by_task.setdefault(it.task, []).append(it)
        per = max(1, limit // max(1, len(by_task)))
        picked: list[Item] = []
        rest: list[Item] = []
        for t, lst in by_task.items():
            rnd.shuffle(lst)
            picked.extend(lst[:per])
            rest.extend(lst[per:])
        rnd.shuffle(rest)                       # top up so small benches don't shrink the slice
        items = (picked + rest)[:limit]
    return items


_OPT_LINE = re.compile(r"^([A-E])[．\.、]\s*(.+)$")


def perturb_shuffle(it: Item, seed: int = 0) -> Item:
    """Robustness probe: shuffle the option order and remap the gold letter.
    Only applies to MCQ items whose options are in `options` (MTCMB); TCMBench
    inline options are left untouched (they are already covered by SDT_shuffle)."""
    if it.kind != "mcq" or not isinstance(it.options, dict) or it.answer not in it.options:
        return it
    letters = list(it.options)
    vals = [it.options[k] for k in letters]
    rnd = random.Random(f"{seed}:{it.id}")
    perm = list(range(len(vals)))
    rnd.shuffle(perm)
    new_opts = {letters[i]: vals[perm[i]] for i in range(len(letters))}
    gold_val = it.options[it.answer]
    new_ans = next(k for k, v in new_opts.items() if v == gold_val)
    # Rebuild the stem by dropping the old option lines. v0.1 took only the
    # first line after the instruction, which silently truncated every
    # multi-line case body — so the "same question, shuffled options" probe was
    # really asking a shorter, different question, and the only contamination
    # signal the harness had was measuring nothing.
    head, _, rest = it.prompt.partition("\n\n")
    stem = "\n".join(ln for ln in rest.split("\n") if not _OPT_LINE.match(ln.strip())).rstrip()
    prompt = f"{head}\n\n{stem}\n" + "\n".join(f"{k}. {v}" for k, v in new_opts.items())
    return Item(it.id + "#shuf", it.bench, it.task, it.kind, prompt, new_ans, options=new_opts,
                # An item and its permutation are one observation, not two.
                meta={**it.meta, "perturbation": "shuffle", "orig_id": it.id,
                      "cluster_id": it.cluster})
