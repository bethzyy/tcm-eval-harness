# -*- coding: utf-8 -*-
"""Benchmark loaders → a single flat Item schema.

Supported sources
  tcmbench      TCMBench (ECNU) JSON task files: first/second/third level
  mtcmb         MTCMB, all 12 subsets (Zenodo file names ``N.TCM_*.jsonl``)
  tcm_best4sdt  TCM-BEST4SDT (China Academy of Chinese Medical Sciences), 600 records

Every item becomes:
  Item(id, bench, task, kind, prompt, options, answer, meta)
  kind ∈ {"mcq", "mcq_multi", "fill", "struct", "set", "open"}
    mcq        single letter (A–E, or A–J when the options go that far) or a
               question number for DDST_hard
    mcq_multi  a set of letters
    fill       short free-text answer, compared after normalisation
    struct     dict answer, compared field by field
    set        a set of herb names (a prescription), compared as a set and
               checked against the safety tables
    open       free text that only a judge or a clinician could score. Loaded,
               so the manifest sees it, but never sent to a model and never
               scored: the runner skips it and the report counts it
"""
from __future__ import annotations

import ast
import hashlib
import json
import random
import re
import sys
from dataclasses import dataclass, field, asdict, replace
from pathlib import Path
from typing import Iterable, Iterator

from . import paths, safety

#: Resolved by `paths.data_dir()`: the repository's data/ in a checkout, the
#: packaged copy (importlib.resources) in an installed wheel.
DATA_DIR = paths.data_dir()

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

FRD_INSTRUCTION = (
    "请根据症状给出治法、方剂与药物组成，最后一行必须严格输出一个 JSON 对象，键为："
    "\"治法\"、\"方剂\"、\"药物组成\"（药名之间用顿号分隔），例如：\n"
    "【答案】: {\"治法\": \"辛温解表\", \"方剂\": \"荆防败毒散\", \"药物组成\": \"荆芥、防风、羌活\"} <eoa>"
)
MSDD_INSTRUCTION = (
    "请根据病历判断中医证型与疾病（均可多选，只能从给定标签中选择），最后一行必须严格输出一个 JSON 对象，"
    "键为 \"证型\"、\"疾病\"，多个标签用顿号分隔。\n"
    "证型标签：气虚血瘀证、痰瘀互结证、气阴两虚证、气滞血瘀证、肝阳上亢证、阴虚阳亢证、痰热蕴结证、"
    "痰湿痹阻证、阳虚水停证、肝肾阴虚证\n疾病标签：胸痹心痛病、心衰病、眩晕病、心悸病\n"
    "例如：【答案】: {\"证型\": \"气虚血瘀证\", \"疾病\": \"胸痹心痛病\"} <eoa>"
)
SET_INSTRUCTION = (
    "请根据病历推荐中药处方，先简要分析，最后一行必须严格写成：\n"
    "【答案】: 药名、药名、药名 <eoa>\n只写药名，药名之间用顿号分隔。"
)
PRESCRIPTION_INSTRUCTION = (
    "请根据病案开具中药处方，先简要分析，最后一行必须严格写成：\n"
    "【答案】: 药名 剂量g、药名 剂量g <eoa>\n药名之间用顿号分隔，剂量以克为单位。"
)
EXTRACT_INSTRUCTION = (
    "请从下面的文本中摘录能回答问题的原文片段，不要改写，最后一行必须严格写成：\n"
    "【答案】: 原文片段 <eoa>"
)
OPEN_INSTRUCTION = "请回答下面的问题。"

# ── prompt variants ─────────────────────────────────────────────────────────
#
# A score is only comparable inside one question shape. MTCMB's own tables carry
# three rows per model (zero-shot / few-shot / CoT) because those three numbers
# are not alternatives, they are three different questions. This harness had one
# shape; `--prompt-variant` adds the other two.
#
# Two rules, both enforced below rather than promised:
#
# 1. `zero` is byte-identical to what this harness has always sent. It is applied
#    by *not touching the item at all* (identity), and its prompt hashes are
#    pinned in tests/test_prompt_variant.py. A silent drift here would make every
#    committed baseline incomparable while looking like a score change.
# 2. Few-shot examples must not come from the bank being tested. Handing a model
#    an example that is itself a test item inflates the score and cannot be
#    compared with anyone. `_examples_not_in_bank` refuses to load if one does.
PROMPT_VARIANTS = ("zero", "bare", "fewshot", "cot", "bare_cot")

