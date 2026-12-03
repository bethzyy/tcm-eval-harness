# -*- coding: utf-8 -*-
"""Naming a loop: "stuck in a cycle" is not "ran out of room", and neither is
"does not know the answer".

Every cycle below is a shape seen in results/biancang-500f.json (31 truncated
rows, all of them cycles, plus 15 more where only the extraction pass cycled).
The flag must change no score; it only lets a report say what kind of loss a
zero was.
"""
import json

from tcm_eval import degeneration as dg
from tcm_eval import report, runner

# ── the detector ─────────────────────────────────────────────────────────────

HERBS = "鹿角片、鹿角霜、鹿角胶、" * 35          # TCM_FRD:107, period 12
SPACED = " 炒莱菔子15g" * 14                     # TCM_PR:31, period 8
SHORT = "菊花、" * 30                            # TCM_PR:20, period 3
DOSES = "炒白芍15g  炙甘草15g  炒酸枣仁15g  火麻仁15g  " * 7   # TCM_MSDD:6, period 33


def test_herb_list_cycle_is_found_with_its_period():
    ev = dg.tail_cycle(HERBS)
    assert ev and ev["period"] == 12 and ev["repeats"] == 35 and ev["span"] == 420
    assert "鹿角" in ev["unit"]


def test_cycles_with_other_delimiters_are_found():
    assert dg.tail_cycle(SPACED)["period"] == 8
    assert dg.tail_cycle(SHORT)["period"] == 3
    assert dg.tail_cycle(DOSES)["period"] == len("炒白芍15g  炙甘草15g  炒酸枣仁15g  火麻仁15g  ")


def test_a_cycle_after_a_sane_prefix_is_found():
    """The model answers, then starts listing, then cannot stop. The prefix
    must not hide the cycle; the cycle is at the end, where a cut leaves it."""
    text = "治法：温补肾阳。方剂：右归丸加减。药物组成：" + HERBS
    assert dg.tail_cycle(text)["period"] == 12


def test_an_ordinary_answer_has_no_cycle():
    text = ("治法：补肾养血调经。方剂：归肾丸加减。药物组成：熟地黄12g 麸炒山药12g 山茱萸12g "
            "菟丝子12g 肉苁蓉12g 炒酸枣仁12g 炙甘草6g")
    assert dg.tail_cycle(text) is None
    assert dg.detect(text) is None


def test_a_sentence_said_twice_is_not_a_loop():
    text = "上述方剂需在医师指导下使用。上述方剂需在医师指导下使用。"
    assert dg.tail_cycle(text) is None


def test_rule_characters_are_not_a_loop():
    """A markdown divider or a run of full stops is typography, not a cycle."""
    assert dg.tail_cycle("答案：B\n\n" + "=" * 40) is None
    assert dg.tail_cycle("答案：B。" + "。" * 30) is None


def test_three_full_stops_are_below_the_span_floor():
    assert dg.tail_cycle("答案：B。。。") is None


def test_longest_span_wins_over_shortest_period():
    """`菊花、` × 30 is also `花、菊` shifted; the report should name the unit
    a reader recognises, so the largest span is chosen, ties broken by no one
    caring — here the 3-char unit with 30 repeats beats any 1-char reading."""
    ev = dg.tail_cycle(SHORT)
    assert ev["unit"] == "菊花、"


# ── first pass vs extraction pass ────────────────────────────────────────────

SANE = "【答案】: B"
LOOP_FIRST = HERBS + dg.EXTRACTION_MARKER + "【答案】: 越鞠丸"
LOOP_SECOND = "方剂：越鞠丸加减。" + dg.EXTRACTION_MARKER + HERBS


def test_a_loop_behind_the_extraction_marker_is_still_found():
    """`raw` ends with the extraction pass, which is usually sane. A tail check
    on the whole string would look only at the sane tail and miss the loop."""
    assert dg.tail_cycle(LOOP_FIRST) is None
    ev = dg.detect(LOOP_FIRST)
    assert ev is not None and ev["pass_index"] == 0


def test_answer_loop_and_extraction_loop_are_told_apart():
    assert dg.is_answer_loop({"raw": LOOP_FIRST}) is True
    assert dg.is_answer_loop({"raw": LOOP_SECOND}) is False
    # …and the extraction-pass loop is still recorded, just not as the answer.
    assert dg.row_loop({"raw": LOOP_SECOND})["pass_index"] == 1
    assert dg.row_loop({"raw": SANE}) is None


def test_row_loop_reads_the_stored_flag_and_falls_back_to_raw():
    new = {"degeneration": {"period": 12, "repeats": 35, "span": 420, "unit": "x", "pass_index": 0}}
    assert dg.row_loop(new)["period"] == 12
    old = {"raw": LOOP_FIRST}                        # a run written before the flag
    assert dg.row_loop(old)["pass_index"] == 0
    assert dg.row_loop({"degeneration": None, "raw": SANE}) is None


# ── the run document ─────────────────────────────────────────────────────────

