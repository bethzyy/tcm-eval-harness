# -*- coding: utf-8 -*-
"""python -m tcm_eval <command>

  demo       offline, no key: replay two real runs and print the gate verdict
  list       show benches / tasks / item counts
  run        evaluate a bench slice on one provider → results/<run>.json + .md
  compare    baseline vs candidate non-inferiority gate
  selfcheck  run the same model against itself to measure its own noise floor
  manifest   write data/manifest.json (fingerprints, clusters, duplicates)

Exit codes for `compare`: 0 PASS · 1 FAIL · 2 INCONCLUSIVE. CI should treat 2
as a stop, not a pass — it means the slice was too small to tell.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import datasets, report
from .providers import get_provider
from .runner import RESULTS_DIR, run

EXIT = {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tcm_eval", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser(
        "demo",
        help="offline end to end: replay two runs that actually happened, score them, and "
             "print the gate verdict. No API key, no network.")
    d.add_argument("--delta", type=float, default=report.DEFAULT_DELTA)
    d.add_argument("--limit", type=int, default=200)

    sub.add_parser("list")

    r = sub.add_parser("run")
    r.add_argument("--bench", default="tcmbench-demo", choices=[*datasets.BENCHES, "all"])
    r.add_argument("--tasks", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--shuffle-options", action="store_true",
                   help="robustness probe: permute MCQ options and remap the gold letter")
    r.add_argument("--provider", required=True)
    r.add_argument("--model")
    r.add_argument("--run-id")
    r.add_argument("--label", default="")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--no-cache", action="store_true")
    r.add_argument("--forcing", choices=["off", "all"], default="off",
                   help="second extraction pass: 'all' applies it to every item, never only to "
                        "the ones that failed (that asymmetry biases cross-model comparison)")

    c = sub.add_parser("compare")
    c.add_argument("baseline")
    c.add_argument("candidate")
    c.add_argument("--delta", type=float, default=report.DEFAULT_DELTA,
                   help="non-inferiority margin for the overall score (default 0.03)")
    c.add_argument("--task-delta", type=float, default=report.TASK_DELTA)
    c.add_argument("--strict", action="store_true",
                   help="also fail when any single task regressed with evidence")
    c.add_argument("--allow-inconclusive", action="store_true",
                   help="exit 0 on INCONCLUSIVE. Use only with a written reason: it means "
                        "shipping without having ruled out a regression")
    c.add_argument("--iters", type=int, default=20000)
    c.add_argument("--out")

    s = sub.add_parser("selfcheck",
                       help="same model, same slice, twice, cache off — measures the noise floor "
                            "that any honest δ has to sit above")
    s.add_argument("--provider", required=True)
    s.add_argument("--model")
    s.add_argument("--bench", default="mtcmb", choices=[*datasets.BENCHES, "all"])
    s.add_argument("--limit", type=int, default=200)
    s.add_argument("--workers", type=int, default=4)

    sub.add_parser("manifest")

    a = ap.parse_args(argv)

    if a.cmd == "demo":
        # The point of the demo is the verdict, so it runs the real pipeline over
        # recorded answers: same loaders, same scorers, same cluster-robust
        # statistics. Cache off, because replay *is* the cache and a hit would
        # hide whether the fixture actually covers the slice.
        items = datasets.load("mtcmb", None, a.limit, 0, False)
        print(f"offline demo · {len(items)} MTCMB items · replaying two recorded runs "
              f"(glm-4.5-air → glm-4.7)\n", file=sys.stderr)
        base = run(items, get_provider("replay-air"), run_id="demo-baseline",
                   workers=8, use_cache=False, label="replay · glm-4.5-air")
        cand = run(items, get_provider("replay-glm"), run_id="demo-candidate",
                   workers=8, use_cache=False, label="replay · glm-4.7")
        md, verdict = report.compare(base, cand, delta=a.delta)
        print(md)
        errs = json.loads(cand.read_text(encoding="utf-8"))["summary"]["errors"]
        print(f"\nexit {EXIT[verdict]} ({verdict}). {errs} candidate items are error rows: "
              f"that run really did hit {errs} provider failures, and they are excluded from "
              f"every mean rather than scored as zero.", file=sys.stderr)
        return EXIT[verdict]

    if a.cmd == "list":
        for name in datasets.BENCHES:
            items = datasets.load(name)
            tasks: dict[str, int] = {}
            for it in items:
                tasks[it.task] = tasks.get(it.task, 0) + 1
            print(f"{name}: {len(items)} items, {len({i.cluster for i in items})} clusters")
            for t, n in tasks.items():
                print(f"   {t:16s} {n}")
        return 0

    if a.cmd == "run":
        items = datasets.load(a.bench, a.tasks, a.limit, a.seed, a.shuffle_options)
        if not items:
            sys.exit("no items selected")
        prov = get_provider(a.provider, a.model)
        print(f"{len(items)} items → {prov.tag}", file=sys.stderr)
        out = run(items, prov, run_id=a.run_id, workers=a.workers, use_cache=not a.no_cache,
                  label=a.label, forcing=a.forcing)
        md = report.run_markdown(out)
        out.with_suffix(".md").write_text(md, encoding="utf-8")
        print(md)
        print(f"→ {out}")
        return 0

    if a.cmd == "compare":
        md, verdict = report.compare(_res(a.baseline), _res(a.candidate), delta=a.delta,
                                     task_delta=a.task_delta, strict=a.strict, iters=a.iters)
        print(md)
        if a.out:
            Path(a.out).write_text(md, encoding="utf-8")
        if verdict == "INCONCLUSIVE" and a.allow_inconclusive:
            print("(--allow-inconclusive: exiting 0 on an unproven result)", file=sys.stderr)
            return 0
        return EXIT[verdict]

    if a.cmd == "selfcheck":
        # Every interval this harness prints treats the model's answer to an item
        # as fixed and only resamples items. That is a lower bound on the real
        # uncertainty: temperature 0 does not guarantee determinism, and the cache
        # hides re-run variance completely by returning the same bytes. Running a
        # model against itself with the cache off is the only way to find out how
        # much of a measured delta is just the model breathing — and any δ worth
        # gating on has to be larger than that.
        items = datasets.load(a.bench, None, a.limit, 0, False)
        prov = get_provider(a.provider, a.model)
        print(f"self-check: {len(items)} items × 2 passes → {prov.tag}", file=sys.stderr)
        first = run(items, prov, run_id="selfcheck-a", workers=a.workers, use_cache=False,
                    label="self-check pass A")
        second = run(items, prov, run_id="selfcheck-b", workers=a.workers, use_cache=False,
                     label="self-check pass B")
        md, verdict = report.compare(first, second, delta=0.0001)
        print(md)
        print("\nRead the overall Δ and its interval as this model's noise floor. "
              "A gate margin smaller than that measures nothing.", file=sys.stderr)
        return 0

    if a.cmd == "manifest":
        m = report.manifest(datasets.load("all"))
        p = datasets.DATA_DIR / "manifest.json"
        p.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{m['n']} items in {m['clusters']} clusters (largest {m['largest_cluster']}), "
              f"per bench {m['per_bench']}, per kind {m['per_kind']}, "
              f"cross-bench duplicates {len(m['cross_bench_duplicates'])} → {p}")
        return 0
    return 2


def _res(s: str) -> Path:
    p = Path(s)
    if p.exists():
        return p
    q = RESULTS_DIR / f"{s}.json"
    if q.exists():
        return q
    sys.exit(f"result not found: {s}")


if __name__ == "__main__":
    raise SystemExit(main())
