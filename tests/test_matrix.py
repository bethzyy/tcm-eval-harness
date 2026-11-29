"""`matrix` is a view, not a verdict — these tests lock both halves of that."""

import json
from pathlib import Path

import pytest

from tcm_eval import cli, matrix, report


def _doc(run_id, rows, *, model="m", provider="p", overall=None, ffrate=None, aborted=False):
    d = {
        "schema_version": "1.0",
        "run_id": run_id,
        "provider": provider,
        "model": model,
        "scorer_version": "deadbeef",
        "rows": rows,
        "n": len(rows),
        "n_requested": len(rows),
        "summary": {},
        "aborted": aborted,
    }
    if overall is not None:
        d["summary"]["overall"] = overall
    if ffrate is not None:
        d["summary"]["format_failure_rate"] = ffrate
    return d


def _row(task, score, *, error=None):
    r = {"item_id": f"{task}-{score}", "task": task, "score": score}
    if error is not None:
        r["error"] = error
    return r


def test_tasks_follow_first_run_order_then_new_ones_append():
    a = _doc("a", [_row("ED_B", 0.9), _row("ED_A", 0.8)])
    b = _doc("b", [_row("ED_A", 0.7), _row("LitData", 0.5)])
    res = matrix.build([("a", a), ("b", b)])
    assert [r["task"] for r in res["tasks"]] == ["ED_B", "ED_A", "LitData"]


def test_missing_task_renders_dash_and_says_so():
    a = _doc("a", [_row("ED_A", 0.8)])
    b = _doc("b", [_row("ED_A", 0.6), _row("PR", 0.2)])
    res = matrix.build([("a", a), ("b", b)])
    pr = next(r for r in res["tasks"] if r["task"] == "PR")
    assert pr["values"][0] is None
    assert "—" in res["markdown"]
    assert any("no scored rows for: PR" in w for w in res["warnings"])


def test_error_rows_do_not_enter_any_mean():
    a = _doc("a", [_row("ED_A", 1.0), _row("ED_A", 0.0, error="timeout"), _row("ED_A", 1.0)])
    res = matrix.build([("a", a)])
    assert res["tasks"][0]["values"][0] == pytest.approx(1.0)
    assert res["columns"][0]["n_scored"] == 2
    assert any("1 error row" in w for w in res["warnings"])


def test_overall_prefers_the_runs_own_summary_then_falls_back_to_row_mean():
    with_summary = _doc("a", [_row("ED_A", 0.5)], overall=0.123)
    no_summary = _doc("b", [_row("ED_A", 0.5), _row("PR", 0.25)])
    res = matrix.build([("a", with_summary), ("b", no_summary)])
    assert res["columns"][0]["overall"] == pytest.approx(0.123)
    assert res["columns"][1]["overall"] == pytest.approx(0.375)


def test_format_failure_says_na_instead_of_zero():
    a = _doc("a", [_row("ED_A", 0.5)], ffrate=0.084)
    b = _doc("b", [_row("ED_A", 0.5)])
    res = matrix.build([("a", a), ("b", b)])
    assert "8.4%" in res["markdown"]
    assert "n/a" in res["markdown"]


def test_aborted_run_is_flagged_not_silently_averaged():
    a = _doc("a", [_row("ED_A", 0.5)], aborted=True)
    res = matrix.build([("a", a)])
    assert any("aborted" in w for w in res["warnings"])


def test_markdown_carries_the_ordinal_warning_and_the_legend():
    a = _doc("a", [_row("ED_A", 0.5)], model="glm-4.5-air", provider="glm")
    res = matrix.build([("a", a)])
    assert "mixes metrics" in res["markdown"]
    assert "glm-4.5-air (glm), 1/1 scored" in res["markdown"]


def test_csv_header_and_rows_match_the_markdown_order():
    a = _doc("a", [_row("ED_B", 0.9), _row("ED_A", 0.8)])
    res = matrix.build([("a", a)])
    lines = res["csv"].strip().split("\n")
    assert lines[0] == "task,a"
    assert lines[1].startswith("ED_B,")
    assert lines[2].startswith("ED_A,")
    assert lines[3].startswith("overall,")


def test_build_refuses_an_empty_list():
    with pytest.raises(report.ReportError):
        matrix.build([])


def test_load_labels_by_run_id_and_falls_back_to_the_file_stem(tmp_path):
    p1 = tmp_path / "renamed.json"
    p1.write_text(json.dumps(_doc("real-run-id", [_row("ED_A", 1.0)])), encoding="utf-8")
    # A legacy (pre-1.0) file has no `run_id` to label it with, and is accepted
    # with a warning rather than refused — that is what the fallback is for.
    p2 = tmp_path / "stem-only.json"
    d = _doc("", [_row("ED_A", 1.0)])
    d.pop("run_id")
    d.pop("schema_version")
    p2.write_text(json.dumps(d), encoding="utf-8")
    docs = matrix.load([p1, p2])
    assert [label for label, _ in docs] == ["real-run-id", "stem-only"]


def test_load_rejects_a_file_that_is_not_a_run(tmp_path):
    p = tmp_path / "nope.json"
    p.write_text(json.dumps({"hello": 1}), encoding="utf-8")
    with pytest.raises(report.ReportError):
        matrix.load([p])


def test_cli_writes_both_files_and_still_exits_zero(tmp_path, capsys):
    p1 = tmp_path / "a.json"
    p2 = tmp_path / "b.json"
    p1.write_text(json.dumps(_doc("a", [_row("ED_A", 0.8)])), encoding="utf-8")
    p2.write_text(json.dumps(_doc("b", [_row("ED_A", 0.6)])), encoding="utf-8")
    out, csvp = tmp_path / "t.md", tmp_path / "t.csv"
    code = cli.main(["matrix", str(p1), str(p2), "--out", str(out), "--csv", str(csvp)])
    assert code == 0
    assert "0.800" in out.read_text(encoding="utf-8")
    assert "task,a,b" in csvp.read_text(encoding="utf-8")
    assert "### 2 run(s)" in capsys.readouterr().out


def test_prescription_rulers_appear_only_when_a_run_carries_task2():
    plain = _doc("a", [_row("TCM_PR", 0.2)])
    assert "prescription rulers" not in matrix.build([("a", plain)])["markdown"]

    d = _doc("a", [_row("TCM_PR", 0.2)])
    d["summary"]["task2"] = {"mtcmb/TCM_PR": {"n": 1, "official": 0.30, "normalised": 0.40}}
    md = matrix.build([("a", d)])["markdown"]
    assert "prescription rulers" in md
    assert "0.300" in md and "0.400" in md


def test_prescription_block_finds_the_scored_row_under_the_bare_task_name():
    """summary keys carry the bench prefix (`mtcmb/TCM_PR`), the main table does
    not. Reading the scored column under the prefixed key printed "—" for every
    model, which silently dropped the one number the block exists to contrast."""
    d = _doc("a", [_row("TCM_PR", 0.2), _row("TCM_PR", 0.4)])
    d["summary"]["task2"] = {"mtcmb/TCM_PR": {"n": 2, "official": 0.30, "normalised": 0.40}}
    md = matrix.build([("a", d)])["markdown"]
    assert "| our scored column (F1, above) | 0.300 |" in md