def row(i, task, raw, score=0.0, truncated=False, fmt=True):
    return {"id": i, "bench": "mtcmb", "task": task, "score": score, "pred": None, "gold": "x",
            "fingerprint": "fp", "cluster": i, "raw": raw, "truncated": truncated,
            "format_failure": fmt, "kind": "fill"}


def test_summarize_counts_loops_by_task_and_names_extraction_loops():
    rows = [row("a", "TCM_FRD", LOOP_FIRST, truncated=True),
            row("b", "TCM_FRD", LOOP_FIRST, truncated=True),
            row("c", "TCM_PR", LOOP_SECOND, score=0.3, truncated=False, fmt=False),
            row("d", "TCM_PR", SANE, score=1.0, fmt=False)]
    s = runner.summarize(rows)
    assert s["loop_rate"] == 0.5
    assert s["loop_by_task"] == {"mtcmb/TCM_FRD": 2}
    assert s["loop_extraction_pass"] == 1
    assert s["truncated_rate"] == 0.5


def test_run_rows_carry_the_flag(tmp_path, monkeypatch):
    """A fresh run stores the evidence once, so reports need not re-derive it."""
    from tcm_eval.providers import Provider

    def fake_complete(self, prompt, system=None):
        return runner.Completion(text=HERBS + dg.EXTRACTION_MARKER + SANE, model="m",
                                 served_model_reported=True, finish_reason="length",
                                 usage={"completion_tokens": 512})
    monkeypatch.setattr(Provider, "complete", fake_complete)
    items = [runner.Item(id="x1", bench="mtcmb", task="TCM_PR", kind="choice",
                         prompt="p", answer="B", options={"A": "甲", "B": "乙", "C": "丙", "D": "丁"})]
    p = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                 temperature=0.0, max_tokens=512, timeout=60)
    out = runner.run(items, p, run_id="loop-flag", workers=1, use_cache=False, forcing="all")
    d = json.loads(out.read_text(encoding="utf-8"))
    r = d["rows"][0]
    assert r["degenerate"] is True and r["degeneration"]["pass_index"] == 0
    assert r["truncated"] is True
    assert d["summary"]["loop_by_task"] == {"mtcmb/TCM_PR": 1}


# ── the reports ──────────────────────────────────────────────────────────────

def doc(tmp_path, name, rows, **extra):
    p = tmp_path / f"{name}.json"
    d = {"run_id": name, "provider": "p", "model": name, "rows": rows}
    d["summary"] = runner.summarize(rows)
    d.update(extra)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return p


def test_single_run_report_shows_losses_per_task(tmp_path):
    rows = [row(f"i{i}", "TCM_FRD", LOOP_FIRST, truncated=True) for i in range(3)]
    rows.append(row("ok", "TCM_FRD", SANE, score=1.0, fmt=False))
    md = report.run_markdown(doc(tmp_path, "solo", rows))
    assert "loops 75.0%" in md
    assert "| fmt fail | trunc | loop | |" in md
    assert "| mtcmb/TCM_FRD | 4 | 0.250 |" in md and "| 3 | 3 | 3 |" in md
    assert "repetition cycle" in md


def test_compare_shows_where_the_points_went(tmp_path):
    base = [row(f"i{i}", "TCM_FRD", SANE, score=1.0, fmt=False) for i in range(6)]
    cand = [row(f"i{i}", "TCM_FRD", LOOP_FIRST if i < 3 else SANE,
                score=0.0 if i < 3 else 1.0, truncated=i < 3, fmt=i < 3) for i in range(6)]
    md, _ = report.compare(doc(tmp_path, "b", base), doc(tmp_path, "c", cand), iters=500)
    assert "**Where the points went**" in md
    assert "| mtcmb/TCM_FRD | fmt 0 · trunc 0 · loop 0 · zero 0 | fmt 3 · trunc 3 · loop 3 · zero 3 |" in md
    assert "generation failure, not a knowledge gap" in md


def test_compare_says_so_when_there_are_no_losses(tmp_path):
    rows = [row(f"i{i}", "TCM_ED_A", SANE, score=1.0, fmt=False) for i in range(6)]
    md, _ = report.compare(doc(tmp_path, "b", rows), doc(tmp_path, "c", list(rows)), iters=500)
    assert "No format failures, truncations or repetition loops on either side" in md
    assert "Where the points went" not in md


def test_compare_names_a_provider_setting_that_differs(tmp_path):
    rows = [row(f"i{i}", "TCM_ED_A", SANE, score=1.0, fmt=False) for i in range(6)]
    snap = {"kind": "local", "max_tokens": 512, "temperature": 0.0, "timeout": 600.0}
    b = doc(tmp_path, "b", rows, provider_snapshot=dict(snap))
    c = doc(tmp_path, "c", list(rows), provider_snapshot=dict(snap, max_tokens=4096))
    r = report.compare_full(b, c, iters=500)
    assert "`max_tokens` 512 → 4096" in r["markdown"]
    assert "measures the setting, not the model" in r["markdown"]
    assert r["provider_parity"] == [{"field": "max_tokens", "baseline": 512, "candidate": 4096}]