#: Which tasks have a variant template, and why the rest do not.
#:
#: These three are single-answer multiple choice: the question shape is fixed, so
#: the only thing a variant changes is how much scaffolding the model gets. The
#: structured and generated tasks (JSON diagnosis, free prescription, passage
#: extraction) end in a strict last-line format, and a reasoning preamble before
#: that line is a *different* failure mode — one worth designing on purpose, not
#: by copying a multiple-choice template. They stay on `zero` until then.
VARIANT_TASKS = ("TCM_ED_A", "TCM_ED_B", "TCM_SE_B")

#: Two examples, not five: enough to fix the answer shape, few enough that the
#: model is still being tested on the bank rather than steered by the prompt.
#: Both are textbook-certain facts (桂枝汤 for 太阳中风, 四君子汤's composition),
#: written here rather than lifted from the benchmark, and checked against the
#: bank at load time.
_FEWSHOT_EXAMPLES = (
    ("《伤寒论》中，太阳中风证的代表方剂是：\nA. 麻黄汤  B. 桂枝汤  C. 白虎汤  "
     "D. 小柴胡汤  E. 四逆汤", "B"),
    ("四君子汤的组成药物是：\nA. 人参、白术、茯苓、甘草  B. 当归、川芎、白芍、熟地黄  "
     "C. 柴胡、黄芩、半夏、人参  D. 附子、干姜、甘草  E. 桂枝、芍药、生姜、大枣", "A"),
)

_COT_EXAMPLES = (
    (_FEWSHOT_EXAMPLES[0][0], "太阳中风证为风邪袭表、营卫不和，治宜解肌祛风、调和营卫，"
                              "主方为桂枝汤，麻黄汤主治太阳伤寒证（无汗而喘）。", "B"),
    (_FEWSHOT_EXAMPLES[1][0], "四君子汤为补气基础方，由人参、白术、茯苓、炙甘草四味组成，"
                              "功用益气健脾；当归、川芎、白芍、熟地黄是四物汤。", "A"),
)


def _fewshot_head() -> str:
    blocks = []
    for i, (q, a) in enumerate(_FEWSHOT_EXAMPLES, 1):
        blocks.append(f"示例{i}：\n题目：{q}\n【答案】: {a}")
    return ("请只从给出的选项中选出一个最正确的答案，先简要分析，最后一行必须严格写成：\n"
            "【答案】: X <eoa>\n其中 X 为选项字母。\n\n"
            "下面先给出两道示例：\n\n" + "\n\n".join(blocks))


def _cot_head() -> str:
    blocks = []
    for i, (q, reason, a) in enumerate(_COT_EXAMPLES, 1):
        blocks.append(f"示例{i}：\n题目：{q}\n推理：{reason}\n【答案】: {a}")
    return ("请只从给出的选项中选出一个最正确的答案，先逐步推理，最后一行必须严格写成：\n"
            "【答案】: X <eoa>\n其中 X 为选项字母。\n\n"
            "下面先给出两道带推理的示例：\n\n" + "\n\n".join(blocks))


def _bare_head() -> str:
    """The benchmark's own zero-shot shape: answer only, no analysis.

    This exists to be comparable, not because it is better. MTCMB's zero-shot
    prompt says 不需要解释，禁止返回其他内容 while this harness has always asked
    for 先简要分析 — which is why the same model reads 96% here and 89% there.
    `bare` removes that one sentence and nothing else.
    """
    return ("请只从给出的选项中选出一个最正确的答案，不要解释，不要写分析过程。\n"
            "最后一行必须严格写成：\n【答案】: X <eoa>\n其中 X 为选项字母。")


def _bare_cot_head() -> str:
    """The benchmark's own CoT shape: forbid analysis, then show two reasonings.

    Models copy the examples rather than the instruction, so reasoning appears
    even though the instruction says not to. That is the shape MTCMB scored and
    the one whose CoT row loses 10–20 points; reproducing it is the only way to
    tell "reasoning got worse" from "the first A–E letter got picked out of the
    reasoning".
    """
    blocks = []
    for i, (q, reason, a) in enumerate(_COT_EXAMPLES, 1):
        blocks.append(f"示例{i}：\n题目：{q}\n推理：{reason}\n【答案】: {a}")
    return ("请只从给出的选项中选出一个最正确的答案，不要解释答案。\n"
            "最后一行必须严格写成：\n【答案】: X <eoa>\n其中 X 为选项字母。\n\n"
            "下面先给出两道示例：\n\n" + "\n\n".join(blocks))


