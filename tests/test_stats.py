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
    # The second disjunct used to be `lo <= d <= hi`, which is true of any
    # percentile bootstrap centred on d — i.e. it asserted nothing. The interval
    # has to actually contain the truth, and be narrow enough to be a statement.
    assert lo <= -0.10 <= hi, "the interval must cover the value it is estimating"
    assert hi - lo < 0.20, "a 100-item interval this wide is not saying anything"
    assert hi < 0, "a real 10-point drop should have an interval clear of zero"


def test_bootstrap_interval_covers_zero_when_nothing_happened():
    """Every pair is tied, so every resample gives exactly 0 and the interval is
    the single point {0}. `lo <= 0 <= hi` passes on a zero-width interval, which
    is why this test used to give false comfort about precisely the degenerate
    case that let the gate pass a four-item slice. Assert the degeneracy
    explicitly instead, so it is documented rather than hidden."""
    pairs = [(1.0, 1.0)] * 50 + [(0.0, 0.0)] * 50
    d, lo, hi = bootstrap_delta(pairs, iters=2000, seed=1)
    assert d == 0.0 and lo == 0.0 == hi, "tied pairs collapse the interval to a point"


def test_a_partly_disagreeing_run_gets_an_interval_with_width():
    """The companion to the test above: as soon as items actually move, the
    interval has to stop being a point."""
    pairs = [(1.0, 1.0)] * 80 + [(1.0, 0.0)] * 10 + [(0.0, 1.0)] * 10
    _, lo, hi = bootstrap_delta(pairs, iters=2000, seed=1)
    assert hi > lo, "a run with real disagreement cannot have a zero-width interval"


def test_bootstrap_is_reproducible():
    pairs = [(1.0, 0.0)] * 7 + [(0.0, 1.0)] * 5 + [(1.0, 1.0)] * 40
    assert bootstrap_delta(pairs, iters=1000, seed=42) == bootstrap_delta(pairs, iters=1000, seed=42)


def test_bootstrap_handles_partial_credit():
    """Forty identical pairs make every resample identical, so this only ever
    checked the point estimate. Keep that case — the arithmetic on fractional
    scores is worth pinning — but add one where the credit actually varies, so
    the interval is exercised too."""
    pairs = [(0.5, 0.75)] * 40
    d, lo, hi = bootstrap_delta(pairs, iters=500, seed=0)
    assert d == pytest.approx(0.25)
    assert lo == hi == pytest.approx(0.25), "identical pairs give a degenerate interval"

    varied = [(0.5, 0.75)] * 30 + [(0.5, 0.25)] * 10 + [(0.5, 0.5)] * 60
    d2, lo2, hi2 = bootstrap_delta(varied, iters=2000, seed=0)
    assert d2 == pytest.approx((0.25 * 30 - 0.25 * 10) / 100)
    assert lo2 < d2 < hi2, "varying partial credit must produce a real interval"


def test_sample_size_rule_of_thumb():
    assert min_n_for_half_width(0.10) == 97
    assert min_n_for_half_width(0.05) == 385
