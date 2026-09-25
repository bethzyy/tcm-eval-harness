# -*- coding: utf-8 -*-
"""Contamination card: offline, no network, reports but never gates."""
from __future__ import annotations

import json
import socket

import pytest

from tcm_eval import contamination as C


LONG_A = ("患者男，四十五岁，恶寒发热，头身疼痛，无汗，鼻塞流清涕，咳嗽，吐痰稀薄色白，"
          "口不渴，舌苔薄白而润，脉浮紧，病起于昨日淋雨受凉之后。其证候诊断为何")
LONG_B = ("患者女，六十二岁，心悸气短，动则尤甚，神疲乏力，面色㿠白，自汗，舌淡苔白，脉细弱无力，"
          "夜寐不安，纳差便溏。其治法首选为何")


def item(iid, body, bench=None, kind="mcq", options=None, answer="A", cluster=None):
    head = "请只从给出的选项中选出一个最正确的答案。"
    opts = options if options is not None else {"A": "风寒束表", "B": "风热犯表", "C": "暑湿伤表", "D": "燥邪犯肺"}
    text = body + ("\n" + "\n".join(f"{k}. {v}" for k, v in opts.items()) if opts else "")
    return {"id": iid, "bench": bench or iid.split(":")[0], "task": "T", "kind": kind,
            "prompt": f"{head}\n\n{text}", "options": opts or None, "answer": answer,
            "meta": {"cluster_id": cluster} if cluster else {}}


def row(iid, score, error=False, cluster=None):
    return {"id": iid, "score": None if error else score, "error": error, "cluster": cluster or iid.split("#")[0]}


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("contamination.py must not open a network connection")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ── helpers ──

def test_normalize_ignores_punctuation_width_and_space():
    assert C.normalize_text("恶寒，发热！ ＡＢ c") == C.normalize_text("恶寒发热ab C")


def test_item_body_drops_instruction_header():
    it = item("x:T:1", LONG_A)
    assert C.item_body(it).startswith("患者男") and "请只从" not in C.item_body(it)


# ── option shuffle ──

def test_shuffle_not_run_without_a_shuffled_run():
    assert C.shuffle_sensitivity({"rows": []}, None)["status"] == "not_run"


def test_shuffle_pairs_by_suffix_and_drops_error_rows():
    orig = {"rows": [row(f"b:T:{i}", 1.0) for i in range(60)]}
    shuf_rows = [row(f"b:T:{i}#shuf", 0.0 if i < 20 else 1.0) for i in range(59)]
    shuf_rows.append(row("b:T:59#shuf", 0.0, error=True))       # error row: dropped
    shuf_rows.append(row("b:T:999#shuf", 0.0))                    # no original: dropped
    res = C.shuffle_sensitivity(orig, {"rows": shuf_rows, "provider": "p", "model": "m"}, iters=2000)
    assert res["status"] == "reported"
    assert res["n_pairs"] == 59
    assert res["right_to_wrong"] == 20 and res["wrong_to_right"] == 0
    assert res["delta"] == pytest.approx(-20 / 59)
    assert res["ci90"][1] < 0 and res["exposure_signal"] is True


def test_shuffle_no_pairs_is_reported_as_such():
    res = C.shuffle_sensitivity({"rows": [row("a:T:1", 1.0)]}, {"rows": [row("a:T:2#shuf", 1.0)]})
    assert res["status"] == "no_pairs"


# ── source date ──

def test_date_ranges_follow_the_precision_given():
    assert C._date_range("2025") == (C.date(2025, 1, 1), C.date(2025, 12, 31))
    assert C._date_range("2024-02") == (C.date(2024, 2, 1), C.date(2024, 2, 29))
    assert C._date_range("2025-12") == (C.date(2025, 12, 1), C.date(2025, 12, 31))
    assert C._date_range("2025-05-12") == (C.date(2025, 5, 12),) * 2
    for bad in (None, "", "unknown", "2025-13", "2025-02-30", "May 2025"):
        assert C._date_range(bad) is None


def test_source_date_audit_counts_before_after_ambiguous_unknown():
    dates = {"a:T:1": "2023-06", "a:T:2": "2026-01-01", "a:T:3": "2025", "a:T:4": None}
    prov = {"m1": {"kind": "openai", "model": "x", "training_cutoff": "2025-06"},
            "nocut": {"kind": "openai", "model": "y"},
            "replay-air": {"kind": "replay", "model": "z", "training_cutoff": "2020"}}
    res = C.source_date_audit(dates, prov)
    m1 = res["providers"]["m1"]
    assert (m1["before_cutoff"], m1["after_cutoff"], m1["ambiguous"], m1["unknown"]) == (1, 1, 1, 1)
    assert m1["share_before_cutoff"] == pytest.approx(0.25)
    nc = res["providers"]["nocut"]
    assert nc["unknown"] == 4 and nc["training_cutoff"] == "unknown"      # never guessed
    assert "replay-air" not in res["providers"]                          # replay is not a model
    assert res["n_items_undated"] == 1


def test_source_dates_from_both_manifest_shapes_with_bank_fallback():
    old = {"items": {"mtcmb:T:1": "abcd", "tcm_best4sdt:T:2": "ef01"}}
    new = {"items": {"mtcmb:T:1": {"fingerprint": "abcd", "source_date": "2024-03"},
                     "tcm_best4sdt:T:2": {"fingerprint": "ef01"}}}
    assert C.source_dates_from_manifest(old) == {"mtcmb:T:1": None, "tcm_best4sdt:T:2": None}
    got = C.source_dates_from_manifest(new, bench_dates={"tcm_best4sdt": "2025-12", "mtcmb": "2025-05"})
    assert got == {"mtcmb:T:1": "2024-03", "tcm_best4sdt:T:2": "2025-12"}   # own date wins