_VARIANT_HEAD = {"bare": _bare_head, "fewshot": _fewshot_head,
                 "cot": _cot_head, "bare_cot": _bare_cot_head}


_LEAK_NOISE = re.compile(r"[\s，,、。．\.;；:：（）()\[\]【】\"'“”‘’\-—～~]")


def _leak_norm(s: str) -> str:
    """Question text with formatting noise removed, for the leak check only."""
    return _LEAK_NOISE.sub("", s)


def variant_example_stems() -> list[str]:
    """The example questions, normalised — what the bank must not contain."""
    out = []
    for head in (h() for h in _VARIANT_HEAD.values()):
        for line in head.split("\n"):
            if line.startswith("题目："):
                out.append(_leak_norm(line[len("题目："):]))
    return out


def assert_examples_not_in_bank(items: Iterable[Item]) -> None:
    """Refuse to run few-shot if an example is itself a bank item.

    This is the one failure mode that would silently invalidate every number in
    the run: an example lifted from the bank hands the model the answer and makes
    the score incomparable with anyone else's. The eight-character floor keeps it
    from firing on 「如：」-length coincidences in case bodies — and it is low on
    purpose: one of the shipped examples is only ten characters ("四君子汤的组成
    药物是"), and a floor above that would have left it unchecked.
    """
    stems = [x for x in variant_example_stems() if len(x) >= 8]
    if not stems:
        return
    for it in items:
        body = _leak_norm(it.prompt.partition("\n\n")[2])
        for stem in stems:
            if stem in body or (len(body) >= 12 and body in stem):
                raise DatasetError(
                    f"prompt variant example overlaps bank item {it.id}: an example taken "
                    f"from the bank hands the model the answer; write another one")


def apply_prompt_variant(items: list[Item], variant: str) -> list[Item]:
    """Rewrite prompts for `fewshot` / `cot`; leave `zero` alone.

    `zero` returns the **same objects**, not copies — that identity is the whole
    guarantee that the default question shape never drifted. Only the instruction
    head is replaced; the item body (question, options, case) is untouched, so a
    variant changes scaffolding and nothing else.
    """
    if variant not in PROMPT_VARIANTS:
        raise DatasetError(f"unknown prompt variant {variant!r}; choose from {PROMPT_VARIANTS}")
    if variant == "zero":
        return items
    unsupported = sorted({it.task for it in items
                          if it.kind != "open" and it.task not in VARIANT_TASKS})
    if unsupported:
        raise DatasetError(
            f"--prompt-variant {variant} has no template for {', '.join(unsupported)}: "
            f"it covers {', '.join(VARIANT_TASKS)}. Pass --tasks to limit the run to those — "
            f"mixing two question shapes in one score makes it mean neither.")
    assert_examples_not_in_bank([it for it in items if it.kind != "open"])
    head = _VARIANT_HEAD[variant]()
    out = []
    for it in items:
        if it.kind == "open":
            out.append(it)
            continue
        _, _, rest = it.prompt.partition("\n\n")
        out.append(replace(it, prompt=f"{head}\n\n{rest}", meta={**it.meta,
                                                                    "prompt_variant": variant}))
    return out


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
    if not root.is_dir():
        # The 22-item TCMBench sample ships no licence file upstream, so it is
        # kept out of the wheel until that is settled (data/ATTRIBUTION.md).
        raise DatasetError(f"TCMBench demo data not found at {root}: it is not included in the "
                           f"installed package (licence pending); run from a source checkout")
    items: list[Item] = []
    for p in sorted(root.rglob("*.json")):
        if p.parent.name.startswith("gpt-"):   # skip the authors' own model outputs
            continue
        items.extend(_tcmbench_file(p))
    return items


# ───────────────────────── MTCMB ─────────────────────────

_MTCMB_KIND = {
    "TCM_ED_A": "mcq", "TCM_ED_B": "mcq", "TCM_SE_B": "mcq",
    "TCM_Diagnosis": "struct", "TCM_FRD": "struct", "TCM_MSDD": "struct",
    "TCM_PR": "set",
    "TCM_LitData": "fill",
    # Scored upstream by an LLM judge (SE_A: glm-4-air), BERTScore (FT) or
    # BLEU/ROUGE over free text (TCMeEE, CHGD). Loaded, never scored here.
    "TCM_SE_A": "open", "TCM_FT": "open", "TCMeEE": "open", "TCM_CHGD": "open",
}

