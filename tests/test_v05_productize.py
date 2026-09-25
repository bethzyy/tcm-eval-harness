# -*- coding: utf-8 -*-
"""v0.5 merge points: verdict.json 1.0, schema-version gate on compare, the new
subcommands, packaging-aware paths, and the interval methods."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from tcm_eval import cli, datasets, paths, providers, report, runner, stats

ROOT = Path(__file__).resolve().parents[1]


def row(i, s=1.0, cluster=None, err=False):
    r = {"id": i, "bench": "mtcmb", "task": "TCM_ED_A", "kind": "mcq", "score": s, "pred": "B",
         "gold": "B", "fingerprint": "f", "cluster": cluster or i}
    if err:
        r.update(error=True, score=None)
    return r


def result(tmp_path, name, rows, **extra):
    p = tmp_path / f"{name}.json"
    doc = {"run_id": name, "provider": "p", "model": "m", "scorer_version": "s",
           "summary": {"n": len(rows), "overall": 0.0, "errors": 0}, "rows": rows}
    doc.update(extra)
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


# ── compare validates the schema version first (SPEC §5) ─────────────────────

def test_a_different_run_schema_major_is_refused_with_exit_3(tmp_path):
    rows = [row(f"i{i}") for i in range(40)]
    b = result(tmp_path, "b", rows, schema_version="1.0")
    c = result(tmp_path, "c", rows, schema_version="2.0")
    out = tmp_path / "verdict.json"
    assert cli.main(["compare", str(b), str(c), "--iters", "500", "--verdict-out", str(out)]) == 3
    assert not out.exists(), "exit 3 must not write a verdict"


def test_a_legacy_run_is_compared_with_a_warning(tmp_path):
    rows = [row(f"i{i}") for i in range(40)]
    res = report.compare_full(result(tmp_path, "b", rows), result(tmp_path, "c", rows,
                                                                  schema_version="1.0"), iters=500)
    assert res["verdict"] == "PASS"
    assert any("legacy" in w for w in res["schema_warnings"])
    assert "legacy run file" in res["markdown"]


def test_a_newer_minor_is_compared_with_a_warning(tmp_path):
    rows = [row(f"i{i}") for i in range(40)]
    res = report.compare_full(result(tmp_path, "b", rows, schema_version="1.0"),
                              result(tmp_path, "c", rows, schema_version="1.3"), iters=500)
    assert res["verdict"] == "PASS"
    assert any("1.3" in w for w in res["schema_warnings"])


def test_a_1x_run_missing_required_keys_is_refused(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"schema_version": "1.0", "run_id": "x", "rows": []}), encoding="utf-8")
    with pytest.raises(report.SchemaError):
        report.compare_full(p, p, iters=200)


# ── verdict.json 1.0 (SPEC §4) ───────────────────────────────────────────────

def test_verdict_json_carries_the_1_0_fields(tmp_path):
    out = tmp_path / "verdict.json"
    rc = cli.main(["compare", str(ROOT / "results" / "baseline.json"),
                   str(ROOT / "results" / "candidate.json"), "--iters", "2000",
                   "--verdict-out", str(out), "--margin-rationale", "3 points: product owner, 2026-09",
                   "--noise-floor", "0.01"])
    v = json.loads(out.read_text(encoding="utf-8"))
    assert v["exit"] == rc
    assert v["schema_version"] == report.VERDICT_SCHEMA_VERSION
    assert v["alpha"] == stats.GATE_ALPHA == 0.045 and v["level"] == pytest.approx(0.91)
    assert v["method"] == stats.METHOD_LABELS[stats.INTERVAL_METHOD] == "cluster_robust_t"
    assert v["min_clusters"] == stats.MIN_CLUSTERS_FOR_VERDICT
    for k in ("icc", "icc_raw", "design_effect", "effective_n", "needed_n", "p_pass_if_equal",
              "interval_cause", "task_regressions", "scope_statement", "report_completeness",
              "report_fields_missing", "baseline_ref", "candidate_ref", "harness_version"):
        assert k in v, k
    assert v["margin_rationale"].startswith("3 points")
    assert v["selfcheck_noise_floor"] == 0.01
    # the committed recordings predate 1.0: no snapshot, no manifest hash
    assert v["report_completeness"] == "INCOMPLETE"
    assert "provider_snapshot" in v["report_fields_missing"]
    assert "margin_rationale" not in v["report_fields_missing"]
    assert v["baseline_ref"]["run_schema_version"] == "legacy"


def test_scope_statement_and_citation_are_in_every_compare_report(tmp_path):
    rows = [row(f"i{i}") for i in range(40)]
    md = report.compare_full(result(tmp_path, "b", rows), result(tmp_path, "c", rows),
                             iters=500)["markdown"]
    assert "考题非劣 ≠ 临床安全" in md.splitlines()[4]
    assert "doi:10.5281/zenodo.20465629" in md and "verdict schema 1.0" in md


def test_a_margin_inside_the_noise_floor_is_incomplete(tmp_path):
    rows = [row(f"i{i}") for i in range(40)]
    res = report.compare_full(result(tmp_path, "b", rows), result(tmp_path, "c", rows),
                              iters=500, delta=0.03, noise_floor=0.04)
    assert "margin_above_noise_floor" in res["report_fields_missing"]
    assert res["verdict"] == "PASS", "INCOMPLETE never changes the verdict"
    assert "INCOMPLETE" in res["headline"]


@pytest.mark.parametrize("case,cause", [
    ("tied", "all_tied"), ("few", "too_few_clusters"), ("empty", "no_shared_items"),
    ("clear", "lower_bound_clears_margin"), ("bad", "upper_bound_below_margin"),
    ("straddle", "straddles_margin")])
def test_interval_cause(tmp_path, case, cause):
    n = 400
    base = [row(f"i{i}", s=1.0) for i in range(n)]
    cand = {"tied": base, "few": [row(f"i{i}", s=0.0 if i == 0 else 1.0) for i in range(10)],
            "empty": [row(f"x{i}") for i in range(10)],
            "clear": [row(f"i{i}", s=1.0) for i in range(n - 2)] + [row("i398", 0.0), row("i399", 0.0)],
            "bad": [row(f"i{i}", s=0.0 if i < 80 else 1.0) for i in range(n)],
            "straddle": [row(f"i{i}", s=0.0 if i < 12 else 1.0) for i in range(n)]}[case]
    b = base if case != "few" else base[:10]
    res = report.compare_full(result(tmp_path, "b", b), result(tmp_path, "c", cand), iters=2000)
    assert res["interval_cause"] == cause, (res["ci"], res["verdict"])


# ── new subcommands ──────────────────────────────────────────────────────────

def test_plan_prints_the_sample_size_and_power(capsys):
    assert cli.main(["plan", "--delta", "0.03", "--discordance", "0.2", "--n", "600"]) == 0
    out = capsys.readouterr().out
    a = stats.GATE_ALPHA                          # plan describes the gate as shipped
    assert f"{stats.paired_n_for_noninferiority(0.03, 0.2, a)} independent paired items" in out
    assert f"{stats.pass_probability_if_equal(0.03, 0.2, 600, a):.0%}" in out
    assert cli.main(["plan", "--delta", "0.03", "--alpha", "0.05"]) == 0
    assert "1374 independent paired items" in capsys.readouterr().out     # SPEC §7 example


def test_contamination_subcommand_writes_a_card(tmp_path, capsys):
    out = tmp_path / "card.json"
    probes = tmp_path / "probes.jsonl"
    rc = cli.main(["contamination", "--run", str(ROOT / "results" / "candidate.json"),
                   "--out", str(out), "--probes-out", str(probes)])
    assert rc == 0
    card = json.loads(out.read_text(encoding="utf-8"))
    assert card["gates"] is False
    assert card["signals"]["ts_guessing"]["status"] == "probes_written"
    assert probes.exists() and out.with_suffix(".md").exists()
    # the card goes into compare's report and verdict.json, and never gates
    v_out = tmp_path / "v.json"
    rc2 = cli.main(["compare", str(ROOT / "results" / "baseline.json"),
                    str(ROOT / "results" / "candidate.json"), "--iters", "1000",
                    "--contamination", str(out), "--verdict-out", str(v_out)])
    v = json.loads(v_out.read_text(encoding="utf-8"))
    assert v["contamination"]["gates"] is False and rc2 == v["exit"]
    assert "contamination" not in v["report_fields_missing"]


def test_run_writes_the_1_0_provenance_fields_and_no_secret(tmp_path):
    items = datasets.demo_slice()[:30]
    prov = providers.get_provider("replay-air")
    out = runner.run(items, prov, run_id="prov", use_cache=False, workers=2,
                     run_meta={"bench": "mtcmb", "seed": 0, "limit": 30})
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["schema_version"] == runner.RUN_SCHEMA_VERSION
    assert doc["harness_version"] and doc["python_version"]
    assert doc["items_manifest_hash"] and doc["bench"] == "mtcmb" and doc["limit"] == 30
    assert "api_key" not in json.dumps(doc["provider_snapshot"]).lower()
    assert doc["rules_of_engagement"]["forcing"] == "off"
    assert all("usage" in r for r in doc["rows"] if not r.get("error"))


def test_loader_module_function(tmp_path, monkeypatch):
    mod = tmp_path / "my_bank_v05.py"
    mod.write_text(
        "from tcm_eval.datasets import Item, MCQ_INSTRUCTION\n"
        "def load():\n"
        "    return [Item(f'mine:t:{i}', 'mine', 't', 'mcq', MCQ_INSTRUCTION + '\\n\\nQ' + str(i),"
        " 'A', options={'A': 'x', 'B': 'y'}) for i in range(5)]\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    key = datasets.register_loader("my_bank_v05:load")
    try:
        items = datasets.load(key)
        assert [it.id for it in items] == [f"mine:t:{i}" for i in range(5)]
    finally:
        datasets.BENCHES.pop(key, None)
    with pytest.raises(datasets.DatasetError):
        datasets.register_loader("no_colon_here")


# ── paths (packaging) ────────────────────────────────────────────────────────

def test_paths_in_the_checkout_and_under_tcm_eval_home(tmp_path, monkeypatch):
    assert paths.in_source_checkout()
    assert paths.data_dir() == ROOT / "data"
    monkeypatch.delenv("TCM_EVAL_HOME", raising=False)
    assert paths.results_dir() == ROOT / "results" and paths.cache_dir() == ROOT / ".cache"
    monkeypatch.setenv("TCM_EVAL_HOME", str(tmp_path))
    assert paths.results_dir() == tmp_path / "results"
    assert paths.cache_dir() == tmp_path / "cache"


def test_replay_providers_are_built_in(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(paths, "SRC_ROOT", tmp_path)          # no providers.yaml anywhere
    monkeypatch.delenv("TCM_EVAL_PROVIDERS", raising=False)
    assert paths.providers_file() is None
    cfg = providers.load_providers()
    assert set(cfg) == {"replay-air", "replay-glm"}
    assert paths.resolve_data_path("data/replay/glm-4.7.json") == paths.data_dir() / "replay" / "glm-4.7.json"


# ── interval methods ─────────────────────────────────────────────────────────

def test_percentile_method_is_bit_identical_to_the_v04_loop():
    """The totals-based resampler draws the same clusters as the old per-item
    loop, so binary data give the same interval to the last bit."""
    import random
    rng = random.Random(3)
    pairs = [(float(rng.random() < .6), float(rng.random() < .6)) for _ in range(150)]
    clusters = [f"c{i // 3}" for i in range(150)]

    def v04(pairs, clusters, iters, seed, level):
        import math
        groups = {}
        for p, c in zip(pairs, clusters):
            groups.setdefault(c, []).append(p)
        keys = list(groups)
        g = len(keys)
        r = random.Random(seed)
        ds = []
        for _ in range(iters):
            tot, cnt = 0.0, 0
            for _ in range(g):
                for b, c in groups[keys[r.randrange(g)]]:
                    tot += c - b
                    cnt += 1
            ds.append(tot / cnt)
        ds.sort()
        lo_i = max(0, math.floor((iters + 1) * (1 - level) / 2) - 1)
        hi_i = min(iters - 1, math.ceil((iters + 1) * (1 + level) / 2) - 1)
        return ds[lo_i], ds[hi_i]

    _, lo, hi = stats.cluster_bootstrap_interval(pairs, clusters, iters=1500, seed=5, level=0.9,
                                                 method="percentile")
    assert (lo, hi) == v04(pairs, clusters, 1500, 5, 0.9)


@pytest.mark.parametrize("method", stats.INTERVAL_METHODS)
def test_every_method_brackets_the_estimate_and_honours_the_guards(method):
    import random
    rng = random.Random(11)
    pairs = [(float(rng.random() < .6), float(rng.random() < .65)) for _ in range(300)]
    clusters = [f"c{i // 3}" for i in range(300)]
    d, lo, hi = stats.cluster_bootstrap_interval(pairs, clusters, iters=2000, level=0.9, method=method)
    assert lo <= d <= hi and hi - lo > 0
    assert stats.noninferiority([(1.0, 1.0), (0.0, 0.0)], 0.03, method=method)[0] == "PASS"
    assert stats.noninferiority([(1.0, 1.0)] * 9 + [(0.0, 1.0)], 0.03, method=method)[0] == "INCONCLUSIVE"


def test_v04_gate_is_reproducible_from_the_cli(tmp_path):
    """`--interval-method percentile --alpha 0.05` is the v0.4 gate: same
    interval as the v0.4 demo printed, 90% level."""
    out = tmp_path / "v.json"
    rc = cli.main(["compare", str(ROOT / "results" / "baseline.json"),
                   str(ROOT / "results" / "candidate.json"), "--interval-method", "percentile",
                   "--alpha", "0.05", "--verdict-out", str(out)])
    v = json.loads(out.read_text(encoding="utf-8"))
    assert rc == 0 and v["verdict"] == "PASS"
    assert v["method"] == "cluster_bootstrap_percentile" and v["level"] == pytest.approx(0.90)
    assert [round(x, 3) for x in v["ci"]] == [0.053, 0.144]
    assert "90% CI [+0.053, +0.144]" in v["headline"]


def test_shipped_gate_on_the_demo_recordings(tmp_path):
    out = tmp_path / "v.json"
    cli.main(["compare", str(ROOT / "results" / "baseline.json"),
              str(ROOT / "results" / "candidate.json"), "--verdict-out", str(out)])
    v = json.loads(out.read_text(encoding="utf-8"))
    assert v["verdict"] == "PASS" and "91% CI [+0.051, +0.145]" in v["headline"]
    assert v["needed_n"] == stats.paired_n_for_noninferiority(0.03, 0.20, stats.GATE_ALPHA) == 1431


def test_unknown_method_is_refused():
    with pytest.raises(ValueError):
        stats.cluster_bootstrap_interval([(0.0, 1.0)], method="magic")


def test_t_quantile_matches_tables():
    assert stats._t_quantile(0.95, 29) == pytest.approx(1.6991, abs=2e-4)
    assert stats._t_quantile(0.95, 66) == pytest.approx(1.6683, abs=2e-4)
    assert stats._t_quantile(0.975, 10) == pytest.approx(2.2281, abs=5e-4)


def test_run_otlp_writes_the_export_next_to_the_run():
    rc = cli.main(["run", "--bench", "mtcmb", "--slice", str(ROOT / "data" / "replay" / "slice.json"),
                   "--provider", "replay-air", "--run-id", "otlp-t", "--no-cache", "--otlp"])
    assert rc == 0
    out = runner.RESULTS_DIR / "otlp-t.otlp.json"
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["resourceSpans"]
    run_doc = json.loads((runner.RESULTS_DIR / "otlp-t.json").read_text(encoding="utf-8"))
    assert run_doc["slice"].endswith("slice.json") and run_doc["bench"] == "mtcmb"