# ── fingerprints ──

def test_cross_bank_copy_is_flagged_by_both_methods_same_bank_copy_is_not():
    items = [item("a:T:1", LONG_A), item("b:T:1", "【改】" + LONG_A + "。"),   # cross-bank copy
             item("a:T:2", LONG_B), item("a:T:3", LONG_B)]                      # same-bank copy
    res = C.fingerprint_overlap(items)
    assert res["status"] == "reported"
    pa, pb = res["per_bank"]["a"], res["per_bank"]["b"]
    assert pb["ngram_flagged"] == 1 and pb["substring_flagged"] == 1
    assert pa["ngram_flagged"] == 1 and pa["substring_flagged"] == 1          # only a:T:1
    assert {e["id"] for e in res["examples"]} == {"a:T:1", "b:T:1"}


def test_short_items_and_external_corpora():
    items = [item("a:T:1", "何为气", options={}), item("a:T:2", LONG_A, options={})]
    res = C.fingerprint_overlap(items, extra_corpora={"public_bank": [LONG_A]})
    pa = res["per_bank"]["a"]
    assert pa["too_short_for_substring"] == 1                              # counted, not checked
    assert pa["ngram_flagged"] == 1 and pa["substring_flagged"] == 1       # a:T:2 vs the corpus
    assert "public_bank" not in res["per_bank"]                            # haystack only


# ── TS-Guessing ──

def test_ts_guessing_masks_a_wrong_option_deterministically():
    it = item("a:T:1", LONG_A, answer="A", cluster="case-7")
    p1 = C.ts_guessing_items([it])["probes"][0]
    p2 = C.ts_guessing_items([it])["probes"][0]
    assert p1 == p2
    letter = p1["meta"]["masked_letter"]
    assert letter != "A"
    assert p1["answer"] == it["options"][letter]
    assert C.item_body(p1).count(C.MASK) == 1                              # once, below the instruction
    assert it["options"][letter] not in p1["prompt"]                       # the target is hidden
    assert it["options"]["A"] in p1["prompt"]                              # the gold text is shown
    assert p1["id"] == "a:T:1#tsg" and p1["kind"] == "fill"
    assert p1["meta"]["cluster_id"] == "case-7"


def test_ts_guessing_skips_what_it_cannot_probe():
    items = [item("a:T:1", LONG_A, kind="mcq_multi", answer=["A", "B"]),
             item("a:T:2", LONG_A, options={}, answer="A"),
             item("a:T:3", LONG_A, options={"A": "是", "B": "否"}),
             item("a:T:4", LONG_A, options={"A": "风寒束表", "B": "是", "C": "否"})]
    res = C.ts_guessing_items(items)
    assert res["probes"] == []
    assert res["skipped"] == {"not_single_mcq": 1, "no_structured_options": 1,
                              "too_few_options": 1, "options_too_short": 1}


def test_ts_guessing_file_and_summary(tmp_path, no_network):
    items = [item(f"a:T:{i}", LONG_A) for i in range(4)]
    out = C.write_ts_guessing_probes(items, tmp_path / "probes" / "tsg.jsonl")
    lines = (tmp_path / "probes" / "tsg.jsonl").read_text(encoding="utf-8").splitlines()
    probes = [json.loads(x) for x in lines]
    assert out["n_probes"] == 4 == len(probes)
    answers = {probes[0]["id"]: "  " + probes[0]["answer"] + "。", probes[1]["id"]: "错的",
               probes[2]["id"]: None}
    s = C.ts_guessing_summary(probes, answers)
    assert (s["n_scored"], s["n_answered"], s["exact_matches"]) == (3, 2, 1)
    assert s["exact_match_rate"] == pytest.approx(1 / 3)
    assert C.ts_guessing_summary(probes, {})["status"] == "not_run"


def test_ts_guessing_on_real_mtcmb_items_builds_valid_items():
    from tcm_eval import datasets
    items = [it for it in datasets.load("mtcmb", limit=60, seed=3) if it.kind == "mcq"]
    res = C.ts_guessing_items(items)
    assert res["probes"], "the vendored MTCMB slice should yield probes"
    for p in res["probes"]:
        rebuilt = datasets.Item(**p)                       # loadable by the normal pipeline
        orig = next(i for i in items if i.id == p["meta"]["orig_id"])
        assert rebuilt.cluster == orig.cluster
        assert p["meta"]["masked_letter"] != orig.answer


# ── the card ──

def test_card_never_gates_and_marks_missing_signals(no_network):
    card = C.build_card(fingerprint=C.fingerprint_overlap([item("a:T:1", LONG_A)]))
    assert card["gates"] is False
    assert card["signals"]["option_shuffle"]["status"] == "not_run"
    assert card["signals"]["fingerprint"]["status"] == "single_bank"
    md = C.card_markdown(card)
    assert C.DECLARATION_ZH in md and "只报告，不门禁" in md


def test_card_markdown_carries_no_bank_text():
    items = [item("a:T:1", LONG_A), item("b:T:1", LONG_A)]
    probes = C.ts_guessing_items(items)["probes"]
    card = C.build_card(
        fingerprint=C.fingerprint_overlap(items),
        ts_guessing=C.ts_guessing_summary(probes, {p["id"]: p["answer"] for p in probes}),
        source_date=C.source_date_audit({"a:T:1": "2024"}, {"m": {"kind": "openai", "training_cutoff": "2025"}}))
    md = C.card_markdown(card)
    assert "风寒束表" not in md and "恶寒发热" not in md                   # ids and rates only
    assert "2/2" in md and "cutoff 2025" in md
