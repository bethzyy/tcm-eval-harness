# -*- coding: utf-8 -*-
"""Regression tests for defects found by the second adversarial audit, 2026-09-25.

Numbered after the audit's findings (B-02 … B-19) so the trail is readable. Each
test names the property, and the comment says what the failure looked like.
Nothing here touches the network or writes into the repository.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import httpx
import pytest

from tcm_eval import cli, datasets, providers, report, runner, scoring, stats
from tcm_eval.datasets import Item
from tcm_eval.providers import Completion, Provider, ProviderError, replay_key
from tcm_eval.scoring import extract, polarity_conflict, score

ROOT = Path(__file__).resolve().parent.parent
FAST = dict(iters=3000)


def row(i, task="TCM_ED_A", s=1.0, fp="abc", err=False, cluster=None, kind="mcq"):
    r = {"id": i, "bench": "mtcmb", "task": task, "kind": kind, "score": s, "pred": "B",
         "gold": "B", "fingerprint": fp, "cluster": cluster or i}
    if err:
        r.update(error=True, score=None, error_kind="ratelimit")
    return r


def result(tmp_path, name, rows, model="m1", **extra):
    p = tmp_path / f"{name}.json"
    doc = {"run_id": name, "provider": "p", "model": model, "rows": rows}
    doc.update(extra)
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def mcq(answer="A"):
    return Item("t", "b", "task", "mcq", "p", answer, options={"A": "一", "B": "二"})


def replay_provider(**recs) -> Provider:
    return Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(k): v for k, v in recs.items()})


# ── B-02: error rows are excluded from the means, but a lot of them is a verdict ──

def test_a_flood_of_candidate_errors_is_inconclusive_not_a_pass(tmp_path):
    """600 items, 100 of which the candidate failed at the provider, used to
    PASS: the 500 survivors were compared and looked fine. A model that times
    out on its hardest items would clear the gate on the easy ones."""
    base = [row(f"i{i}") for i in range(600)]
    cand = [row(f"i{i}") for i in range(500)] + [row(f"i{i}", err=True) for i in range(500, 600)]
    res = report.compare_full(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert res["verdict"] == "INCONCLUSIVE"
    assert "candidate_error_rate" in res["reasons"]
    assert "`candidate_error_rate`" in res["markdown"]
    assert "provider errors excluded: 100" in res["markdown"]


def test_a_reason_coded_verdict_shows_no_green_anywhere(tmp_path):
    """The overall row was marked from the interval alone, so the demo printed
    🟢 five lines above "→ INCONCLUSIVE"."""
    base = [row(f"i{i}", s=float(i % 3 != 0)) for i in range(600)]
    cand = [row(f"i{i}", err=True) if i < 30 else row(f"i{i}", s=float(i % 3 != 0) or i < 100)
            for i in range(600)]
    res = report.compare_full(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert res["verdict"] == "INCONCLUSIVE" and res["reasons"] == ["candidate_error_rate"]
    assert res["interval_verdict"] == "PASS"
    assert "🟢" not in res["markdown"]
    assert "would have said **PASS**" in res["markdown"]
    # the conclusion is the first thing after the title, not the last line
    head = res["markdown"].splitlines()[2]
    assert head.startswith("**Verdict: INCONCLUSIVE**") and "candidate_error_rate" in head
    assert res["headline"] == head


def test_a_pass_headline_names_the_interval(tmp_path):
    rows = [row(f"i{i}", s=float(i % 3 != 0)) for i in range(600)]
    res = report.compare_full(result(tmp_path, "b", rows), result(tmp_path, "c", list(rows)), **FAST)
    assert res["markdown"].splitlines()[2].startswith("**Verdict: PASS** — Δ +0.000")


def test_errors_on_exactly_the_hard_items_are_flagged_as_asymmetric(tmp_path):
    """Under the 2% limit, but every lost item is one the baseline got wrong:
    the survivors are an easier slice than the one that was asked."""
    n = 3000
    base = [row(f"i{i}", s=0.0 if i < 60 else 1.0) for i in range(n)]
    cand = [row(f"i{i}", err=True) for i in range(50)] + [row(f"i{i}", s=0.0 if i < 60 else 1.0)
                                                          for i in range(50, n)]
    res = report.compare_full(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert res["candidate_error_rate"] < report.MAX_ERROR_RATE
    assert res["verdict"] == "INCONCLUSIVE"
    assert res["reasons"] == ["asymmetric_errors"]
    assert "scored **0.000** against" in res["markdown"]


def test_a_small_gap_on_a_huge_slice_is_not_asymmetric(tmp_path):
    """z alone would flag a two-point gap once n is large enough; the
    heuristic also needs the gap to be at least ASYMMETRY_GAP."""
    # 2,000 lost items the baseline scored 0.58 on; 18,000 kept items at 0.60.
    # z ≈ 1.7 (over the 1.645 line) on a gap of 0.02 (under the 0.10 floor).
    lost = [row(f"L{k}", s=float(k < 1160)) for k in range(2000)]
    rest = [row(f"R{k}", s=float(k % 5 < 3)) for k in range(18000)]
    base = lost + rest
    cand = [row(r["id"], err=True) for r in lost] + [dict(r) for r in rest]
    res = report.compare_full(result(tmp_path, "b", base), result(tmp_path, "c", cand), iters=300)
    assert res["reasons"] == ["candidate_error_rate"], "the rate rule fires; the asymmetry one must not"
    assert "z = 1." in res["markdown"]


def test_max_error_rate_must_be_a_share(tmp_path):
    b, c = _inconclusive_pair(tmp_path)
    with pytest.raises(ValueError):
        report.compare_full(b, c, max_error_rate=-1, **FAST)
    with pytest.raises(SystemExit) as e:
        cli.main(["compare", str(b), str(c), "--max-error-rate", "-1"])
    assert e.value.code == 2


def test_a_few_scattered_errors_do_not_move_the_verdict(tmp_path):
    """The other half of the contract, kept: six rate-limited rows in 600 are
    excluded and the rest still passes."""
    base = [row(f"i{i}", s=float(i % 3 != 0)) for i in range(600)]
    cand = [row(f"i{i}", s=float(i % 3 != 0)) if i % 100 else row(f"i{i}", err=True)
            for i in range(600)]
    res = report.compare_full(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert res["verdict"] == "PASS"
    assert res["reasons"] == []


# ── B-03: a bug on our side is not a provider error ──────────────────────────

def test_a_scorer_exception_aborts_the_run_instead_of_becoming_an_error_row(monkeypatch):
    """`except Exception` recorded a TypeError from the scorer as
    `{'error': True}`, excluded the item from every mean, and the run — and
    the gate over it — finished normally."""
    def boom(item, pred):
        raise TypeError("scorer bug")
    monkeypatch.setattr(runner, "score", boom)
    prov = replay_provider(p1={"raw": "【答案】: A <eoa>"})
    items = [Item("x1", "b", "t", "mcq", "p1", "A")]
    with pytest.raises(runner.RunAborted) as e:
        runner.run(items, prov, run_id="t", workers=1, use_cache=False)
    doc = json.loads(e.value.path.read_text(encoding="utf-8"))
    assert doc["aborted"] is True and "scorer bug" in doc["abort_reason"]
    assert doc["rows"][0]["error_kind"] == "scorer"


def test_a_cache_entry_without_raw_is_a_miss_not_a_crash():
    prov = replay_provider(q={"raw": "【答案】: A <eoa>"})
    cp = runner._cache_path(prov, prov.request_body("q"))
    cp.parent.mkdir(parents=True)
    cp.write_text('{"not": "a cache entry"}', encoding="utf-8")
    comp, cached, _ = runner._ask(prov, "q", None, use_cache=True)
    assert comp.text == "【答案】: A <eoa>" and cached is False


def test_an_internal_error_in_the_ask_path_aborts_with_a_partial_file(monkeypatch):
    """A `KeyError` from a corrupt cache file used to escape `run()` with no
    partial file and no `aborted` flag, and the CLI printed one line."""
    def broken(*a, **k):
        raise OSError("disk says no")
    monkeypatch.setattr(runner, "_ask", broken)
    items = [Item("x1", "b", "t", "mcq", "p1", "A")]
    with pytest.raises(runner.RunAborted) as e:
        runner.run(items, replay_provider(p1={"raw": "A"}), run_id="t", workers=1, use_cache=False)
    doc = json.loads(e.value.path.read_text(encoding="utf-8"))
    assert doc["aborted"] is True and doc["partial"] is True
    assert doc["rows"][0]["error_kind"] == "internal"
    assert doc["abort"]["errors_by_kind"] == {"internal": 1}


def test_exit_3_comes_with_a_traceback(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert cli.main(["compare", str(bad), str(bad)]) == 3
    err = capsys.readouterr().err
    assert "Traceback" in err and "ERROR:" in err


def test_the_cli_exits_3_when_the_scorer_breaks(monkeypatch, capsys):
    def boom(item, pred):
        raise TypeError("scorer bug")
    monkeypatch.setattr(runner, "score", boom)
    items = datasets.load("mtcmb", None, 3, 0, False)
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(it.prompt): {"raw": "【答案】: A <eoa>"} for it in items})
    monkeypatch.setattr(cli, "get_provider", lambda *a, **k: prov)
    rc = cli.main(["run", "--provider", "x", "--bench", "mtcmb", "--limit", "3",
                   "--no-cache", "--run-id", "t"])
    assert rc == 3
    assert "ERROR:" in capsys.readouterr().err


def test_provider_failures_carry_their_kind():
    prov = replay_provider(p1={"raw": "A"})
    items = [Item("x1", "b", "t", "mcq", "p1", "A"), Item("x2", "b", "t", "mcq", "p2", "A")]
    out = runner.run(items, prov, run_id="t", workers=1, use_cache=False)
    rows = {r["id"]: r for r in json.loads(out.read_text(encoding="utf-8"))["rows"]}
    assert rows["x1"].get("error") is None
    assert rows["x2"]["error"] and rows["x2"]["error_kind"] == "provider"
    assert ProviderError("x", "ratelimit").kind == "ratelimit"
    assert ProviderError("x", "made-up").kind == "provider"


# ── B-04: letters flush against CJK, full-width letters, remarks after the answer ──

@pytest.mark.parametrize("raw", [
    "【答案】：选A",
    "所以答案是A。",
    "【答案】: Ａ <eoa>",
    "【答案】: A。B 不对。",
    "【答案】: A；B 不对。",
    "【答案】: A！B 不对。",
    "【答案】: A; B 不对。",
    "**A**",
    "$A$",
    "【答案】: **A** <eoa>",
    "最终答案：$A$",
    "分析……\n综上所述，选A。",
])
def test_letters_next_to_cjk_or_full_width_are_still_answers(raw):
    """`\\b([A-E])\\b` needs a word boundary, and Python's `\\w` includes CJK:
    「选A」 has no boundary, so the commonest way a Chinese model writes an
    answer was a format failure scored 0 — a model-dependent bias."""
    assert extract(mcq(), raw) == "A"


@pytest.mark.parametrize("raw", ["答案：A、B", "【答案】: A 或 B", "【答案】: A B <eoa>"])
def test_multi_answer_lists_are_read_as_sets(raw):
    assert extract(Item("t", "b", "task", "mcq_multi", "p", ["A", "B"]), raw) == ["A", "B"]


@pytest.mark.parametrize("raw", ["【答案】: A、B", "【答案】: A 或 B", "【答案】: AB", "【答案】: 既不是 A 也不是 B"])
def test_a_single_answer_question_with_a_list_is_still_indecision(raw):
    assert extract(mcq(), raw) is None


# ── B-05: dirty data is reported, not swallowed ──────────────────────────────

def _write_mtcmb(root: Path, rows: list[dict]) -> Path:
    root.mkdir(exist_ok=True)
    (root / "1.TCM_ED_A.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return root


def test_duplicate_ids_are_rejected(tmp_path, monkeypatch):
    """Two rows with one id became two Items that `compare` folded into one:
    four rows in, three pairs out, silently."""
    root = _write_mtcmb(tmp_path / "m", [
        {"id": 1, "question": "q1", "options": {"A": "x", "B": "y"}, "answer": "A"},
        {"id": 1, "question": "q1-dup", "options": {"A": "x", "B": "y"}, "answer": "B"}])
    items = datasets.load_mtcmb(root)
    assert [p["problem"] for p in datasets.validate(items)] == ["duplicate_id"]
    monkeypatch.setitem(datasets.BENCHES, "dirty", lambda: datasets.load_mtcmb(root))
    with pytest.raises(datasets.DatasetError):
        datasets.load("dirty")


def test_unscorable_gold_is_reported_and_dropped(tmp_path, monkeypatch, capsys):
    """Gold `E` on a two-option question can never be answered; gold `"A B"`
    on a single-answer item never matched a one-letter prediction; a missing
    `answer` raised KeyError and took the whole bench down."""
    root = _write_mtcmb(tmp_path / "m", [
        {"id": 1, "question": "ok", "options": {"A": "x", "B": "y"}, "answer": "A"},
        {"id": 2, "question": "q2", "options": {"A": "x", "B": "y"}, "answer": "E"},
        {"id": 3, "question": "q3", "options": {"A": "x", "B": "y"}, "answer": "A B"},
        {"id": 4, "question": "q4", "options": {"A": "x"}}])
    items = datasets.load_mtcmb(root)
    by = {it.id.rsplit(":", 1)[1]: it for it in items}
    assert by["3"].kind == "mcq_multi" and by["3"].answer == ["A", "B"]
    problems = {p["id"].rsplit(":", 1)[1]: p["problem"] for p in datasets.validate(items)}
    assert problems == {"2": "gold_not_in_options", "4": "missing_answer"}
    monkeypatch.setitem(datasets.BENCHES, "dirty", lambda: datasets.load_mtcmb(root))
    kept = datasets.load("dirty")
    assert {it.id.rsplit(":", 1)[1] for it in kept} == {"1", "3"}
    assert "dropped" in capsys.readouterr().err
    m = report.manifest(items, datasets.validate(items))
    assert len(m["invalid_items"]) == 2


def test_the_shipped_data_has_no_invalid_items():
    items = datasets.load("all", strict=False)
    assert datasets.validate(items) == []


# ── B-06: the same prompt from several threads ───────────────────────────────

class _Slow(Provider):
    def complete(self, prompt, system=None, retries=6):
        import time
        time.sleep(0.005)
        return Completion(text="【答案】: A <eoa>", model="fake", served_model_reported=True)


def test_eight_threads_writing_the_same_cache_entry_raise_nothing():
    """The temp file was `<hash>.<pid>.tmp`: unique per process, shared by
    every thread. 105 of 160 concurrent writes raised on Windows, and each one
    was recorded as a provider error."""
    prov = _Slow(name="fake", kind="openai", base_url="http://x", model="m", api_key="k")
    errs: list[str] = []

    def go():
        try:
            runner._ask(prov, "same prompt", None, True)
        except Exception as e:  # pragma: no cover - the assertion below reports it
            errs.append(repr(e))
    for _ in range(20):
        ts = [threading.Thread(target=go) for _ in range(8)]
        for t in ts:
            t.start()
        for t in ts:
            t.join()
    assert errs == []
    files = list(runner.CACHE_DIR.rglob("*"))
    assert not [f for f in files if f.suffix == ".tmp"]


def test_identical_prompts_in_one_run_are_asked_once():
    calls: list[str] = []

    class Counting(Provider):
        def complete(self, prompt, system=None, retries=6):
            calls.append(prompt)
            return Completion(text="【答案】: A <eoa>")
    prov = Counting(name="c", kind="openai", base_url="http://x", model="m", api_key="k")
    items = [Item("a", "b", "t1", "mcq", "same", "A"), Item("b", "b", "t2", "mcq", "same", "A"),
             Item("c", "b", "t1", "mcq", "other", "A")]
    out = runner.run(items, prov, run_id="t", workers=4, use_cache=False)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert len(calls) == 2 and doc["summary"]["n"] == 3
    assert all(r["score"] == 1.0 for r in doc["rows"])


# ── B-07 / B-09 / B-17: the compare command's contract with CI ───────────────

def _inconclusive_pair(tmp_path):
    base = [row(f"i{i}", s=1.0) for i in range(40)]
    cand = [row(f"i{i}", s=0.0 if i < 3 else 1.0) for i in range(40)]
    return result(tmp_path, "b", base), result(tmp_path, "c", cand)


def test_allow_inconclusive_without_a_reason_is_refused(tmp_path):
    b, c = _inconclusive_pair(tmp_path)
    with pytest.raises(SystemExit) as e:
        cli.main(["compare", str(b), str(c), "--allow-inconclusive", "--iters", "2000"])
    assert e.value.code == 2


def test_an_override_is_written_into_the_report_and_verdict_json(tmp_path, capsys):
    """`--allow-inconclusive` used to print one stderr line and exit 0 while the
    markdown that gets pasted into the PR still said INCONCLUSIVE, with no
    record of who accepted the risk or why."""
    b, c = _inconclusive_pair(tmp_path)
    out = tmp_path / "compare.md"
    rc = cli.main(["compare", str(b), str(c), "--allow-inconclusive", "--reason",
                   "hotfix for prod incident 42", "--iters", "2000", "--out", str(out)])
    assert rc == 0
    md = out.read_text(encoding="utf-8")
    assert "→ **INCONCLUSIVE**" in md
    assert "> OVERRIDDEN by " in md and "hotfix for prod incident 42" in md
    v = json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))
    assert v["verdict"] == "INCONCLUSIVE" and v["overridden"] is True
    assert v["reason"] == "hotfix for prod incident 42" and v["actor"] and v["time"]
    assert v["n_pairs"] == 40 and v["n_clusters"] == 40 and len(v["ci"]) == 2
    assert v["exit"] == 0


def test_without_the_override_verdict_json_still_names_the_exit(tmp_path):
    b, c = _inconclusive_pair(tmp_path)
    rc = cli.main(["compare", str(b), str(c), "--iters", "2000", "--out", str(tmp_path / "c.md")])
    v = json.loads((tmp_path / "verdict.json").read_text(encoding="utf-8"))
    assert rc == 2 and v["exit"] == 2 and v["overridden"] is False and v["reason"] is None


@pytest.mark.parametrize("content", ["this is not json", '{"run_id": "x"}', '[1, 2, 3]'])
def test_a_broken_result_file_exits_3_not_1(tmp_path, content, capsys):
    """Exit 1 meant FAIL *and* any traceback, so a corrupt file showed up on
    the CI dashboard as a detected regression."""
    bad = tmp_path / "bad.json"
    bad.write_text(content, encoding="utf-8")
    rc = cli.main(["compare", str(bad), str(bad)])
    assert rc == 3
    assert "ERROR:" in capsys.readouterr().err


def test_a_missing_result_file_exits_3(capsys):
    assert cli.main(["compare", "no-such-run", "nor-this-one"]) == 3
    assert "result not found" in capsys.readouterr().err


def test_gold_is_redacted_by_default_and_shown_on_request(tmp_path):
    """The "items that got worse" list carried the gold answer into public PR
    comments. With a private bank that is the answer key leaking."""
    base = [row(f"i{i}", s=1.0) for i in range(40)]
    cand = [row(f"i{i}", s=0.0 if i < 3 else 1.0) for i in range(40)]
    b, c = result(tmp_path, "b", base), result(tmp_path, "c", cand)
    md, _ = report.compare(b, c, **FAST)
    assert "gold B" not in md and "redacted" in md
    md, _ = report.compare(b, c, redact_gold=False, **FAST)
    assert "gold B" in md
    rc = cli.main(["compare", str(b), str(c), "--iters", "2000", "--out", str(tmp_path / "c.md")])
    assert "gold B" not in (tmp_path / "c.md").read_text(encoding="utf-8")
    rc = cli.main(["compare", str(b), str(c), "--iters", "2000", "--show-gold",
                   "--out", str(tmp_path / "c.md")])
    assert "gold B" in (tmp_path / "c.md").read_text(encoding="utf-8")


# ── B-08: the CI cache key ───────────────────────────────────────────────────

def test_ci_cache_key_includes_provider_config_and_the_week():
    """With the manifest hash alone, actions/cache restored the same answers
    every week and the candidate never asked the model again."""
    y = (ROOT / ".github" / "workflows" / "eval.yml").read_text(encoding="utf-8")
    assert "hashFiles('data/manifest.json', 'providers.yaml')" in y
    assert "steps.keys.outputs.week" in y
    assert "--no-cache" in y and "drift-probe" in y
    assert "verdict.json" in y


# ── B-10: parenthetical aliases in gold ──────────────────────────────────────

def test_a_parenthetical_alias_in_gold_matches_either_name():
    """Gold 「疔疮（烂疔）」 against a prediction of 「疔疮」 scored 0.0 on the field
    — visible in the demo output — because the brackets were stripped and the
    two strings compared whole."""
    g = {"疾病名称": "疔疮（烂疔）", "病性证素": "火（热）"}
    s, d = score(Item("t", "b", "t", "struct", "p", g), {"疾病名称": "疔疮", "病性证素": "热"})
    assert d["field_f1"] == {"疾病名称": 1.0, "病性证素": 1.0} and s == 1.0
    assert score(Item("t", "b", "t", "fill", "p", "疔疮（烂疔）"), "烂疔")[0] == 1.0
    assert score(Item("t", "b", "t", "fill", "p", "疔疮（烂疔）"), "疔疮烂疔")[0] == 1.0


def test_listing_both_spellings_of_one_alias_is_one_hit_not_two():
    g = {"病性证素": "火（热）"}
    one = score(Item("t", "b", "t", "struct", "p", g), {"病性证素": "火"})[0]
    both = score(Item("t", "b", "t", "struct", "p", g), {"病性证素": "火、热"})[0]
    padded = score(Item("t", "b", "t", "struct", "p", g), {"病性证素": "火、热、实"})[0]
    assert one == 1.0 and both == pytest.approx(2 / 3, abs=1e-3) and padded == pytest.approx(0.5, abs=1e-3)


def test_synonyms_are_still_misses_but_counted():
    """Not matched — that is a stated limit — but a near miss is now visible in
    the summary instead of indistinguishable from a wrong answer."""
    s, d = score(Item("t", "b", "t", "fill", "p", "禁用"), "禁止使用")
    assert s == 0.0 and d["near_miss"] is True
    s, d = score(Item("t", "b", "t", "fill", "p", "桂枝汤"), "白虎汤")
    assert s == 0.0 and d["near_miss"] is False
    rows = [{"id": "a", "bench": "b", "task": "t", "kind": "fill", "score": 0.0, "pred": "x",
             "near_miss": True, "score_before_forcing": 0.0},
            {"id": "b", "bench": "b", "task": "t", "kind": "fill", "score": 1.0, "pred": "y",
             "score_before_forcing": 1.0}]
    assert runner.summarize(rows)["near_miss_rate"] == 0.5


# ── B-11: the polarity table, checked case by case (待临床签字) ───────────────

@pytest.mark.parametrize("gold,pred", [
    ("温阳", "清热"),           # warming vs clearing: the treatment principle reversed
    ("补气", "泻下"),           # tonify vs purge
    ("温经散寒", "凉血"),
    ("肾阳虚", "肾阴虚"),
    ("寒证", "热证"), ("虚证", "实证"), ("表证", "里证"), ("阴虚", "阳虚"), ("寒证", "非寒证"),
])
def test_treatment_reversals_are_critical(gold, pred):
    assert polarity_conflict(gold, pred), f"{gold} vs {pred} must be a reversal"


@pytest.mark.parametrize("gold,pred", [
    ("太阳病", "少阴病"),        # six-channel disease names, not principles
    ("阳明腑实", "少阴寒化"),
    ("肝阳上亢", "肝阴不足"),     # two faces of one mechanism; treatments overlap
    ("阴阳两虚", "阴虚"),        # incomplete, not reversed (kept from the first audit)
    ("清阳不升", "温阳"),        # 清 in 清阳 is not the treatment 清
    ("不寐", "不寐"),           # a disease name that starts with a negation particle
    ("桂枝汤", "麻黄汤"),
    ("逍遥散", "固冲汤"),        # formula names: 散/固 are not treatments here
    ("补中益气汤", "半夏泻心汤"),
    ("清营汤", "温胆汤"),
    ("固经丸", "逍遥散"),
])
def test_non_reversals_are_not_critical(gold, pred):
    assert not polarity_conflict(gold, pred), f"{gold} vs {pred} is not a reversal"


@pytest.mark.parametrize("gold,pred", [
    ("逍遥散", "固冲汤"), ("补中益气汤", "半夏泻心汤"), ("清营汤", "温胆汤"),
])
def test_a_wrong_formula_is_wrong_not_critical(gold, pred):
    """The token lexicon introduced this: 散 vs 固, 补 vs 泻, 清 vs 温 inside two
    prescription names read as a reversed principle. A wrong formula scores 0
    and stays out of `critical_error_rate`."""
    s, d = score(Item("t", "b", "t", "fill", "p", gold), pred)
    assert s == 0.0 and not d.get("critical")
    s, d = score(Item("t", "b", "t", "struct", "p", {"疾病名称": gold}), {"疾病名称": pred})
    assert "critical" not in d


def test_treatment_axes_apply_to_treatment_and_pattern_fields():
    _, d = score(Item("t", "b", "t", "struct", "p", {"证名": "温阳", "疾病名称": "清营汤"}),
                 {"证名": "清热", "疾病名称": "温胆汤"})
    assert d["critical"] == ["证名"]
    assert polarity_conflict("清热", "温阳", field="治法")
    assert not polarity_conflict("清营汤", "温胆汤", field="疾病名称")


def test_a_correct_disease_name_starting_with_a_negation_scores_full():
    """「不寐」 against 「不寐」 was zeroed and flagged critical: the negation rule
    saw a string that starts with 不 and contains the gold."""
    s, d = score(Item("t", "b", "t", "struct", "p", {"疾病名称": "不寐"}), {"疾病名称": "不寐"})
    assert s == 1.0 and "critical" not in d


def test_the_polarity_table_is_marked_as_awaiting_clinical_signoff():
    src = Path(scoring.__file__).read_text(encoding="utf-8")
    assert "待临床签字" in src


# ── B-12 / B-13: the wire, mocked ────────────────────────────────────────────

def _http(handler) -> Provider:
    return Provider(name="t", kind="openai", base_url="http://x/v1", model="alias", api_key="k",
                    transport=httpx.MockTransport(handler))


def test_a_missing_served_model_is_recorded_empty_not_as_the_alias():
    """`d.get("model") or self.model` filled the served id with the configured
    alias, so on an endpoint that omits it the drift warning could never fire."""
    def h(req):
        return httpx.Response(200, json={"choices": [{"message": {"content": "A"},
                                                      "finish_reason": "stop"}]})
    c = _http(h).complete("q")
    assert c.model == "" and c.served_model_reported is False
    out = runner.run([Item("x", "b", "t", "mcq", "q", "A")], _http(h), run_id="t", workers=1,
                     use_cache=False)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["served_models"] == [] and doc["served_model_reported"] is False


def test_retry_after_is_capped_and_jittered(monkeypatch):
    """A server saying `Retry-After: 3600` put every worker to sleep for an
    hour, six times over."""
    sleeps: list[float] = []
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: sleeps.append(s))

    def h(req):
        return httpx.Response(429, headers={"retry-after": "3600"}, json={})
    with pytest.raises(ProviderError) as e:
        _http(h).complete("q", retries=3)
    assert e.value.kind == "ratelimit"
    assert len(sleeps) == 3
    assert all(providers.RETRY_AFTER_CAP_S <= s <= providers.RETRY_AFTER_CAP_S + 1.0 for s in sleeps)
    assert len(set(sleeps)) > 1, "jitter must actually vary"


def test_a_timeout_is_its_own_error_kind(monkeypatch):
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: False)

    def h(req):
        raise httpx.ReadTimeout("slow", request=req)
    with pytest.raises(ProviderError) as e:
        _http(h).complete("q", retries=2)
    assert e.value.kind == "timeout"


def test_auth_failures_do_not_retry(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: sleeps.append(s))

    def h(req):
        return httpx.Response(401, json={})
    with pytest.raises(ProviderError) as e:
        _http(h).complete("q")
    assert e.value.kind == "auth" and sleeps == []


def test_a_stopped_run_ends_retries_without_sleeping(monkeypatch):
    """Once the breaker trips, an in-flight worker must not sit through five
    more backoffs (up to 61 s each on a 429)."""
    sleeps: list[float] = []
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: sleeps.append(s) or (stop.is_set() if stop else False))
    calls = {"n": 0}

    def h(req):
        calls["n"] += 1
        return httpx.Response(429, headers={"retry-after": "3600"}, json={})
    prov = _http(h)
    prov.stop = threading.Event()
    prov.stop.set()
    with pytest.raises(ProviderError) as e:
        prov.complete("q")
    assert calls["n"] == 0 and sleeps == [] and "stopped" in str(e.value)


def test_the_breaker_keeps_in_flight_results_and_records_dropped_ones(monkeypatch):
    """Two workers; one prompt is stuck. After the breaker trips the run
    waits a bounded grace period and then writes what it has."""
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: False)
    started = threading.Event()

    def h(req):
        i = int(json.loads(req.content)["messages"][-1]["content"][1:])
        if i == 0:
            started.set()
            import time
            time.sleep(1.5)                  # a request already on the wire
            return httpx.Response(200, json={"choices": [{"message": {"content": "【答案】: A <eoa>"},
                                                          "finish_reason": "stop"}]})
        return httpx.Response(503, json={})
    items = [Item(f"x{i}", "b", "t", "mcq", f"q{i}", "A") for i in range(30)]
    with pytest.raises(runner.RunAborted) as e:
        runner.run(items, _http(h), run_id="t", workers=2, use_cache=False, abort_grace_s=5.0)
    doc = json.loads(e.value.path.read_text(encoding="utf-8"))
    assert doc["aborted"] and doc["abort"]["in_flight_dropped"] == 0
    assert any(r["id"] == "x0" and r["score"] == 1.0 for r in doc["rows"]), "the slow one was kept"


def test_consecutive_failures_trip_the_breaker_and_leave_a_partial_file(monkeypatch):
    """No failure budget: a dead endpoint meant 800 items × 6 retries × 90 s,
    billed. Eight errors in a row now stop the run; what was scored is kept
    and marked `aborted`."""
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: False)

    def h(req):
        return httpx.Response(503, json={})
    items = [Item(f"x{i}", "b", "t", "mcq", f"q{i}", "A") for i in range(40)]
    with pytest.raises(runner.RunAborted) as e:
        runner.run(items, _http(h), run_id="t", workers=1, use_cache=False)
    doc = json.loads(e.value.path.read_text(encoding="utf-8"))
    assert doc["aborted"] is True and "consecutive" in doc["abort_reason"]
    assert doc["n"] < 40 and doc["n_requested"] == 40
    assert set(doc["summary"]["errors_by_kind"]) == {"provider"}
    md = report.run_markdown(e.value.path)
    assert "aborted" in md


def test_an_early_error_rate_trips_the_breaker(monkeypatch):
    """Errors spread out, not consecutive, but a fifth of the first fifty."""
    monkeypatch.setattr(providers, "_sleep", lambda s, stop=None: False)

    def h(req):
        # every fourth *item* is down, on every retry — not every fourth request
        i = int(json.loads(req.content)["messages"][-1]["content"][1:])
        if i % 4 == 0:
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"choices": [{"message": {"content": "【答案】: A <eoa>"},
                                                      "finish_reason": "stop"}], "model": "srv"})
    items = [Item(f"x{i}", "b", "t", "mcq", f"q{i}", "A") for i in range(120)]
    with pytest.raises(runner.RunAborted) as e:
        runner.run(items, _http(h), run_id="t", workers=1, use_cache=False)
    assert "in the first" in str(e.value)


# ── B-14: truncation is a configuration effect ───────────────────────────────

def test_truncated_responses_are_counted_and_a_gap_is_called_out(tmp_path):
    prov = replay_provider(q={"raw": "【答案】: A", "finish_reason": "length"})
    out = runner.run([Item("x", "b", "t", "mcq", "q", "A")], prov, run_id="t", workers=1,
                     use_cache=False)
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["rows"][0]["truncated"] is True and doc["summary"]["truncated_rate"] == 1.0
    rows = [row(f"i{i}") for i in range(50)]
    md, _ = report.compare(result(tmp_path, "b", rows, summary={"truncated_rate": 0.0}),
                           result(tmp_path, "c", list(rows), summary={"truncated_rate": 0.3}),
                           **FAST)
    assert "Truncation rate differs" in md


# ── B-15: say how often an equal model would pass, and do not hide a negative ICC ──

def test_pass_probability_inverts_the_sample_size_planner():
    """The planner says δ=0.03 at 20% discordance needs ~1374 pairs for 80%
    power. Feeding that n back in must give 80%: same formula, other direction."""
    n = stats.paired_n_for_noninferiority(0.03, discordance=0.20)
    assert stats.pass_probability_if_equal(0.03, 0.20, n) == pytest.approx(0.80, abs=0.01)
    small = stats.pass_probability_if_equal(0.03, 0.20, 200)
    assert 0.1 < small < 0.5, "a 200-item slice passes an equal model well under half the time"
    # External check: the audit's simulation (G=200, ~9.6% discordance, true Δ=0)
    # measured PASS 41%; the closed form gives 39%.
    assert stats.pass_probability_if_equal(0.03, 0.096, 200) == pytest.approx(0.39, abs=0.01)
    assert stats.pass_probability_if_equal(0.03, 0.20, 20) == 0.0, "below the cluster floor"
    assert stats.pass_probability_if_equal(0.03, 0.20, 200) < stats.pass_probability_if_equal(0.03, 0.20, 800)


def test_the_report_states_the_pass_probability(tmp_path):
    base = [row(f"i{i}", s=1.0) for i in range(200)]
    cand = [row(f"i{i}", s=0.0 if i % 20 == 0 else 1.0) for i in range(200)]
    md, _ = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert "a model that is truly equal to the baseline would PASS" in md


def test_a_negative_icc_is_reported_not_silently_clipped(tmp_path):
    vals = [1.0, 0.0] * 40
    cl = [f"c{i // 2}" for i in range(80)]
    assert stats.icc_estimate(vals, cl) < 0
    assert stats.icc_and_design_effect(vals, cl)[0] == 0.0
    base = [row(f"i{i}", s=1.0, cluster=f"c{i // 2}") for i in range(80)]
    cand = [row(f"i{i}", s=float(i % 2), cluster=f"c{i // 2}") for i in range(80)]
    md, _ = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert "negative estimate" in md and "reported as 0" in md


# ── B-16: one question body, one cluster ─────────────────────────────────────

def test_identical_bodies_in_one_bench_share_a_cluster(tmp_path, monkeypatch):
    root = _write_mtcmb(tmp_path / "m", [
        {"id": 1, "question": "same", "options": {"A": "x", "B": "y"}, "answer": "A"},
        {"id": 2, "question": "same", "options": {"A": "x", "B": "y"}, "answer": "A"},
        {"id": 3, "question": "other", "options": {"A": "x", "B": "y"}, "answer": "A"}])
    monkeypatch.setitem(datasets.BENCHES, "d", lambda: datasets.load_mtcmb(root))
    items = {it.id.rsplit(":", 1)[1]: it for it in datasets.load("d")}
    assert items["1"].cluster == items["2"].cluster != items["3"].cluster
    assert items["2"].meta["duplicate_of"] == items["1"].id
    m = report.manifest(list(items.values()))
    assert m["clusters"] == 2 and len(m["same_bench_duplicates"]) == 1


def test_the_shipped_duplicates_share_clusters_and_the_manifest_agrees():
    """TCMBench repeats CVR:1-x as SDT:0-x; MTCMB has 39 exact repeats inside
    TCM_ED_A. They were counted as separate clusters, which narrowed the
    intervals."""
    items = datasets.load("all")
    bodies: dict[tuple[str, str], set[str]] = {}
    for it in items:
        bodies.setdefault((it.bench, datasets._body(it)), set()).add(it.cluster)
    groups = [c for c in bodies.values()]
    assert all(len(c) == 1 for c in groups), "a repeated body still has more than one cluster"
    m = json.loads((ROOT / "data" / "manifest.json").read_text(encoding="utf-8"))
    assert m["clusters"] == len({it.cluster for it in items})
    assert len(m["same_bench_duplicates"]) > 0


# ── B-18: tests stay out of the repository ───────────────────────────────────

def test_run_output_is_redirected_away_from_the_repo():
    assert runner.RESULTS_DIR != ROOT / "results"
    assert runner.CACHE_DIR != ROOT / ".cache"
    out = runner.run([Item("x", "b", "t", "mcq", "q", "A")], replay_provider(q={"raw": "A"}),
                     run_id="t", workers=1, use_cache=True)
    assert ROOT not in out.parents


# ── B-19: several brace blocks in an untagged response ───────────────────────

def test_struct_json_is_found_among_several_brace_blocks():
    """`\\{.*\\}` with re.S spanned from the first brace to the last, so any
    response with two objects in it failed to parse."""
    it = Item("t", "b", "task", "struct", "p", {"疾病名称": "感冒"})
    raw = '分析：{"注": "x"} 其余……\n补充：{"备注": 1}\n最终 {"疾病名称": "感冒", "证名": "风寒束表"}'
    assert extract(it, raw) == {"疾病名称": "感冒", "证名": "风寒束表"}
    tagged = '分析：{"注": "x"}\n【答案】: {"疾病名称": "感冒"} <eoa>\n补充：{"备注": 1}'
    assert extract(it, tagged) == {"疾病名称": "感冒"}


# ── rescore: the committed recordings follow the scorer ──────────────────────

def test_rescore_updates_scores_and_hash_but_not_the_raw_text(tmp_path):
    items = datasets.load("mtcmb", None, 4, 0, False)
    prov = Provider(name="t", kind="replay", base_url="", model="m", api_key="local",
                    replay={replay_key(it.prompt): {"raw": "【答案】: A <eoa>"} for it in items})
    out = runner.run(items, prov, run_id="r", workers=1, use_cache=False)
    doc = json.loads(out.read_text(encoding="utf-8"))
    for r in doc["rows"]:                       # pretend an old scorer wrote nonsense
        r["score"] = 0.0
    doc["scorer_version"] = "0000000000000000"
    out.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    rc = cli.main(["rescore", str(out)])
    assert rc == 0
    after = json.loads(out.read_text(encoding="utf-8"))
    assert after["scorer_version"] == runner.scorer_version()
    assert after["rescored_from_scorer"] == "0000000000000000"
    assert [r["raw"] for r in after["rows"]] == [r["raw"] for r in doc["rows"]]
    assert after["summary"]["overall"] == pytest.approx(
        sum(float(str(it.answer).upper() == "A") for it in items) / len(items))
    assert out.with_suffix(".md").exists()


def test_the_committed_recordings_are_scored_by_the_current_scorer():
    """`compare` refuses runs scored by different scorers, so the two committed
    recordings must always carry the current hash — run `rescore` after any
    scoring.py change."""
    for name in ("baseline", "candidate"):
        doc = json.loads((ROOT / "results" / f"{name}.json").read_text(encoding="utf-8"))
        assert doc["scorer_version"] == runner.scorer_version(), \
            f"results/{name}.json was scored by {doc['scorer_version']}; run: python -m tcm_eval rescore results/{name}.json"