def test_compare_is_quiet_when_settings_match_or_are_absent(tmp_path):
    rows = [row(f"i{i}", "TCM_ED_A", SANE, score=1.0, fmt=False) for i in range(6)]
    snap = {"kind": "local", "max_tokens": 512, "temperature": 0.0, "timeout": 600.0}
    r = report.compare_full(doc(tmp_path, "b", rows, provider_snapshot=snap),
                            doc(tmp_path, "c", list(rows), provider_snapshot=dict(snap)), iters=500)
    assert "Provider settings differ" not in r["markdown"] and r["provider_parity"] == []
    r = report.compare_full(doc(tmp_path, "b2", rows), doc(tmp_path, "c2", list(rows)), iters=500)
    assert "Provider settings differ" not in r["markdown"] and r["provider_parity"] == []


def test_verdict_carries_the_loss_table(tmp_path):
    base = [row(f"i{i}", "TCM_PR", SANE, score=1.0, fmt=False) for i in range(6)]
    cand = [row(f"i{i}", "TCM_PR", LOOP_SECOND, score=0.3, fmt=False) for i in range(6)]
    r = report.compare_full(doc(tmp_path, "b", base), doc(tmp_path, "c", cand), iters=500)
    t = r["loss_by_task"]["mtcmb/TCM_PR"]
    assert t["candidate"] == {"fmt": 0, "trunc": 0, "loop": 0, "zero": 0}   # extraction loop ≠ answer loop
    assert t["baseline"]["zero"] == 0


# ── the forcing contract is fingerprinted ────────────────────────────────────

def test_run_records_the_extraction_suffix_fingerprint(tmp_path, monkeypatch):
    from tcm_eval.providers import Provider

    def fake_complete(self, prompt, system=None):
        return runner.Completion(text=SANE, model="m", served_model_reported=True,
                                 finish_reason="stop", usage={"completion_tokens": 5})
    monkeypatch.setattr(Provider, "complete", fake_complete)
    item = runner.Item(id="x1", bench="mtcmb", task="TCM_ED_A", kind="mcq", prompt="p", answer="B",
                       options={"A": "甲", "B": "乙", "C": "丙", "D": "丁"})
    p = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                 temperature=0.0, max_tokens=512, timeout=60)
    d = json.loads(runner.run([item], p, run_id="fp-all", workers=1, use_cache=False,
                              forcing="all").read_text(encoding="utf-8"))
    roe = d["rules_of_engagement"]
    assert roe["forcing"] == "all" and roe["force_suffix_sha256"] == \
        __import__("hashlib").sha256(runner.FORCE_SUFFIX.encode("utf-8")).hexdigest()[:16]
    d = json.loads(runner.run([item], p, run_id="fp-off", workers=1, use_cache=False,
                              forcing="off").read_text(encoding="utf-8"))
    assert d["rules_of_engagement"]["force_suffix_sha256"] is None


def test_compare_warns_when_the_extraction_suffix_differs(tmp_path):
    rows = [row(f"i{i}", "TCM_ED_A", SANE, score=1.0, fmt=False) for i in range(6)]
    roe = {"forcing": "all", "force_suffix_sha256": "aaaa"}
    b = doc(tmp_path, "b", rows, rules_of_engagement=dict(roe))
    c = doc(tmp_path, "c", list(rows), rules_of_engagement=dict(roe, force_suffix_sha256="bbbb"))
    r = report.compare_full(b, c, iters=500)
    assert "Extraction-pass suffix differs" in r["markdown"] and "`force_suffix_sha256` aaaa → bbbb" in r["markdown"]
    # a new run against one from before the fingerprint existed: say so
    c2 = doc(tmp_path, "c2", list(rows), rules_of_engagement={"forcing": "all"})
    r = report.compare_full(b, c2, iters=500)
    assert "`force_suffix_sha256` aaaa → not recorded" in r["markdown"]
    # both from before the fingerprint: same-era harness, same text — quiet
    old = {"forcing": "all"}
    r = report.compare_full(doc(tmp_path, "b3", rows, rules_of_engagement=dict(old)),
                            doc(tmp_path, "c3", list(rows), rules_of_engagement=dict(old)), iters=500)
    assert "Extraction-pass suffix differs" not in r["markdown"]
    assert "Extraction-pass suffix differs" not in report.compare_full(doc(tmp_path, "b4", rows), doc(tmp_path, "c4", list(rows)), iters=500)["markdown"]


def test_detector_is_fast_enough_for_report_time():
    """It runs over every row of every stored run at compare time; 500 rows
    took 0.07 s on the real file. Keep a ceiling so a naive rewrite is caught."""
    import time
    raw = ("治法：x。" * 50) + dg.EXTRACTION_MARKER + SANE
    t0 = time.time()
    for _ in range(200):
        dg.detect(raw)
    assert time.time() - t0 < 2.0
