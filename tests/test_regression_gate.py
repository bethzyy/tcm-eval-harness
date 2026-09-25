# -*- coding: utf-8 -*-
"""The gate's contract.

It must block a real regression, must not block on infrastructure noise or on a
different slice, and — the part v0.1 got backwards — must refuse to pass a run
that was simply too small to tell. "We could not prove it got worse" is not the
same statement as "it did not get worse", and only the second one justifies a
release.
"""
import json

import pytest

from tcm_eval import report


def row(i, task="TCM_ED_A", s=1.0, fp="abc", err=False, cluster=None):
    r = {"id": i, "bench": "mtcmb", "task": task, "score": s, "pred": "B",
         "gold": "B", "fingerprint": fp, "cluster": cluster or i}
    if err:
        r.update(error=True, score=None)
    return r


def result(tmp_path, name, rows, model="m1", **extra):
    p = tmp_path / f"{name}.json"
    doc = {"run_id": name, "provider": "p", "model": model, "rows": rows}
    doc.update(extra)
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


FAST = dict(iters=3000)


# ── the direction of proof ───────────────────────────────────────────────────

def test_an_identical_large_run_passes(tmp_path):
    rows = [row(f"i{i}") for i in range(600)]
    md, v = report.compare(result(tmp_path, "b", rows), result(tmp_path, "c", list(rows)), **FAST)
    assert v == "PASS"


def test_two_byte_identical_runs_pass_at_any_size(tmp_path):
    """A deliberate property of paired analysis: when no item moved, the paired
    difference is exactly zero on every item and there is nothing left to be
    uncertain about. Sample size governs the precision of a *difference*, and
    here the difference is not merely small, it is absent."""
    rows = [row(f"i{i}", s=1.0 if i % 2 else 0.0) for i in range(12)]
    _, v = report.compare(result(tmp_path, "b", rows), result(tmp_path, "c", list(rows)), **FAST)
    assert v == "PASS"


def test_a_small_slice_with_real_disagreement_is_inconclusive(tmp_path):
    """Three flips out of forty is a 7.5-point drop — well past δ — and still not
    evidence either way at this size. The gate refuses to call it, names the
    sample size it would need, and blocks. This is the case v0.1 passed."""
    base = [row(f"i{i}", s=1.0) for i in range(40)]
    cand = [row(f"i{i}", s=0.0 if i < 3 else 1.0) for i in range(40)]
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert v == "INCONCLUSIVE"
    assert "needs roughly" in md
    assert "blocking result, not a pass" in md


def test_inconclusive_is_a_distinct_exit_code(tmp_path):
    """CI has to be able to tell "we checked and it is fine" from "we could not
    check", so the two get different exit codes rather than sharing one."""
    from tcm_eval.cli import EXIT
    assert EXIT["PASS"] == 0 and EXIT["FAIL"] == 1 and EXIT["INCONCLUSIVE"] == 2


def test_a_real_regression_fails(tmp_path):
    base = [row(f"i{i}", s=1.0) for i in range(400)]
    cand = [row(f"i{i}", s=0.0 if i < 120 else 1.0) for i in range(400)]
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert v == "FAIL"
    assert "120 ✓→✗" in md


def test_a_drop_smaller_than_the_margin_still_passes(tmp_path):
    """δ is a margin of indifference, not a detection threshold: a 1-point drop
    on a big slice is measurable and deliberately tolerated."""
    base = [row(f"i{i}", s=1.0) for i in range(2000)]
    cand = [row(f"i{i}", s=0.0 if i < 20 else 1.0) for i in range(2000)]
    _, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand),
                          delta=0.03, **FAST)
    assert v == "PASS"


# ── things that must never read as a regression ──────────────────────────────

def test_provider_errors_never_count_as_a_regression(tmp_path):
    """The bug that makes most home-grown eval scripts useless: a 429 from the
    API looks exactly like the model getting dumber. Error rows are excluded
    from every mean — but only *a few* of them. The second audit found this
    test pinning "100 errors in 600 still PASS" as the contract, which is
    survivorship: a candidate that times out on its hardest items is then
    measured on the easy ones. So: errors are never a regression, and many
    errors are never a pass either."""
    base = [row(f"i{i}", s=float(i % 4 != 0)) for i in range(600)]
    few = [row(f"i{i}", err=True) if i % 100 == 1 else row(f"i{i}", s=float(i % 4 != 0))
           for i in range(600)]
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", few), **FAST)
    assert v == "PASS", "a handful of rate-limited rows must be excluded, not scored 0"
    assert "provider errors excluded: 6" in md

    many = [row(f"i{i}", s=float(i % 4 != 0)) for i in range(500)] + \
           [row(f"i{i}", err=True) for i in range(500, 600)]
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", many), **FAST)
    assert v == "INCONCLUSIVE", "losing a sixth of the slice to errors is not a pass"
    assert "candidate_error_rate" in md and "provider errors excluded: 100" in md


