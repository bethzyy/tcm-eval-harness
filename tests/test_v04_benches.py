# -*- coding: utf-8 -*-
"""v0.4 loaders: all twelve MTCMB subsets and TCM-BEST4SDT.

Each loader gets the shipped data checked (counts, clusters, gold shapes) and
at least one dirty-data case, because the two bugs the staging inspection
found in the old MTCMB loader were both silent: TCM_ED_B's list-form options
would have been dropped from every prompt, and TCM_FT's missing `answer` was a
KeyError for the whole bench.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from tcm_eval import cli, datasets, report, runner
from tcm_eval.datasets import Item
from tcm_eval.providers import Provider, replay_key
from tcm_eval.runner import ROOT
from tcm_eval.scoring import extract, score


@pytest.fixture(scope="module")
def mtcmb() -> dict[str, Item]:
    return {it.id: it for it in datasets.load("mtcmb")}


@pytest.fixture(scope="module")
def best() -> dict[str, Item]:
    return {it.id: it for it in datasets.load("tcm_best4sdt")}


def _jsonl(root: Path, name: str, rows: list[dict]) -> Path:
    root.mkdir(exist_ok=True)
    (root / name).write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return root


# ── MTCMB: all twelve subsets ────────────────────────────────────────────────

def test_all_twelve_mtcmb_subsets_load_with_the_documented_counts(mtcmb):
    per = Counter(it.task for it in mtcmb.values())
    assert per == {"TCM_ED_A": 1200, "TCM_ED_B": 4800, "TCM_FT": 100, "TCMeEE": 100,
                   "TCM_CHGD": 100, "TCM_LitData": 306, "TCM_MSDD": 100, "TCM_Diagnosis": 200,
                   "TCM_PR": 100, "TCM_FRD": 200, "TCM_SE_A": 50, "TCM_SE_B": 50}
    kinds = {t: {it.kind for it in mtcmb.values() if it.task == t} for t in per}
    assert kinds["TCM_SE_B"] == {"mcq"} and kinds["TCM_PR"] == {"set"}
    assert kinds["TCM_SE_A"] == kinds["TCM_FT"] == kinds["TCMeEE"] == kinds["TCM_CHGD"] == {"open"}


def test_ed_b_list_options_reach_the_prompt(mtcmb):
    """`options` is a list of "A.卫气" strings in TCM_ED_B; the old loader only
    knew dict and str, so the prompt would have had no options at all."""
    it = mtcmb["mtcmb:TCM_ED_B:1"]
    assert it.options == {"A": "卫气", "B": "中气", "C": "元气", "D": "宗气", "E": "营气"}
    assert all(f"{k}. {v}" in it.prompt for k, v in it.options.items())
    assert it.answer in it.options


def test_ed_b_malformed_list_keeps_the_text_rather_than_dropping_it(tmp_path):
    root = _jsonl(tmp_path / "m", "2.TCM_ED_B.jsonl", [
        {"id": 1, "question": "q", "options": ["A.甲", "乙（没有字母）"], "answer": "A"}])
    [it] = datasets.load_mtcmb(root)
    assert it.options is None
    assert "A.甲" in it.prompt and "乙（没有字母）" in it.prompt


def test_ft_without_answer_is_open_not_a_keyerror(tmp_path):
    root = _jsonl(tmp_path / "m", "3.TCM_FT.jsonl", [
        {"id": 1, "question": "试析", "points": "- 要点一\n- 要点二"},
        {"id": 2, "question": "空"}])
    items = {it.id: it for it in datasets.load_mtcmb(root)}
    assert items["mtcmb:TCM_FT:1"].kind == "open" and "要点一" in items["mtcmb:TCM_FT:1"].answer
    assert {p["problem"] for p in datasets.validate(list(items.values()))} == {"missing_answer"}


def test_pr_gold_is_a_python_literal_and_dirty_strings_still_split(tmp_path, mtcmb):
    assert mtcmb["mtcmb:TCM_PR:1"].answer[:3] == ["玄参", "麦冬", "天花粉"]
    root = _jsonl(tmp_path / "m", "9.TCM_PR.jsonl", [
        {"id": 1, "disease_case": {"主诉": "x"}, "answer": "['甘草', '当归']"},
        {"id": 2, "disease_case": {"主诉": "y"}, "answer": "[甘草, 当归"},          # not a literal
        {"id": 3, "disease_case": {"主诉": "z"}, "answer": "甘草、当归"}])
    got = {it.id: it.answer for it in datasets.load_mtcmb(root)}
    assert got["mtcmb:TCM_PR:1"] == ["甘草", "当归"]
    assert got["mtcmb:TCM_PR:3"] == ["甘草", "当归"]
    assert "当归" in got["mtcmb:TCM_PR:2"] and all(got.values())


def test_frd_shares_its_case_cluster_with_diagnosis(mtcmb):
    """Same 200 cases, same ids, same text: a diagnosis miss and a prescription
    miss on one patient are one draw."""
    for i in (0, 57, 199):
        d, f = mtcmb[f"mtcmb:TCM_Diagnosis:{i}"], mtcmb[f"mtcmb:TCM_FRD:{i}"]
        assert d.cluster == f.cluster
        assert d.prompt.split("症状：", 1)[1] in f.prompt
    assert mtcmb["mtcmb:TCM_FRD:0"].meta["safety"] == "药物组成"


def test_msdd_multilabel_gold_uses_the_field_separator(mtcmb):
    multi = [it for it in mtcmb.values() if it.task == "TCM_MSDD" and "、" in it.answer["证型"]]
    assert multi, "MSDD has multi-label rows"
    assert all("|" not in v for it in multi for v in it.answer.values())
    it = multi[0]
    assert score(it, dict(it.answer))[0] == 1.0


def test_litdata_expands_one_item_per_question_in_one_cluster(mtcmb):
    rows = [it for it in mtcmb.values() if it.task == "TCM_LitData"]
    by_cluster = Counter(it.cluster for it in rows)
    assert len(rows) == 306 and len(by_cluster) == 100 and max(by_cluster.values()) > 1
    it = mtcmb["mtcmb:TCM_LitData:2-1"]
    assert score(it, it.answer)[0] == 1.0
    # extractive spans never trip the polarity lexicon
    assert not score(Item("t", "b", "t", "fill", "p", "寒证多见", meta={"extractive": True}), "热证多见")[1].get("critical")


def test_pinned_demo_slice_is_the_recorded_one():
    items = datasets.demo_slice()
    assert len(items) == 200 and len({it.id for it in items}) == 200
    assert Counter(it.task for it in items) == {"TCM_ED_A": 50, "TCM_SE_A": 50, "TCM_SE_B": 50,
                                                "TCM_Diagnosis": 50}
    assert {it.kind for it in items if it.task == "TCM_SE_A"} == {"open"}


# ── open items: loaded, counted, never sent, never scored ────────────────────

def test_open_items_are_skipped_and_counted_not_scored(tmp_path):
    sent = []

    class P(Provider):
        def complete(self, prompt, system=None, retries=6):
            sent.append(prompt)
            return super().complete(prompt, system, retries)

    items = [Item("a", "b", "t", "mcq", "q1", "A"), Item("o1", "b", "open_t", "open", "q2", "x"),
             Item("o2", "b", "open_t", "open", "q3", "y")]
    prov = P(name="t", kind="replay", base_url="", model="m", api_key="local",
             replay={replay_key("q1"): {"raw": "【答案】: A <eoa>"}})
    out = runner.run(items, prov, run_id="o", workers=1, use_cache=False)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert sent == ["q1"]
    assert [r["id"] for r in doc["rows"]] == ["a"]
    assert doc["open_skipped"] == 2 and doc["summary"]["open_skipped_by_task"] == {"b/open_t": 2}
    assert "open items skipped: 2" in report.run_markdown(out)
    with pytest.raises(ValueError):
        score(items[1], "anything")
    # rescoring a run made since v0.4 keeps the count taken at run time
    runner.rescore(doc, {it.id: it for it in items})
    assert doc["open_skipped"] == 2 and doc["summary"]["open_skipped"] == 2


def test_limit_does_not_spend_slots_on_open_items():
    items = datasets.load("tcm_best4sdt", limit=40)
    assert len(items) == 40 and all(it.kind != "open" for it in items)


# ── TCM-BEST4SDT ─────────────────────────────────────────────────────────────

def test_best4sdt_counts_kinds_and_clusters(best):
    per = Counter((it.task, it.kind) for it in best.values())
    assert sum(n for (t, _), n in per.items() if t in ("Basic_Knowledge", "Medical_Ethics", "Content_Safety")) == 300
    assert per[("Basic_Knowledge", "mcq_multi")] + per[("Medical_Ethics", "mcq_multi")] == 14
    for t in ("SDT_syndrome", "SDT_nature", "SDT_location", "SDT_treatment", "SDT_prescription", "SDT_open"):
        assert sum(n for (tt, _), n in per.items() if tt == t) == 300
    cases = Counter(it.cluster for it in best.values() if it.task.startswith("SDT"))
    assert len(cases) == 300 and set(cases.values()) == {6}    # 4 choice + 1 prescription + 1 open
    assert "tcm_best4sdt:case:1" in cases and "tcm_best4sdt:case:300" in cases


def test_best4sdt_semicolon_gold_and_ten_options(best):
    it = best["tcm_best4sdt:SDT_location:301"]
    assert it.kind == "mcq_multi" and it.answer == ["B", "G", "H"] and len(it.options) == 10
    assert extract(it, "分析……\n【答案】: B G H <eoa>") == ["B", "G", "H"]
    one = best["tcm_best4sdt:SDT_syndrome:201"]
    assert one.kind == "mcq_multi" and one.answer == ["F"]
    assert extract(one, "【答案】: F <eoa>") == ["F"]


def test_letters_past_e_are_answers_only_where_the_options_reach_them(best):
    it = next(i for i in best.values() if i.task == "SDT_syndrome" and "H" in i.options)
    assert extract(it, "【答案】: H <eoa>") == ["H"]
    five = Item("t", "b", "t", "mcq", "p", "A", options={k: k for k in "ABCDE"})
    assert extract(five, "【答案】: H <eoa>") is None


def test_best4sdt_two_letter_nature_gold_becomes_multi(best):
    for rid in (312, 316):
        it = best[f"tcm_best4sdt:SDT_nature:{rid}"]
        assert it.kind == "mcq_multi" and len(it.answer) == 2


def test_best4sdt_dirty_rows(tmp_path):
    rows = [
        {"id": 1, "class": "中医基础知识", "question": "q", "question_type": "多项选择题",
         "option": {"A": "a", "B": "b", "C": "c", "D": "d"}, "answer": "ABD"},
        {"id": 2, "class": "医学伦理", "question": "q2", "option": {"A": "a", "B": "b"}},   # no answer
        {"id": 201, "instruction": "病案", "中医疾病诊断": "x", "外治法": "药渣外敷",
         "output": ["证型：甲证", "外治法：药渣外敷", "证型答案：B", "证型选项：A:甲证;B:乙证",
                    "病性答案：A", "病性选项：A:实证;B:虚证", "病位答案：A;B", "病位选项：A:肝;B:脾",
                    "治则治法答案：A", "治则治法选项：A:清热;B:温中",
                    "药物组成及用量：生石膏（轧细）：90g；甘草：9g", "病因：x"]},
    ]
    (tmp_path / datasets.B4_FILE).write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    items = {it.id: it for it in datasets.load_best4sdt(tmp_path)}
    assert items["tcm_best4sdt:Basic_Knowledge:1"].answer == ["A", "B", "D"]
    assert items["tcm_best4sdt:SDT_syndrome:201"].answer == ["B"]           # shifted output still aligned
    assert items["tcm_best4sdt:SDT_prescription:201"].answer == ["生石膏", "甘草"]
    assert items["tcm_best4sdt:SDT_open:201"].answer.get("外治法") == "药渣外敷"
    assert [p["problem"] for p in datasets.validate(list(items.values()))] == ["missing_answer"]


def test_manifest_agrees_with_the_loaders():
    m = json.loads((ROOT / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert m["per_bench"]["tcm_best4sdt"] == 2100 and m["per_bench"]["mtcmb"] == 7306
    assert m["per_kind"]["open"] == 650 and m["invalid_items"] == []


def test_cli_run_reports_skipped_open_items(monkeypatch, capsys):
    items = datasets.load("tcm_best4sdt", ["SDT_nature", "SDT_open"], 5, 0, False)
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(it.prompt): {"raw": "【答案】: A <eoa>"} for it in items})
    monkeypatch.setattr(cli, "get_provider", lambda *a, **k: prov)
    rc = cli.main(["run", "--provider", "x", "--bench", "tcm_best4sdt", "--tasks", "SDT_nature",
                   "SDT_open", "--limit", "5", "--no-cache", "--run-id", "t4"])
    assert rc == 0
    # only the SDT_open items of the five sampled cases count as skipped
    # (review F8: it used to say 300 for a 5-item slice)
    out = capsys.readouterr().out
    assert "open items skipped: 5 " in out and "295 more open items" in out