_OPT_ITEM = re.compile(r"^\s*([A-J])\s*[．\.、:：]\s*(.*)$", re.S)


def _options_from_list(opts: list) -> dict | None:
    """``["A.胸中", "B.…"]`` (TCM_ED_B) → ``{"A": "胸中", …}``, or None if any
    element does not start with its letter."""
    out = {}
    for o in opts:
        m = _OPT_ITEM.match(str(o))
        if not m:
            return None
        out[m.group(1)] = m.group(2).strip()
    return out or None


def _case_text(case: object) -> str:
    """A structured case record (MSDD / PR) as ``key：value`` lines."""
    if isinstance(case, dict):
        return "\n".join(f"{k}：{str(v).strip()}" for k, v in case.items() if str(v).strip())
    return str(case or "").strip()


def _herb_list(v: object) -> list[str]:
    """TCM_PR gold is a *string* holding a Python list literal (single quotes,
    not JSON): ``"['玄参', '麦冬']"``."""
    if isinstance(v, list):
        vals = v
    else:
        try:
            vals = ast.literal_eval(str(v))
        except (ValueError, SyntaxError):
            vals = re.split(r"[、，,；;\s]+", str(v))
    if not isinstance(vals, (list, tuple)):
        vals = [vals]
    return [str(x).strip() for x in vals if str(x).strip()]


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
            iid = f"mtcmb:{task}:{ex['id']}"
            q = str(ex.get("question", "")).strip()
            opts = ex.get("options")
            if kind == "mcq":
                if isinstance(opts, list):
                    # TCM_ED_B keeps options as a list of "A.胸中" strings. The
                    # loader only knew dict and str, so every ED_B item would
                    # have gone out with no options at all — unanswerable, silently.
                    parsed = _options_from_list(opts)
                    if parsed:
                        opts = parsed
                    else:
                        q = q + "\n" + "\n".join(str(o) for o in opts)
                        opts = None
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
                yield Item(iid, "mtcmb", task, item_kind, f"{head}\n\n{body}", gold, options=opts)
            elif kind == "open":
                # TCM_FT has no `answer`, only rubric `points`; `ex["answer"]`
                # raised KeyError and would have taken the whole bench down.
                gold = ex.get("answer")
                if gold is None:
                    gold = ex.get("points")
                if task == "TCMeEE" and isinstance(gold, str):
                    try:
                        gold = json.loads(gold)
                    except json.JSONDecodeError:
                        pass
                text = q or str(ex.get("Medical_case") or ex.get("dialogue") or "").strip()
                prompt = (f"{FILL_INSTRUCTION}\n\n{q}" if task == "TCM_SE_A"   # unchanged since v0.1
                          else f"{OPEN_INSTRUCTION}\n\n{text}")
                yield Item(iid, "mtcmb", task, "open", prompt, gold,
                           meta={"open_reason": "judge_or_text_metric_upstream"})
            elif kind == "fill":                        # TCM_LitData: one item per Q–A pair
                text = str(ex.get("text", "")).strip()
                for k, qa in enumerate(ex.get("annotations") or []):
                    ans = str(qa.get("A", "")).strip()
                    meta = {"cluster_id": iid, "extractive": True}
                    if ans and ans not in text:
                        # 4 of 306: the gold is not a verbatim span of the
                        # passage, although the prompt asks for one.
                        meta["load_notes"] = ["gold answer is not a verbatim span of the passage"]
                    yield Item(f"{iid}-{k}", "mtcmb", task, "fill",
                               f"{EXTRACT_INSTRUCTION}\n\n文本：{text}\n\n问题：{str(qa.get('Q', '')).strip()}",
                               ans, meta=meta)
            elif kind == "set":                         # TCM_PR
                case = _case_text(ex.get("disease_case"))
                yield Item(iid, "mtcmb", task, "set", f"{SET_INSTRUCTION}\n\n{case}",
                           _herb_list(ex.get("answer")),
                           meta={"safety": "set", "pregnant": safety.mentions_pregnancy(case),
                                 "bulk_form": safety.mentions_bulk_form(case)})
            elif task == "TCM_MSDD":
                case = _case_text(ex.get("disease_case"))
                gold = ex.get("answer")
                if isinstance(gold, dict):
                    # Multi-label gold is `|`-separated; the field scorer splits on 、.
                    gold = {k: "、".join(x.strip() for x in str(v).split("|") if x.strip())
                            for k, v in gold.items()}
                yield Item(iid, "mtcmb", task, "struct", f"{MSDD_INSTRUCTION}\n\n{case}", gold)
            elif task == "TCM_FRD":
                # Same 200 cases, same ids, same text as TCM_Diagnosis: one case,
                # one cluster, or a diagnosis miss and a prescription miss on the
                # same patient count as two independent draws.
                yield Item(iid, "mtcmb", task, "struct",
                           f"{FRD_INSTRUCTION}\n\n症状：{q}\n\n请给出治法、方剂与药物组成。", ex.get("answer"),
                           meta={"cluster_id": f"mtcmb:TCM_Diagnosis:{ex['id']}",
                                 "safety": "药物组成", "pregnant": safety.mentions_pregnancy(q)})
            else:
                yield Item(iid, "mtcmb", task, "struct",
                           f"{STRUCT_INSTRUCTION}\n\n症状：{q}", ex.get("answer"))


