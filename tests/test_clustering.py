# -*- coding: utf-8 -*-
"""Clustering: several questions about one case are one observation.

TCMBench asks three to five sub-questions off a single `share_content` case
body, and a model that misreads the case misses all of them together. Counting
them as independent draws inflates the sample size and shrinks every interval,
which is how an eval reports more confidence than it earned.
"""
import pytest

from tcm_eval import datasets
from tcm_eval.stats import (cluster_bootstrap_delta, cluster_mean_ci, clustered_mcnemar,
                            icc_and_design_effect, noninferiority, paired_n_for_noninferiority)


# ── the loaders have to mark the clusters ────────────────────────────────────

def test_case_sub_questions_share_a_cluster_id():
    items = datasets.load("tcmbench-demo")
    sizes: dict[str, int] = {}
    for it in items:
        sizes[it.cluster] = sizes.get(it.cluster, 0) + 1
    assert max(sizes.values()) > 1, "case-based tasks must group their sub-questions"


def test_a_standalone_item_is_its_own_cluster():
    items = [it for it in datasets.load("mtcmb") if it.task == "TCM_ED_A"]
    assert len({it.cluster for it in items[:50]}) == 50


def test_a_shuffled_copy_stays_in_the_original_cluster():
    """An item and its option-permuted twin are one observation. Treating them as
    two would silently double the apparent sample size of the robustness probe."""
    item = next(it for it in datasets.load("mtcmb") if isinstance(it.options, dict))
    assert datasets.perturb_shuffle(item, 0).cluster == item.cluster


def test_shuffling_preserves_a_multi_line_case_body():
    """v0.1 rebuilt the stem as `prompt.split("\\n\\n",1)[1].split("\\n")[0]`, so a
    multi-line case was truncated to its first line and the probe compared two
    different questions."""
    item = next(it for it in datasets.load("mtcmb")
                if isinstance(it.options, dict) and len(it.prompt.split("\n")) > 6)
    shuffled = datasets.perturb_shuffle(item, 0)
    assert len(shuffled.prompt) > len(item.prompt) * 0.8
    assert set(shuffled.options.values()) == set(item.options.values())
    assert shuffled.options[shuffled.answer] == item.options[item.answer]


# ── the statistics ───────────────────────────────────────────────────────────

def test_clustering_widens_the_interval():
    """Same 100 numbers. Told they come from 20 cases of 5, the interval must be
    wider than when each is its own independent draw."""
    values = ([1.0] * 5 + [0.0] * 5) * 10
    _, ilo, ihi = cluster_mean_ci(values)
    _, clo, chi = cluster_mean_ci(values, [f"case{i // 5}" for i in range(100)])
    assert (chi - clo) > (ihi - ilo)


def test_icc_is_one_when_a_case_decides_everything():
    values = [1.0] * 50 + [0.0] * 50
    rho, deff, n_eff = icc_and_design_effect(values, [f"c{i // 5}" for i in range(100)])
    assert rho == pytest.approx(1.0, abs=0.01)
    assert deff == pytest.approx(5.0, abs=0.1)
    assert n_eff == pytest.approx(20, abs=1)


def test_icc_is_zero_when_cases_carry_no_information():
    values = [float(i % 2) for i in range(100)]
    rho, deff, n_eff = icc_and_design_effect(values, [f"c{i // 5}" for i in range(100)])
    assert rho == pytest.approx(0.0, abs=0.05)
    assert n_eff == pytest.approx(100, abs=5)


def test_cluster_bootstrap_matches_item_bootstrap_when_every_item_is_alone():
    pairs = [(1.0, 1.0)] * 40 + [(1.0, 0.0)] * 10
    a = cluster_bootstrap_delta(pairs, None, iters=2000, seed=7)
    b = cluster_bootstrap_delta(pairs, [str(i) for i in range(50)], iters=2000, seed=7)
    assert a[0] == pytest.approx(b[0])


def test_clustered_mcnemar_does_not_count_one_case_five_times():
    """Four cases whose five sub-questions all flip is four observations. The
    unclustered test would see twenty and call it overwhelming."""
    pairs, clusters = [], []
    for case in range(4):
        for _ in range(5):
            pairs.append((1.0, 0.0))
            clusters.append(f"case{case}")
    p_clustered = clustered_mcnemar(pairs, clusters)
    p_naive = clustered_mcnemar(pairs, [str(i) for i in range(20)])
    assert p_clustered > p_naive


# ── the sample size nobody wants to hear ─────────────────────────────────────

def test_sample_size_requirement_is_reported_honestly():
    assert paired_n_for_noninferiority(0.03) > 1000
    assert paired_n_for_noninferiority(0.05) < paired_n_for_noninferiority(0.03)


def test_clustered_data_reaches_a_verdict_more_slowly():
    """The same 200 rows, once as 200 independent items and once as 40 cases of
    five. The clustered reading must not be more decisive than the flat one."""
    pairs = [(1.0, 1.0)] * 180 + [(1.0, 0.0)] * 20
    clusters = [f"case{i // 5}" for i in range(200)]
    flat = noninferiority(pairs, 0.03, None, iters=3000)
    grouped = noninferiority(pairs, 0.03, clusters, iters=3000)
    assert (grouped[3] - grouped[2]) >= (flat[3] - flat[2]) - 1e-9
