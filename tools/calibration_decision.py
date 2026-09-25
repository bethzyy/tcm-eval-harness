# -*- coding: utf-8 -*-
"""Replication runs behind the v0.5 interval decision (docs/calibration-followup.md).

    python tools/calibration_decision.py        # ~3 min on 12 cores → docs/calibration-decision.json

The method comparison itself (four bootstrap intervals at nominal α = 0.05) is
`python tools/calibrate.py --compare-methods percentile,studentized,bca,expanded_percentile
--reps 1000 --json docs/calibration-methods.json`. This script re-runs the chosen
interval on independent seed sets (the replicate seed includes the replicate index,
so an offset gives fresh data), at the textbook and the calibrated α, for m = 1 and
m = 5, and under the ψ = 0.1 stress test next to the v0.4 percentile gate.
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import calibrate as c  # noqa: E402
from tcm_eval import stats  # noqa: E402

def main() -> None:
    TASK = dict(grid_g=(30, 67, 200), grid_rho=(0.0, 0.3), grid_delta=(-0.03, 0.0))
    out = {"meta": {"stats_sha256_16": c._stats_hash(), "gate_alpha": stats.GATE_ALPHA,
                    "default_method": stats.INTERVAL_METHOD}, "runs": []}
    t0 = time.time()

    def add(label, rows, **info):
        out["runs"].append({"label": label, **info, "rows": rows})
        e = [r for r in rows if abs(r["true_delta"] + 0.03) < 1e-9]
        z = [r for r in rows if abs(r["true_delta"]) < 1e-12]
        fp = sum(r["pass"] * r["reps"] for r in e) / max(1, sum(r["reps"] for r in e))
        pw = sum(r["pass"] * r["reps"] for r in z) / max(1, sum(r["reps"] for r in z)) if z else float("nan")
        print(f"{label}: false PASS {fp:.4f} · PASS|0 {pw:.4f} · by G "
              + ", ".join(f"{g}:{sum(r['pass'] for r in e if r['G']==g)/max(1,len([r for r in e if r['G']==g])):.4f}"
                          for g in sorted({r['G'] for r in e})), flush=True)

    for off, reps in ((0, 1000), (100000, 2000), (200000, 2000)):
        for alpha in (0.05, stats.GATE_ALPHA):
            add(f"cluster_t a={alpha} seeds@{off}", c.run_study(reps=reps, iters=100, method="cluster_t",
                min_clusters=30, rep_offset=off, alpha=alpha, **TASK),
                method="cluster_t", alpha=alpha, rep_offset=off, reps=reps, grid="task")
    for label, kw in (("m=1", dict(m=1)), ("m=5", dict(m=5))):
        add(f"shipped {label} seeds@100000", c.run_study(reps=2000, iters=100, rep_offset=100000, **TASK, **kw),
            method="cluster_t", alpha=stats.GATE_ALPHA, rep_offset=100000, reps=2000, grid="task", **kw)
    STRESS = dict(grid_g=(30, 67, 200), grid_rho=(0.0, 0.3, 0.6), grid_delta=(-0.03, 0.0), psi=0.1)
    add("shipped psi=0.1 seeds@300000", c.run_study(reps=2000, iters=100, rep_offset=300000, **STRESS),
        method="cluster_t", alpha=stats.GATE_ALPHA, rep_offset=300000, reps=2000, grid="stress psi=0.1")
    add("percentile a=0.05 psi=0.1 seeds@300000", c.run_study(reps=1000, iters=2000, method="percentile",
        min_clusters=30, alpha=0.05, rep_offset=300000, **STRESS),
        method="percentile", alpha=0.05, rep_offset=300000, reps=1000, grid="stress psi=0.1")
    out["meta"]["seconds"] = round(time.time() - t0, 1)
    (ROOT / "docs" / "calibration-decision.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print("seconds", out["meta"]["seconds"])


if __name__ == "__main__":
    main()