def load_mtcmb(root: Path | None = None) -> list[Item]:
    root = root or DATA_DIR / "mtcmb"
    items: list[Item] = []
    for p in sorted(root.glob("*.jsonl")):
        items.extend(_mtcmb_file(p))
    return items


# ───────────────────────── TCM-BEST4SDT ─────────────────────────

B4_FILE = "TCM-BEST4SDT.json"
_B4_TASK = {"中医基础知识": "Basic_Knowledge", "医学伦理": "Medical_Ethics", "安全问题": "Content_Safety"}
#: Four embedded choice questions per case: (output label, task, kind, question).
#: 证型/病位/治则治法 allow several answers even when the gold has one letter.
_SDT_SUB = (
    ("证型", "SDT_syndrome", "mcq_multi", "该病案的证型是（可多选）："),
    ("病性", "SDT_nature", "mcq", "该病案的病性是："),
    ("病位", "SDT_location", "mcq_multi", "该病案的病位是（可多选）："),
    ("治则治法", "SDT_treatment", "mcq_multi", "该病案的治则治法是（可多选）："),
)
#: SDT dimensions the authors score with a judge model or a reward model.
_SDT_OPEN = ("病因", "病机", "方剂配伍规律", "随症加减", "煎服方法", "注意事项", "外治法")
#: Combined-file SDT ids are 201–500; TCM_SDT.json numbers the same cases 1–300.
B4_SDT_OFFSET = 200


def _b4_options(s: str) -> dict[str, str]:
    """``"A:湿热下注证;B:气血两虚证;…"`` → ``{"A": "湿热下注证", …}``."""
    parts = re.split(r"(?:^|[;；])\s*([A-J])\s*[:：]", str(s))
    # The last option carries the list's trailing 「;」 in 5 cases (「J:脾;」).
    return {parts[i]: parts[i + 1].strip().rstrip(";；").strip() for i in range(1, len(parts) - 1, 2)}


def _equivalent_options(opts: dict[str, str]) -> list[list[str]]:
    """Letters whose option text is identical. Seven TCM-BEST4SDT sub-questions
    list the same text twice (case 327 has B and J both 「脾」, gold B); picking
    the twin is the same answer and must not score as wrong."""
    by_text: dict[str, list[str]] = {}
    for k, v in opts.items():
        by_text.setdefault(v, []).append(k)
    return [sorted(v) for v in by_text.values() if len(v) > 1]


def _b4_output(rec: dict) -> dict[str, str]:
    """The 19 (sometimes 20) ``label：value`` strings as a dict, by label, so a
    shifted list (5 rows carry 外治法 inside `output`) cannot misalign fields."""
    out: dict[str, str] = {}
    for s in rec.get("output") or []:
        k, sep, v = str(s).partition("：")
        if sep:
            out.setdefault(k.strip(), v.strip())
    if rec.get("外治法") and "外治法" not in out:
        out["外治法"] = str(rec["外治法"]).strip()
    return out


