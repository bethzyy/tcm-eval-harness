# -*- coding: utf-8 -*-
import math

import pytest

from tcm_eval.stats import bootstrap_delta, mcnemar, min_n_for_half_width, wilson


def test_wilson_stays_inside_zero_one_at_the_edges():
    """The normal approximation returns (1.0, 1.0) for 5/5 and negative bounds
    near 0. Wilson is used precisely because it does neither."""
    lo, hi = wilson(5, 5)
    assert 0.0 < lo < 1.0 and hi == pytest.approx(1.0, abs=1e-9)
    lo, hi = wilson(0, 5)
    assert lo == pytest.approx(0.0, abs=1e-9) and 0.0 < hi < 1.0


def test_wilson_interval_narrows_as_n_grows():
    w = [wilson(n // 2, n)[1] - wilson(n // 2, n)[0] for n in (10, 100, 1000)]
    assert w[0] > w[1] > w[2]


def test_wilson_on_a_single_item_is_almost_useless():
    """n=1 must produce an interval so wide that no one reads the point estimate."""
    lo, hi = wilson(1, 1)
    assert hi - lo > 0.75


def test_wilson_degenerate_n():
    assert wilson(0, 0) == (0.0, 1.0)


@pytest.mark.parametrize("b,c,sig", [
    (0, 0, False),      # no disagreements at all
    (3, 1, False),      # 4 disagreements: nowhere near significant
    (1, 3, False),
    (15, 2, True),      # 17 disagreements, lopsided
    (30, 30, False),    # many disagreements, perfectly balanced
])
def test_mcnemar(b, c, sig):
    p = mcnemar(b, c)
    assert (p < 0.05) is sig, f"b={b} c={c} p={p}"


def test_mcnemar_is_symmetric():
    assert mcnemar(12, 3) == mcnemar(3, 12)


def test_bootstrap_recovers_a_known_delta():
    pairs = [(1.0, 1.0)] * 90 + [(1.0, 0.0)] * 10        # candidate is 10 points worse
    d, lo, hi = bootstrap_delta(pairs, iters=2000, seed=1)
    assert d == pytest.approx(-0.10)
    assert lo < -0.10 + 1e-9 < hi or (lo <= d <= hi)
    assert hi < 0, "a real 10-point drop should have an interval clear of zero"


def test_bootstrap_interval_covers_zero_when_nothing_happened():
    pairs = [(1.0, 1.0)] * 50 + [(0.0, 0.0)] * 50
    d, lo, hi = bootstrap_delta(pairs, iters=2000, seed=1)
    assert d == 0.0 and lo <= 0.0 <= hi


def test_bootstrap_is_reproducible():
    pairs = [(1.0, 0.0)] * 7 + [(0.0, 1.0)] * 5 + [(1.0, 1.0)] * 40
    assert bootstrap_delta(pairs, iters=1000, seed=42) == bootstrap_delta(pairs, iters=1000, seed=42)


def test_bootstrap_handles_partial_credit():
    pairs = [(0.5, 0.75)] * 40
    d, lo, hi = bootstrap_delta(pairs, iters=500, seed=0)
    assert d == pytest.approx(0.25)


def test_sample_size_rule_of_thumb():
    assert min_n_for_half_width(0.10) == 97
    assert min_n_for_half_width(0.05) == 385
