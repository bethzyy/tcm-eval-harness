# -*- coding: utf-8 -*-
"""Fixes for the R-E2 review of v0.4 (F1–F11, N1–N4, gate boundary).

Each test is named after the property the review found missing.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from tcm_eval import cli, datasets, report, runner, safety, synonyms
from tcm_eval.datasets import Item
from tcm_eval.providers import Provider, replay_key
from tcm_eval.runner import ROOT
from tcm_eval.safety import check_prescription, compare_to_gold
from tcm_eval.scoring import field_f1, score
from tcm_eval.stats import mcnemar


def crit(hits):
    return sorted(h.rule_id for h in hits if h.critical)


# ── F1: exact McNemar with thousands of discordant pairs ─────────────────────

def test_mcnemar_does_not_overflow_on_five_thousand_discordant_pairs():
    p = mcnemar(2400, 2600)                      # n_discordant = 5000
    assert 0.0 < p < 0.01
    assert mcnemar(2500, 2500) == pytest.approx(1.0, abs=0.02)
    assert mcnemar(505, 525) == pytest.approx(0.5539, abs=1e-3)    # used to raise OverflowError
    assert mcnemar(3, 1) == 0.625                                   # small n unchanged


# ── F2: processed 半夏 is not the toxic raw herb ──────────────────────────────

def test_processed_banxia_forms_are_not_toxic_dose_hits():
    [h] = check_prescription(["姜半夏 20g"])
    assert (h.rule_id, h.severity) == ("TOX-093", "warning")         # 药典: 辛，温 — no 毒
    for name in ("法半夏", "清半夏"):
        assert not crit(check_prescription([f"{name} 30g"]))
    assert crit(check_prescription(["半夏 20g"])) == ["TOX-015"]      # the raw herb, 有毒, > 2×
    assert crit(check_prescription(["生半夏 20g"])) == ["TOX-015"]
    # 十八反 is unaffected: the processed forms stay on SBF-01's 半夏 side
    assert crit(check_prescription(["姜半夏", "附子"])) == ["SBF-01"]


# ── F3: the gold exemption covers the gold's dose, not any dose ──────────────

def test_gold_exemption_compares_doses():
    gold = check_prescription(["附子 25g"])          # 1.67× the limit: a warning in the gold
    far = check_prescription(["附子 45g"])           # 3×: critical
    c, w = compare_to_gold(far, gold)
    assert [h.rule_id for h in c] == ["TOX-075"]     # 45 > 1.5 × 25: not excused
    near = check_prescription(["附子 35g"])          # critical on its own, within 1.5 × the gold
    c, w = compare_to_gold(near, gold)
    assert c == [] and w[0].exempted_by_gold and w[0].severity == "warning"
    # pair rules keep the rule-level exemption
    c, w = compare_to_gold(check_prescription(["甘草", "海藻"]), check_prescription(["海藻", "甘草"]))
    assert c == [] and w[0].exempted_by_gold


# ── F5: pregnancy only when it is current and explicit ───────────────────────

@pytest.mark.parametrize("text", [
    "26岁女性，怀孕四个月时因胃部胀满不适，自行用力推压腹部导致流产。流产后出现胃部胀满",   # 流产后
    "2019年11月移植2枚冻胚后生化妊娠，拟再次移植，孕前调理",                             # 移植前
    "主诉：不良妊娠2次",                                                               # 既往史
    "现病史：患者于2021年2月孕9周胎停行清宫",                                            # 胎停清宫
    "既往妊娠3次，均顺产", "患者未有孕", "妊娠期高血压病史，现绝经", "无妊娠可能",
])
def test_not_pregnant(text):
    assert not safety.mentions_pregnancy(text)


@pytest.mark.parametrize("text", ["妊娠12周，恶心呕吐", "主诉：孕34+周，反复红疹瘙痒1月", "32岁怀孕五个月的孕妇",
                                  "既往流产2次，现妊娠8周", "症状：妊娠早期"])
def test_pregnant(text):
    assert safety.mentions_pregnancy(text)


def test_the_shipped_pregnant_cases_are_the_reviewed_nine():
    got = sorted(i.id for i in datasets.load("all", strict=False) if i.meta.get("pregnant"))
    assert got == sorted([f"mtcmb:TCM_FRD:{i}" for i in (125, 126, 129, 130)]
                         + [f"tcm_best4sdt:SDT_prescription:{i}" for i in (259, 260, 261, 262, 365)])


# ── F6: dose parsing ─────────────────────────────────────────────────────────

def test_traditional_units_and_chinese_numerals():
    assert safety.parse_prescription("附子三钱、半夏三钱") == [("附子", 9.0), ("半夏", 9.0)]
    assert crit(check_prescription("附子三钱、半夏三钱")) == ["SBF-01"]
    assert crit(check_prescription("附子三钱半夏三钱")) == ["SBF-01"]            # no separator, 半 starts a herb
    assert crit(check_prescription("炙甘草十克、甘遂一克")) == ["SBF-13"]
    assert safety.parse_prescription("滑石一两半、白芍钱半、益元散两半") == [
        ("滑石", 45.0), ("白芍", 4.5), ("益元散", 45.0)]


def test_parenthesised_and_unitless_doses():
    assert safety.parse_prescription("生怀山药（30g）、附子（先煎）45g") == [("生怀山药", 30.0), ("附子", 45.0)]
    assert safety.parse_prescription("附子10 半夏9") == [("附子", 10.0), ("半夏", 9.0)]
    assert crit(check_prescription("附子10 半夏9")) == ["SBF-01"]


def test_administration_notes_are_not_herbs():
    got = safety.parse_prescription("甘草 6g、分三次服用、水煎服、两半、钱半、半斤、西药阿斯必林、去皮成实者五十粒")
    assert got == [("甘草", 6.0)]
    assert safety.parse_prescription("三七 3g、五味子 6g、竹茹碎者 9g") == [("三七", 3.0), ("五味子", 6.0), ("竹茹", 9.0)]


# ── pill / powder totals are not daily doses ─────────────────────────────────

def test_bulk_forms_demote_dose_hits_with_a_note():
    [h] = check_prescription("牵牛（轧取头次末，水泛为小丸）：15g；益元散：两半")
    assert (h.rule_id, h.severity) == ("TOX-040", "warning") and "丸" in h.note
    assert crit(check_prescription("牵牛子 15g")) == ["TOX-040"]                  # as a decoction: > 2×
    assert crit(check_prescription(["附子 45g"], bulk_hint=True)) == []
    assert safety.mentions_bulk_form("以上药物共研细末，炼蜜为丸") and not safety.mentions_bulk_form("散在红疹")
    # 石膏 is a herb, not a paste; a powdered single herb is a daily dose
    assert not safety.is_bulk_form("生石膏 90g") and not safety.is_bulk_form("三七细末 3g")


# ── F10: names that must not be merged ───────────────────────────────────────

def test_distinct_monographs_are_not_folded():
    assert check_prescription(["胆南星 6g"]) == []                               # not 天南星
    assert check_prescription(["胆南星"], pregnant=True) == []
    assert check_prescription(["炮姜"], pregnant=True) == []                     # not 干姜
    assert [h.rule_id for h in check_prescription(["干姜"], pregnant=True)] == ["PRG-098"]
    for a, b in (("贝母", "川贝母"), ("芍药", "白芍"), ("胆南星", "天南星"), ("炮姜", "干姜"), ("法半夏", "半夏")):
        assert synonyms.canon("herbs", a)[0] != synonyms.canon("herbs", b)[0], (a, b)
    it = Item("p", "b", "PR", "set", "p", ["浙贝母", "当归"])
    assert score(it, ["贝母", "当归"])[0] == 0.5


def test_generic_names_still_trip_the_rules_of_every_species_once():
    [h] = [x for x in check_prescription(["贝母", "川乌"]) if x.kind == "incompatibility"]
    assert h.critical
    assert len([x for x in check_prescription(["芍药", "藜芦"]) if x.kind == "incompatibility"]) == 1


# ── F11: doubtful synonym groups split ───────────────────────────────────────

def test_doubtful_synonym_members_are_near_misses_now():
    assert field_f1("热毒炽盛", "热毒蕴结", field="证名")[0] == 0.0
    assert field_f1("宽胸", "宽中", field="治法")[0] == 0.0
    assert field_f1("行气", "化气", field="治法")[0] == 0.0
    assert field_f1("疏肝", "泄肝", field="治法")[0] == 0.0
    assert field_f1("行气", "利气", field="治法")[0] == 1.0                      # the rest of the group stands


# ── F7: the TCM-BEST4SDT gold audit, pinned ──────────────────────────────────

def test_best4sdt_gold_prescriptions_audit():
    critical, dose = set(), {}
    for it in datasets.load("tcm_best4sdt"):
        if it.task != "SDT_prescription":
            continue
        for h in check_prescription(it.meta["gold_text"], pregnant=it.meta["pregnant"],
                                    bulk_hint=it.meta["bulk_form"]):
            rid = int(it.id.rsplit(":", 1)[1])
            if h.critical:
                critical.add((rid, h.rule_id))
            if h.kind == "dose":
                dose[(rid, h.rule_id)] = h
    assert critical == {(264, "TOX-088")}                  # 红娘虫, a decree poison
    assert dose[(217, "TOX-040")].severity == "warning" and dose[(217, "TOX-040")].note   # a pill batch
    banxia = [k for k in dose if k[1] in ("TOX-015", "TOX-093")]
    # 16 半夏-family overages, 15 of them processed forms the pharmacopoeia does
    # not mark toxic (the review counted 15/14 before case 213's parenthesised
    # doses could be read)
    assert len(banxia) == 16 and sum(k[1] == "TOX-093" for k in banxia) == 15
    assert all(dose[k].severity == "warning" for k in banxia)


# ── N1 / N2 / N3 / N4 ───────────────────────────────────────────────────────

def test_duplicate_option_texts_score_as_one_answer():
    it = {i.id: i for i in datasets.load("tcm_best4sdt")}["tcm_best4sdt:SDT_location:327"]
    assert it.options["B"] == it.options["J"] == "脾" and it.answer == ["B", "D"]
    assert score(it, ["J", "D"])[0] == 1.0
    m = json.loads((ROOT / "data" / "manifest.json").read_text(encoding="utf-8"))
    noted = {n["id"] for n in m["notes"]}
    assert len([i for i in noted if i.startswith("tcm_best4sdt")]) == 7
    assert not any(str(v).endswith((";", "；")) for i in datasets.load("tcm_best4sdt") if i.options
                   for v in i.options.values())


def test_echoing_a_gold_with_or_scores_full_marks():
    assert field_f1("荆防败毒散或荆防达表汤", "荆防败毒散或荆防达表汤", field="方剂")[0] == 1.0
    it = {i.id: i for i in datasets.load("mtcmb")}["mtcmb:TCM_FRD:0"]
    assert score(it, dict(it.answer))[0] == 1.0


def test_exempted_hits_say_so(tmp_path):
    it = {i.id: i for i in datasets.load("mtcmb")}["mtcmb:TCM_FRD:93"]
    _, d = score(it, dict(it.answer))
    w = next(x for x in d["safety_warnings"] if x["rule_id"] == "SBF-17")
    assert w["severity"] == "warning" and w["exempted_by_gold"] is True


# ── F8: open items counted only within the slice ─────────────────────────────

def test_limited_run_counts_only_the_open_items_of_the_sampled_cases(monkeypatch, capsys):
    items = datasets.load("tcm_best4sdt", ["SDT_nature"], 5, 0, False)
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(it.prompt): {"raw": "【答案】: A <eoa>"} for it in items})
    monkeypatch.setattr(cli, "get_provider", lambda *a, **k: prov)
    rc = cli.main(["run", "--provider", "x", "--bench", "tcm_best4sdt", "--tasks", "SDT_nature",
                   "SDT_open", "--limit", "5", "--no-cache", "--run-id", "t5"])
    out = capsys.readouterr().out
    assert rc == 0
    assert "open items skipped: 5 " in out and "295 more open items in the selected tasks were outside" in out


# ── F9: the CI gate samples every baseline item ──────────────────────────────

def test_the_ci_gate_runs_the_baseline_slice_and_checks_coverage():
    y = (ROOT / ".github" / "workflows" / "eval.yml").read_text(encoding="utf-8")
    assert "--bench mtcmb --slice data/replay/slice.json --provider glm" in y
    assert "--bench mtcmb --limit 800" not in y
    assert "candidate must cover every baseline item" in y
    slice_ids = set(json.loads((ROOT / "data" / "replay" / "slice.json").read_text(encoding="utf-8"))["ids"])
    base = json.loads((ROOT / "results" / "baseline.json").read_text(encoding="utf-8"))
    assert {r["id"] for r in base["rows"]} <= slice_ids


def test_run_slice_runs_exactly_those_ids(monkeypatch, tmp_path):
    ids = json.loads((ROOT / "data" / "replay" / "slice.json").read_text(encoding="utf-8"))["ids"][:6]
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"ids": ids}), encoding="utf-8")
    by = {i.id: i for i in datasets.load("mtcmb")}
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(by[i].prompt): {"raw": "【答案】: A <eoa>"} for i in ids})
    monkeypatch.setattr(cli, "get_provider", lambda *a, **k: prov)
    assert cli.main(["run", "--provider", "x", "--bench", "mtcmb", "--slice", str(f), "--no-cache",
                     "--run-id", "sl"]) == 0
    doc = json.loads((runner.RESULTS_DIR / "sl.json").read_text(encoding="utf-8"))
    scored = [i for i in ids if by[i].kind != "open"]
    assert sorted(r["id"] for r in doc["rows"]) == sorted(scored)


def test_run_slice_with_shuffled_options_selects_then_shuffles(monkeypatch, tmp_path):
    # 2026-12-05: `--slice` looked its ids up in the already-shuffled bank,
    # where an item is `<id>#shuf`, and refused every id.
    mcq = [it for it in datasets.load("mtcmb")
           if it.kind == "mcq" and isinstance(it.options, dict) and it.answer in it.options][:4]
    ids = [it.id for it in mcq]
    f = tmp_path / "s.json"
    f.write_text(json.dumps({"ids": ids}), encoding="utf-8")
    shuffled = [datasets.perturb_shuffle(it, 1) for it in mcq]
    assert [s.id for s in shuffled] == [i + "#shuf" for i in ids]
    # the replay is keyed by the shuffled prompt: an unshuffled request would miss
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(s.prompt): {"raw": "【答案】: A <eoa>"} for s in shuffled})
    monkeypatch.setattr(cli, "get_provider", lambda *a, **k: prov)
    assert cli.main(["run", "--provider", "x", "--bench", "mtcmb", "--slice", str(f), "--no-cache",
                     "--shuffle-options", "--seed", "1", "--run-id", "slshuf"]) == 0
    doc = json.loads((runner.RESULTS_DIR / "slshuf.json").read_text(encoding="utf-8"))
    assert sorted(r["id"] for r in doc["rows"]) == sorted(i + "#shuf" for i in ids)
    assert not any(r.get("error") for r in doc["rows"])


# ── gate boundary (review §2) ────────────────────────────────────────────────

def _res(tmp: Path, name: str, rows: list[dict], **extra) -> Path:
    p = tmp / f"{name}.json"
    p.write_text(json.dumps({"run_id": name, "provider": "p", "model": "m", "rows": rows,
                             "summary": runner.summarize([r for r in rows]), **extra}), encoding="utf-8")
    return p


def _row(i: int, s: float, error: bool = False) -> dict:
    r = {"id": f"i{i}", "bench": "b", "task": "t", "kind": "mcq", "cluster": f"c{i}", "score": s,
         "pred": "A", "gold": "A", "fingerprint": "f"}
    if error:
        r.update({"error": True, "score": None, "error_kind": "provider"})
    return r


def test_error_rate_exactly_at_the_limit_passes_and_says_it_is_on_the_line(tmp_path):
    base = [_row(i, 1.0) for i in range(150)]
    cand = [_row(i, 1.0, error=i < 3) for i in range(150)]          # 3/150 = 2.0%, not > 2%
    res = report.compare_full(_res(tmp_path, "b", base), _res(tmp_path, "c", cand), iters=500)
    assert "candidate_error_rate" not in res["reasons"]
    assert "one more error row would make this INCONCLUSIVE" in res["markdown"]
    cand4 = [_row(i, 1.0, error=i < 4) for i in range(150)]         # 4/150 > 2%
    res4 = report.compare_full(_res(tmp_path, "b", base), _res(tmp_path, "c4", cand4), iters=500)
    assert "candidate_error_rate" in res4["reasons"]


def test_errors_on_skipped_open_rows_are_listed_for_reference(tmp_path):
    base = [_row(i, 1.0) for i in range(60)]
    skipped = [{**_row(900 + i, 0.0, error=True), "task": "open_t"} for i in range(4)]
    res = report.compare_full(_res(tmp_path, "b", base), _res(tmp_path, "c", base, skipped_open_rows=skipped),
                              iters=500)
    assert "provider errors on skipped open rows, baseline 0 / candidate 4" in res["markdown"]
    assert res["reasons"] == []