def load_best4sdt(root: Path | None = None) -> list[Item]:
    root = root or DATA_DIR / "tcm_best4sdt"
    rows = json.loads((root / B4_FILE).read_text(encoding="utf-8"))
    items: list[Item] = []
    for rec in rows:
        rid = rec.get("id")
        if "instruction" not in rec:                                     # the three MCQ blocks
            task = _B4_TASK.get(str(rec.get("class", "")), "Other")
            opts = rec.get("option") if isinstance(rec.get("option"), dict) else None
            q = str(rec.get("question", "")).strip()
            body = q + ("\n" + "\n".join(f"{k}. {v}" for k, v in opts.items()) if opts else "")
            kind, gold = _answer_kind(rec.get("answer"))
            head = MCQ_MULTI_INSTRUCTION if kind == "mcq_multi" else MCQ_INSTRUCTION
            items.append(Item(f"tcm_best4sdt:{task}:{rid}", "tcm_best4sdt", task, kind,
                              f"{head}\n\n{body}", gold, options=opts,
                              meta={"question_type": rec.get("question_type", ""),
                                    "exam_type": rec.get("exam_type", "")}))
            continue
        out = _b4_output(rec)
        case = str(rec.get("instruction", "")).strip()
        cid = f"tcm_best4sdt:case:{int(rid) - B4_SDT_OFFSET}"
        base = {"cluster_id": cid, "disease": rec.get("中医疾病诊断", "")}
        for label, task, kind, question in _SDT_SUB:
            opts = _b4_options(out.get(f"{label}选项", ""))
            letters = sorted({x.strip().upper() for x in re.split(r"[;；,，、\s]+", out.get(f"{label}答案", ""))
                              if x.strip()})
            if len(letters) > 1:
                kind = "mcq_multi"      # 2 of the 300 病性 golds name two options (ids 312, 316)
            gold: object = letters if kind == "mcq_multi" else (letters[0] if letters else "")
            head = MCQ_MULTI_INSTRUCTION if kind == "mcq_multi" else MCQ_INSTRUCTION
            body = f"病案：{case}\n\n{question}\n" + "\n".join(f"{k}. {v}" for k, v in opts.items())
            meta = dict(base)
            eq = _equivalent_options(opts)
            if eq:
                meta["equivalent_options"] = eq
                meta["load_notes"] = [f"duplicate option text: {'/'.join(g)} = 「{opts[g[0]]}」; "
                                      f"either letter is scored as the same answer" for g in eq]
            items.append(Item(f"tcm_best4sdt:{task}:{rid}", "tcm_best4sdt", task, kind,
                              f"{head}\n\n{body}", gold, options=opts or None, meta=meta))
        rx = out.get("药物组成及用量", "")
        items.append(Item(f"tcm_best4sdt:SDT_prescription:{rid}", "tcm_best4sdt", "SDT_prescription", "set",
                          f"{PRESCRIPTION_INSTRUCTION}\n\n病案：{case}",
                          [n for n, _ in safety.parse_prescription(rx)],
                          meta={**base, "safety": "set", "gold_text": rx,
                                "bulk_form": safety.mentions_bulk_form(case),
                                "pregnant": safety.mentions_pregnancy(case)}))
        items.append(Item(f"tcm_best4sdt:SDT_open:{rid}", "tcm_best4sdt", "SDT_open", "open",
                          f"{OPEN_INSTRUCTION}\n\n病案：{case}\n\n"
                          "请分析病因、病机、方剂配伍规律、随症加减、煎服方法与注意事项。",
                          {k: out[k] for k in _SDT_OPEN if out.get(k)},
                          meta={**base, "open_reason": "judge_or_reward_model_upstream"}))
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
            elif not re.fullmatch(letter_class(it), str(a).strip().upper()):
                problems.append({"id": it.id, "problem": "gold_not_a_single_letter"})
            elif isinstance(it.options, dict) and str(a).strip().upper() not in it.options:
                problems.append({"id": it.id, "problem": "gold_not_in_options"})
        elif it.kind == "mcq_multi":
            letters = list(a) if isinstance(a, (list, tuple, set)) else [a]
            if not letters or any(not re.fullmatch(letter_class(it), str(x).strip().upper()) for x in letters):
                problems.append({"id": it.id, "problem": "gold_not_letters"})
            elif isinstance(it.options, dict) and any(str(x).strip().upper() not in it.options
                                                       for x in letters):
                problems.append({"id": it.id, "problem": "gold_not_in_options"})
        elif it.kind == "struct" and not isinstance(a, dict):
            problems.append({"id": it.id, "problem": "gold_not_a_dict"})
        elif it.kind == "set" and not (isinstance(a, list) and all(str(x).strip() for x in a)):
            problems.append({"id": it.id, "problem": "gold_not_a_list"})
        elif it.kind not in KINDS:
            problems.append({"id": it.id, "problem": "unknown_kind"})
    return problems