def test_only_shared_items_are_compared(tmp_path):
    """A 48-item slice against a 100-item slice must not read as a change."""
    base = [row(f"i{i}", s=1.0) for i in range(600)]
    cand = [row(f"i{i}", s=1.0) for i in range(300)]
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert v == "PASS"
    assert "shared items: 300" in md
    assert "only-in-baseline 300" in md


# ── warnings that stop a meaningless comparison ──────────────────────────────

def test_prompt_drift_is_surfaced(tmp_path):
    base = [row(f"i{i}", fp="v1") for i in range(50)]
    cand = [row(f"i{i}", fp="v2") for i in range(50)]
    md, _ = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert "Prompt drift on 50" in md


def test_a_changed_scorer_is_called_out(tmp_path):
    """`compare` reads scores written at run time, so editing the scorer and
    re-comparing shows nothing — both files still hold the old numbers. The
    report has to say the two runs are not comparable."""
    rows = [row(f"i{i}") for i in range(50)]
    md, _ = report.compare(result(tmp_path, "b", rows, scorer_version="aaa"),
                           result(tmp_path, "c", list(rows), scorer_version="bbb"), **FAST)
    assert "different versions of `scoring.py`" in md


def test_a_moved_model_alias_is_called_out(tmp_path):
    """`glm-4.7` is a pointer. If the served id changed underneath, the two runs
    are different models wearing the same name."""
    rows = [row(f"i{i}") for i in range(50)]
    md, _ = report.compare(result(tmp_path, "b", rows, served_models=["glm-4.7-0601"]),
                           result(tmp_path, "c", list(rows), served_models=["glm-4.7-0912"]), **FAST)
    assert "the alias moved" in md


def test_mismatched_forcing_settings_are_called_out(tmp_path):
    rows = [row(f"i{i}") for i in range(50)]
    md, _ = report.compare(result(tmp_path, "b", rows, forcing="off"),
                           result(tmp_path, "c", list(rows), forcing="all"), **FAST)
    assert "answer-forcing" in md


# ── clustering ───────────────────────────────────────────────────────────────

def test_clustered_items_do_not_inflate_the_sample(tmp_path):
    """Five sub-questions about one case are one observation. If the gate counted
    them as five, a 200-question slice drawn from 40 cases would look five times
    more decisive than it is."""
    base, cand = [], []
    for case in range(40):
        for k in range(5):
            i = f"c{case}-{k}"
            base.append(row(i, cluster=f"case{case}", s=1.0))
            cand.append(row(i, cluster=f"case{case}", s=0.0 if case < 8 else 1.0))
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert "effective n" in md
    assert "design effect" in md
    # Eight whole cases out of forty collapsing is a 20-point drop; it should
    # still be caught, but the report must not claim n=200 worth of precision.
    assert v == "FAIL"


# ── per-task diagnostics ─────────────────────────────────────────────────────

def test_per_task_rows_are_diagnostics_not_verdicts(tmp_path):
    """A task can be red while the overall gate passes: seventeen tasks tested at
    once produce false alarms, so per-task findings are corrected for
    multiplicity and only `--strict` lets them block."""
    base = [row(f"a{i}", task="A", s=1.0) for i in range(40)] + \
           [row(f"b{i}", task="B", s=1.0) for i in range(2000)]
    cand = [row(f"a{i}", task="A", s=0.0) for i in range(40)] + \
           [row(f"b{i}", task="B", s=1.0) for i in range(2000)]
    md, v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand), **FAST)
    assert v == "PASS"
    assert "🔴" in md
    _, strict_v = report.compare(result(tmp_path, "b", base), result(tmp_path, "c", cand),
                                 strict=True, **FAST)
    assert strict_v == "FAIL"
