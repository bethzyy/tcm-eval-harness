# -*- coding: utf-8 -*-
"""The gate is calibrated: simulation with a known true Δ (tools/calibrate.py).

    pytest -m slow tests/test_calibration_slow.py          # ~10-25 min on 8+ cores
    TCM_EVAL_CALIBRATION_REPS=200 pytest -m slow ...        # more replicates, tighter

The first test is fast and always runs: it checks the simulator itself produces
the Δ, discordance and intra-cluster correlation it claims to, because a
calibration study with a wrong data-generating process calibrates nothing.
"""
from __future__ import annotations

import importlib
import os
import random
import sys
from pathlib import Path

import pytest

from tcm_eval import stats

ROOT = Path(__file__).resolve().parents[1]


def _calibrate():
    # Imported by name from tools/, not from a file location: the study runs in
    # worker processes, and a spawned worker re-imports the module by name.
    tools = str(ROOT / "tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
    return importlib.import_module("calibrate")


@pytest.mark.parametrize("rho,delta", [(0.0, -0.06), (0.3, 0.0), (0.6, 0.03)])
def test_simulator_has_the_stated_delta_discordance_and_icc(rho, delta):
    cal = _calibrate()
    rng = random.Random(f"dgp:{rho}:{delta}")
    pairs, clusters = cal.simulate_pairs(rng, g=6000, m=3, rho=rho, psi=0.2, true_delta=delta)
    d = [c - b for b, c in pairs]
    n = len(d)
    assert sum(d) / n == pytest.approx(delta, abs=0.01)
    assert sum(1 for x in d if x) / n == pytest.approx(0.2, abs=0.01)
    assert stats.icc_estimate(d, clusters) == pytest.approx(rho, abs=0.04)


def test_simulator_rejects_impossible_cells():
    cal = _calibrate()
    with pytest.raises(ValueError):
        cal.simulate_pairs(random.Random(0), 5, 3, rho=0.3, psi=0.02, true_delta=-0.06)
    with pytest.raises(ValueError):
        cal.simulate_pairs(random.Random(0), 5, 3, rho=1.3, psi=0.2, true_delta=0.0)


@pytest.mark.slow
def test_shipped_gate_meets_the_false_pass_target_on_the_decision_grid():
    """The v0.5 decision (docs/calibration-followup.md): cluster-robust t at the
    calibrated one-sided α passes a regression exactly at −δ at most ~5% of the
    time on G 30/67/200 × ρ 0/0.3. Independent seeds (offset) from the ones the
    decision was read off; the tolerance is one Monte-Carlo SE at 1,000 reps."""
    cal = _calibrate()
    reps = int(os.environ.get("TCM_EVAL_CALIBRATION_REPS", "1000"))
    rows = cal.run_study(reps=reps, iters=100, grid_g=(30, 67, 200), grid_rho=(0.0, 0.3),
                         grid_delta=(-0.03,), rep_offset=500000)
    assert {r["method"] for r in rows} == {stats.INTERVAL_METHOD}
    pooled = sum(r["pass"] for r in rows) / len(rows)
    assert pooled <= 0.05 + (0.05 * 0.95 / (reps * len(rows))) ** 0.5, pooled


@pytest.mark.slow
def test_gate_is_calibrated_over_the_audit_grid():
    cal = _calibrate()
    reps = int(os.environ.get("TCM_EVAL_CALIBRATION_REPS", "100"))
    rows = cal.run_study(reps=reps, iters=int(os.environ.get("TCM_EVAL_CALIBRATION_ITERS", "2000")))
    assert len(rows) == 4 * 3 * 4
    failures = cal.check_acceptance(rows)
    assert failures == [], "\n".join(failures)
    # A regression twice the margin on the largest slice must mostly FAIL, not slip through.
    worst = [r for r in rows if r["G"] == 460 and r["true_delta"] == -0.06]
    assert all(r["pass"] <= 0.01 for r in worst)
    # FAIL needs the *upper* bound below −δ, and at ρ = 0.6 (n_eff ≈ 627) a true
    # Δ of −2δ puts that at about a coin flip under either gate (≈ 0.49 at the
    # 91% level, ≈ 0.51 at 90%); P4-E's "≥ 0.5 everywhere" sat on that line.
    assert all(r["fail"] >= (0.5 if r["rho"] <= 0.3 else 0.4) for r in worst), \
        [(r["rho"], r["fail"]) for r in worst]