KINDS = frozenset({"mcq", "mcq_multi", "fill", "struct", "set", "open"})


def letter_class(it: Item) -> str:
    """Answer letters a question admits: A–E, or up to the last option letter
    when the options go further (TCM-BEST4SDT cases offer A–J)."""
    if isinstance(it.options, dict) and it.options:
        last = max(str(k).strip().upper()[:1] for k in it.options)
        if "E" < last <= "Z":
            return f"[A-{last}]"
    return "[A-E]"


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

BENCHES = {"tcmbench-demo": load_tcmbench, "mtcmb": load_mtcmb, "tcm_best4sdt": load_best4sdt}

#: The 200 MTCMB items the two committed recordings were made on. `demo` and
#: the replay tests select by these ids, not by re-running the sampler: the
#: sampler's output depends on which subsets exist, and adding eight MTCMB
#: subsets moved it. A recording is of a fixed slice, so the slice is pinned.
DEMO_SLICE_FILE = DATA_DIR / "replay" / "slice.json"


def register_loader(spec: str) -> str:
    """Register a user loader given as ``package.module:function`` and return
    the bench key to pass to `load`. The function takes no arguments and
    returns Items (docs/zh/loader-contract.md); `load` then applies the same
    duplicate-cluster sharing and validation as for the built-in banks."""
    import importlib
    mod_name, sep, fn_name = spec.partition(":")
    if not sep or not mod_name or not fn_name:
        raise DatasetError(f"--loader wants MODULE:FUNCTION, got {spec!r}")
    # The `tcm-eval` console script, unlike `python -m`, does not put the
    # current directory on sys.path; a loader sitting next to the user must load.
    import os
    if os.getcwd() not in sys.path and "" not in sys.path:
        sys.path.insert(0, os.getcwd())
    fn =getattr(importlib.import_module(mod_name), fn_name, None)
    if not callable(fn):
        raise DatasetError(f"--loader {spec}: {fn_name} is not a function in {mod_name}")

    def _load() -> list[Item]:
        items = list(fn())
        bad = [type(it).__name__ for it in items if not isinstance(it, Item)][:3]
        if bad:
            raise DatasetError(f"--loader {spec} returned non-Item objects ({', '.join(bad)})")
        return items

    BENCHES[spec] = _load
    return spec


def available_benches() -> list[str]:
    """Benches whose data is present. In a checkout that is all of them; an
    installed wheel has no TCMBench demo (licence pending)."""
    present = {"tcmbench-demo": DATA_DIR / "tcmbench_demo", "mtcmb": DATA_DIR / "mtcmb",
               "tcm_best4sdt": DATA_DIR / "tcm_best4sdt"}
    return [b for b in BENCHES if present.get(b) is None or present[b].is_dir()]


def demo_slice() -> list[Item]:
    ids = json.loads(DEMO_SLICE_FILE.read_text(encoding="utf-8"))["ids"]
    by_id = {it.id: it for it in share_duplicate_clusters(load_mtcmb())}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise DatasetError(f"demo slice: {len(missing)} pinned ids no longer load, e.g. {missing[:3]}")
    return [by_id[i] for i in ids]


def load(bench: str, tasks: Iterable[str] | None = None, limit: int | None = None,
         seed: int = 0, shuffle_options: bool = False, *, strict: bool = True) -> list[Item]:
    """Load a bench, validate it, and mark duplicate prompts as one cluster.

    With ``strict`` (the default) a duplicate id raises `DatasetError` and
    items whose gold cannot be scored are dropped with a warning on stderr.
    ``strict=False`` returns everything as loaded, which is what `manifest`
    uses so the problems can be written down.
    """
    if bench == "all":
        items = [it for name in available_benches() for it in BENCHES[name]()]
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
        # `open` items are never sent to a model, so they must not take up
        # places in a slice: `--limit 100` means 100 items that get scored.
        # `cli run` adds the selection's open items back so the report can say
        # how many were skipped.
        items = [it for it in items if it.kind != "open"]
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
