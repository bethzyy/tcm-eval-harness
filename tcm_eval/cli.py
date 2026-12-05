# -*- coding: utf-8 -*-
"""python -m tcm_eval <command>

  demo       offline, no key: replay two real runs and print the gate verdict
  list       show benches / tasks / item counts
  run        evaluate a bench slice on one provider → results/<run>.json + .md
  compare    baseline vs candidate non-inferiority gate
  selfcheck  run the same model against itself to measure its own noise floor
  manifest   write data/manifest.json (fingerprints, clusters, duplicates)
  rescore    re-run the current scorer over a result file's recorded responses
  plan       sample size for a margin, or P(PASS | unchanged) at a given n (SPEC §7)
  contamination  exposure-risk card for a run (never gates; writes files, sends nothing)
  web        localhost viewer: reports, latest verdict, one button for the offline demo

Exit codes: 0 PASS · 1 FAIL · 2 INCONCLUSIVE (or a usage error) · 3 the tool
itself failed (unreadable result file, scorer bug, aborted run). CI should treat
2 as a stop, not a pass — it means the slice was too small to tell — and 3 as a
broken pipeline, not a regression. `compare` also writes `verdict.json`, which
is the thing CI should read; exit codes are for humans at a terminal.
"""
from __future__ import annotations

import argparse
import contextlib
import getpass
import json
import os
import sys
import tempfile
import traceback
from datetime import datetime, timezone
from pathlib import Path

from . import __version__, datasets, matrix, paths, report, rubric, runner, stats
from . import tos as tos_mod
from .providers import get_provider
from .runner import RunAborted, run

EXIT = {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}
EXIT_ERROR = 3


def _actor() -> str:
    try:
        return getpass.getuser()
    except Exception:  # no login name in some containers
        return os.environ.get("USER") or os.environ.get("USERNAME") or "unknown"


def main(argv: list[str] | None = None) -> int:
    # Windows consoles default to a legacy code page and the reports contain
    # 🟢/⚠; one unencodable character must not turn a verdict into a traceback.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    try:
        return _main(argv)
    except SystemExit:
        raise
    except KeyboardInterrupt:
        print("ERROR: interrupted", file=sys.stderr)
        return EXIT_ERROR
    except Exception as e:  # anything else is the tool failing, not a verdict
        traceback.print_exc(file=sys.stderr)
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        return EXIT_ERROR


def _rate(s: str) -> float:
    v = float(s)
    if not 0.0 <= v <= 1.0:
        raise argparse.ArgumentTypeError(f"must be within [0, 1], got {s}")
    return v


def _main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tcm_eval", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser(
        "demo",
        help="offline end to end: replay two runs that actually happened, score them, and "
             "print the gate verdict. No API key, no network.")
    d.add_argument("--delta", type=float, default=report.DEFAULT_DELTA)
    d.add_argument("--limit", type=int, default=200)
    d.add_argument("--show-gold", action="store_true")
    d.add_argument("--keep", action="store_true",
                   help="keep the two replayed result files (printed path) instead of deleting "
                        "the temp directory on exit")

    sub.add_parser("list")

    r = sub.add_parser("run")
    r.add_argument("--bench", default="tcmbench-demo", choices=[*datasets.BENCHES, "all"])
    r.add_argument("--loader", metavar="MODULE:FUNCTION",
                   help="load your own bank: a function returning a list of Item "
                        "(docs/zh/loader-contract.md); replaces --bench")
    r.add_argument("--tasks", nargs="*")
    r.add_argument("--limit", type=int)
    r.add_argument("--slice", help="run exactly the ids listed in this JSON file ({\"ids\": [...]}), "
                                   "e.g. data/replay/slice.json — what the CI gate uses so its sample always "
                                   "contains every item of the committed baseline")
    r.add_argument("--seed", type=int, default=0)
    r.add_argument("--shuffle-options", action="store_true",
                   help="robustness probe: permute MCQ options and remap the gold letter")
    r.add_argument("--provider", required=True)
    r.add_argument("--model")
    r.add_argument("--run-id")
    r.add_argument("--label", default="")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--no-cache", action="store_true")
    r.add_argument("--otlp", action="store_true",
                   help="also write results/<run>.otlp.json (OTLP/JSON spans, no bank text)")
    r.add_argument("--forcing", choices=["off", "all"], default="off",
                   help="second extraction pass: 'all' applies it to every item, never only to "
                        "the ones that failed (that asymmetry biases cross-model comparison)")
    r.add_argument("--prompt-variant", choices=list(datasets.PROMPT_VARIANTS), default="zero",
                   help="question shape: 'zero' (default, byte-identical to earlier runs), "
                        "'fewshot' (two worked examples) or 'cot' (two worked examples with "
                        f"reasoning). The two non-default variants cover {', '.join(datasets.VARIANT_TASKS)} "
                        "only, and need --tasks so one score never mixes two question shapes")

    c = sub.add_parser("compare")
    c.add_argument("baseline")
    c.add_argument("candidate")
    c.add_argument("--delta", type=float, default=report.DEFAULT_DELTA,
                   help="non-inferiority margin for the overall score (default 0.03)")
    c.add_argument("--task-delta", type=float, default=report.TASK_DELTA)
    c.add_argument("--strict", action="store_true",
                   help="also fail when any single task regressed with evidence")
    c.add_argument("--max-error-rate", type=_rate, default=report.MAX_ERROR_RATE,
                   help="candidate error rows above this share of its items → INCONCLUSIVE "
                        "(reason code candidate_error_rate; default 0.02, range 0–1). A second, "
                        "heuristic check flags asymmetric_errors when the lost items were ones "
                        "the baseline scored ≥0.10 lower on than the rest")
    c.add_argument("--allow-inconclusive", action="store_true",
                   help="exit 0 on INCONCLUSIVE. Requires --reason: it means shipping without "
                        "having ruled out a regression, and the report records who did it and why. "
                        "It overrides every kind of INCONCLUSIVE — a slice too small to tell AND a "
                        "reason-coded one (candidate_error_rate / asymmetric_errors); the override "
                        "line names which")
    c.add_argument("--reason", help="written justification for --allow-inconclusive")
    c.add_argument("--iters", type=int, default=20000)
    c.add_argument("--seed", type=int, default=0, help="bootstrap seed (recorded in verdict.json)")
    c.add_argument("--interval-method", choices=stats.INTERVAL_METHODS, default=stats.INTERVAL_METHOD,
                   help=f"how the gate's interval is computed (default {stats.INTERVAL_METHOD}; "
                        f"with `--alpha 0.05`, `percentile` reproduces v0.4 verdicts). "
                        f"See docs/calibration-followup.md")
    c.add_argument("--alpha", type=float, default=stats.GATE_ALPHA,
                   help=f"one-sided α of the interval (default {stats.GATE_ALPHA}: calibrated so a "
                        f"regression exactly at −δ passes ≤ 5%% of the time; v0.4 used 0.05)")
    c.add_argument("--margin-rationale",
                   help="why this δ, and who set it (SPEC §6.3, CONSORT-NI 2b); without it the "
                        "report is marked INCOMPLETE")
    nf = c.add_mutually_exclusive_group()
    nf.add_argument("--noise-floor", type=float,
                    help="the candidate model's selfcheck noise floor (SPEC §6.2)")
    nf.add_argument("--selfcheck", help="a selfcheck.json written by `selfcheck`; its noise_floor is used")
    c.add_argument("--contamination", help="a contamination card JSON (`contamination --out`) to "
                                           "append to the report; it never changes the verdict")
    c.add_argument("--out", help="write the markdown here; verdict.json goes next to it")
    c.add_argument("--verdict-out", help="where to write verdict.json (default: next to --out, "
                                         "else results/verdict.json)")
    g = c.add_mutually_exclusive_group()
    g.add_argument("--redact-gold", dest="redact_gold", action="store_true", default=True,
                   help="(default) leave gold answers out of the report — it gets pasted into PRs")
    g.add_argument("--show-gold", dest="redact_gold", action="store_false",
                   help="include gold answers and predictions for the items that got worse")

    s = sub.add_parser("selfcheck",
                       help="same model, same slice, twice, cache off — measures the noise floor "
                            "that any honest δ has to sit above")
    s.add_argument("--provider", required=True)
    s.add_argument("--model")
    s.add_argument("--bench", default="mtcmb", choices=[*datasets.BENCHES, "all"])
    s.add_argument("--limit", type=int, default=200)
    s.add_argument("--workers", type=int, default=4)
    # The floor is only comparable to a run measured with the same prompt and
    # the same forcing; a self-check in the default configuration says nothing
    # about a `zero` + `all` run (2026-11-30: the 500-item BianCang runs were
    # exactly that, and the CLI could not express it).
    s.add_argument("--prompt-variant", default="zero", choices=list(datasets.PROMPT_VARIANTS))
    s.add_argument("--forcing", default="off", choices=["off", "all"])
    s.add_argument("--out", help="where to write selfcheck.json (default results/selfcheck.json); "
                                 "pass it to `compare --selfcheck`")

    pl = sub.add_parser("plan", help="how many paired items a margin needs, or how often an "
                                     "unchanged model would PASS at a given n (SPEC §7)")
    pl.add_argument("--delta", type=float, required=True, help="margin δ > 0")
    pl.add_argument("--discordance", type=float, default=0.20,
                    help="ψ: share of pairs that disagree, from a previous compare (default 0.20)")
    pl.add_argument("--alpha", type=float, default=stats.GATE_ALPHA,
                    help=f"one-sided α (default {stats.GATE_ALPHA}, the gate's; SPEC's tables use 0.05)")
    pl.add_argument("--power", type=float, default=0.80, help="power (default 0.80)")
    pl.add_argument("--n", type=float, help="independent paired items you have: print P(PASS | equal)")

    ct = sub.add_parser("contamination",
                        help="exposure-risk card for a run: option shuffle, source dates, cross-bank "
                             "fingerprints, TS-Guessing probe file. Reports only; never gates")
    ct.add_argument("--run", required=True, help="the run result (path or run id)")
    ct.add_argument("--shuffled", help="the same model's `run --shuffle-options` result")
    ct.add_argument("--probes-out", help="write TS-Guessing probe items (JSONL) here; no request is sent")
    ct.add_argument("--out", help="write the card JSON here (default results/<run>.contamination.json); "
                                  "the markdown goes next to it")

    sub.add_parser("manifest")

    mx = sub.add_parser(
        "matrix",
        help="one table for many runs: per-task point estimates side by side, plus the counts "
             "and format-failure rate that make them readable. A view, not a verdict — no "
             "interval, no PASS/FAIL, no exit code; quote `compare` for that")
    mx.add_argument("runs", nargs="+", help="result files (path or run id)")
    mx.add_argument("--out", help="write the markdown table here")
    mx.add_argument("--csv", help="write a spreadsheet-friendly CSV here")

    rs = sub.add_parser("rescore",
                        help="re-run extract()+score() over a result file's recorded raw "
                             "responses and update its scorer hash — needed after any scoring.py "
                             "change, or `compare` will refuse the old file as not comparable")
    rs.add_argument("result", nargs="+")
    rs.add_argument("--out", help="write here instead of in place (single result only)")

    w = sub.add_parser(
        "web",
        help="localhost viewer: reports and the latest verdict, plus one button that runs the "
             "offline demo. Read-only — the gate of record stays verdict.json and exit codes")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--port", type=int, default=8790)
    w.add_argument("--no-browser", action="store_true")

    rb = sub.add_parser(
        "rubric",
        help="score a 药膳 product profile against T/ZGYSYJH 005—2024: 24 indicators, three "
             "states. Most items come back INCONCLUSIVE and say what is missing — the same "
             "refusal the regression gate makes on a thin slice")
    rb.add_argument("profile", help="product profile JSON/YAML (schema in tcm_eval/rubric.py)")
    rb.add_argument("--rubric", help=f"rubric file (default data/{rubric.DEFAULT_RUBRIC})")
    rb.add_argument("--json", action="store_true", help="machine-readable instead of markdown")

    a = ap.parse_args(argv)

    if a.cmd == "demo":
        # The point of the demo is the verdict, so it runs the real pipeline over
        # recorded answers: same loaders, same scorers, same cluster-robust
        # statistics. Cache off, because replay *is* the cache and a hit would
        # hide whether the fixture actually covers the slice. Output goes to a
        # temp directory: a demo should not leave files in the repo's results/.
        # The recorded slice, by id (data/replay/slice.json). Re-running the
        # sampler would pick different items now that all twelve MTCMB subsets
        # are vendored, and the recordings only cover the original 200.
        items = datasets.demo_slice()[:a.limit] if a.limit else datasets.demo_slice()
        n_open = sum(1 for it in items if it.kind == "open")
        print(f"offline demo · {len(items)} MTCMB items ({n_open} kind=open, skipped) · replaying "
              f"two recorded runs (glm-4.5-air → glm-4.7)\n", file=sys.stderr)
        ctx = (contextlib.nullcontext(tempfile.mkdtemp(prefix="tcm-eval-demo-")) if a.keep
               else tempfile.TemporaryDirectory(prefix="tcm-eval-demo-"))
        with ctx as tmpdir:
            runner.RESULTS_DIR = Path(tmpdir)
            base = run(items, get_provider("replay-air"), run_id="demo-baseline",
                       workers=8, use_cache=False, label="replay · glm-4.5-air")
            cand = run(items, get_provider("replay-glm"), run_id="demo-candidate",
                       workers=8, use_cache=False, label="replay · glm-4.7")
            res = report.compare_full(base, cand, delta=a.delta, redact_gold=not a.show_gold)
            errs = json.loads(cand.read_text(encoding="utf-8"))["summary"]["errors"]
        verdict = res["verdict"]
        # The markdown opens with the headline (verdict + reason) before any
        # table: the conclusion must not be the last line of a fifty-line report.
        print(res["markdown"])
        print(f"\nexit {EXIT[verdict]} ({verdict}). {errs} candidate items are error rows: "
              f"that run really did hit {errs} provider failures, and they are excluded from "
              f"every mean rather than scored as zero"
              + (f" — but {errs}/{len(items) - n_open} is over the {report.MAX_ERROR_RATE:.0%} limit, so "
                 f"the gate refuses to call the survivors a fair sample "
                 f"(reason codes: {', '.join(res['reasons'])})." if res["reasons"] else ".")
              + (f"\nrun files kept in: {tmpdir}" if a.keep else ""), file=sys.stderr)
        return EXIT[verdict]

    if a.cmd == "list":
        for name in datasets.BENCHES:
            if name not in datasets.available_benches():
                print(f"{name}: not installed (not shipped in the wheel; use a source checkout)")
                continue
            items = datasets.load(name)
            tasks: dict[str, int] = {}
            for it in items:
                tasks[it.task] = tasks.get(it.task, 0) + 1
            kinds: dict[str, set[str]] = {}
            for it in items:
                kinds.setdefault(it.task, set()).add(it.kind)
            print(f"{name}: {len(items)} items, {len({i.cluster for i in items})} clusters")
            for t, n in tasks.items():
                print(f"   {t:18s} {n:5d}  {'/'.join(sorted(kinds[t]))}")
        return 0

    if a.cmd == "run":
        open_outside = 0
        if a.loader:
            a.bench = datasets.register_loader(a.loader)
        if a.slice:
            ids = json.loads(Path(a.slice).read_text(encoding="utf-8"))["ids"]
            # A slice names items by their bank ids. A shuffled item carries
            # `<id>#shuf`, so the lookup must be made before the shuffle and
            # the shuffle applied to the selection (2026-12-05: `--slice` with
            # `--shuffle-options` refused every id).
            by_id = {it.id: it for it in datasets.load(a.bench, a.tasks, None, a.seed, False)}
            missing = [i for i in ids if i not in by_id]
            if missing:
                sys.exit(f"--slice: {len(missing)} ids not in bench {a.bench}, e.g. {missing[:3]}")
            items = [by_id[i] for i in ids]
            if a.shuffle_options:
                items = [datasets.perturb_shuffle(it, a.seed) for it in items]
        else:
            items = datasets.load(a.bench, a.tasks, a.limit, a.seed, a.shuffle_options)
        if a.limit and not a.slice:
            # A slice samples only scorable items. Open items that belong to a
            # sampled cluster (a TCM-BEST4SDT case's SDT_open) go back in so the
            # run can say how much *of this slice* was not scored; the rest of
            # the selection's open items are counted separately, not as skipped.
            picked = {it.cluster for it in items}
            opened = [it for it in datasets.load(a.bench, a.tasks) if it.kind == "open"]
            items += [it for it in opened if it.cluster in picked]
            open_outside = sum(1 for it in opened if it.cluster not in picked)
        if not any(it.kind != "open" for it in items):
            sys.exit("no scorable items selected")
        items = datasets.apply_prompt_variant(items, a.prompt_variant)
        prov = get_provider(a.provider, a.model)
        print(f"{sum(it.kind != 'open' for it in items)} items → {prov.tag} "
              f"({sum(it.kind == 'open' for it in items)} open items skipped)"
              + (f" · prompt variant `{a.prompt_variant}`" if a.prompt_variant != "zero" else ""),
              file=sys.stderr)
        if prov.kind == "local" and a.workers > 1:
            # A local server usually serves one slot (`--parallel 1`). Workers
            # beyond that do not run concurrently; they queue, each one's clock
            # already running, and the longest items are the ones that time
            # out. Those become error rows: a non-random exclusion biased
            # against exactly the items a verbose model needs. (biancang-500:
            # 2 timeouts, both TCM_PR, the task with the longest answers.)
            print(f"note: {a.workers} workers against a local server — if it serves fewer "
                  f"slots, use --workers 1; queued requests time out non-randomly "
                  f"(long items first) and become error rows", file=sys.stderr)
        run_meta = {"bench": a.bench, "tasks": a.tasks or None, "limit": a.limit, "seed": a.seed,
                    "shuffle_options": bool(a.shuffle_options), "slice": a.slice,
                    "prompt_variant": a.prompt_variant}
        # `compare` refuses to call a report COMPLETE without this (SPEC §8.1);
        # it records which terms the provider was served under on the run date.
        tos = tos_mod.load_for(a.provider)
        run_meta["tos_versions"] = tos if tos is not None else None
        if tos is None:
            print("note: no ToS entry for this provider in data/tos/index.json; "
                  "the verdict will list `tos_versions` as missing", file=sys.stderr)
        try:
            out = run(items, prov, run_id=a.run_id, workers=a.workers, use_cache=not a.no_cache,
                      label=a.label, forcing=a.forcing, open_outside_slice=open_outside,
                      run_meta=run_meta)
        except RunAborted as e:
            print(f"ERROR: {e}", file=sys.stderr)
            md = report.run_markdown(e.path)
            e.path.with_suffix(".md").write_text(md, encoding="utf-8")
            print(md)
            return EXIT_ERROR
        md = report.run_markdown(out)
        out.with_suffix(".md").write_text(md, encoding="utf-8")
        print(md)
        print(f"→ {out}")
        if a.otlp:
            from . import otel_attrs
            doc = json.loads(out.read_text(encoding="utf-8"))
            op = otel_attrs.write_otlp_json(doc, out.with_suffix(".otlp.json"), __version__)
            print(f"→ {op}")
        return 0

    if a.cmd == "matrix":
        res = matrix.build(matrix.load([_res(r) for r in a.runs]))
        print(res["markdown"])
        if a.out:
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            Path(a.out).write_text(res["markdown"], encoding="utf-8")
        if a.csv:
            Path(a.csv).parent.mkdir(parents=True, exist_ok=True)
            Path(a.csv).write_text(res["csv"], encoding="utf-8")
        # Always 0: this is a view. A number here would let someone gate on a
        # table that was never allowed to gate.
        return 0

    if a.cmd == "compare":
        if a.allow_inconclusive and not (a.reason and a.reason.strip()):
            ap.error("--allow-inconclusive requires --reason \"<why this unproven build may ship>\"")
        noise_floor = a.noise_floor
        if a.selfcheck:
            sc = json.loads(Path(a.selfcheck).read_text(encoding="utf-8"))
            noise_floor = float(sc["noise_floor"])
        card = (json.loads(Path(a.contamination).read_text(encoding="utf-8"))
                if a.contamination else None)
        # Input validation (schema major) happens inside compare_full, before
        # any statistics: a different major raises SchemaError → exit 3.
        res = report.compare_full(_res(a.baseline), _res(a.candidate), delta=a.delta,
                                  task_delta=a.task_delta, strict=a.strict, iters=a.iters,
                                  max_error_rate=a.max_error_rate, redact_gold=a.redact_gold,
                                  margin_rationale=a.margin_rationale, noise_floor=noise_floor,
                                  contamination=card, seed=a.seed, method=a.interval_method,
                                  alpha=a.alpha)
        for w in res["schema_warnings"]:
            print(f"warning: {w}", file=sys.stderr)
        md, verdict = res["markdown"], res["verdict"]
        overridden = verdict == "INCONCLUSIVE" and a.allow_inconclusive
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        actor = _actor()
        if overridden:
            # The override has to be visible in every artifact the verdict
            # travels in — the PR comment, the uploaded markdown, the JSON CI
            # reads — not just in a stderr line nobody keeps. It also names
            # what kind of INCONCLUSIVE was waved through: a slice too small to
            # tell, or a reason-coded one (the candidate lost too many items).
            kind = ("reason codes " + ", ".join(res["reasons"]) if res["reasons"]
                    else "interval straddles the margin")
            md += (f"\n> OVERRIDDEN by {actor} at {now}: {a.reason.strip()}\n"
                   f"> (verdict was INCONCLUSIVE — {kind}; exit 0 forced with --allow-inconclusive)\n")
        print(md)
        if a.out:
            Path(a.out).write_text(md, encoding="utf-8")
        vpath = Path(a.verdict_out) if a.verdict_out else (
            Path(a.out).with_name("verdict.json") if a.out else runner.RESULTS_DIR / "verdict.json")
        vpath.parent.mkdir(parents=True, exist_ok=True)
        vpath.write_text(json.dumps(verdict_document(res, overridden=overridden,
                                                     reason=a.reason, actor=actor, now=now),
                                    indent=1), encoding="utf-8")
        if overridden:
            print(f"(--allow-inconclusive: exiting 0 on an unproven result; recorded in {vpath})",
                  file=sys.stderr)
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
        items = datasets.apply_prompt_variant(items, a.prompt_variant)
        prov = get_provider(a.provider, a.model)
        print(f"self-check: {len(items)} items × 2 passes → {prov.tag} "
              f"· prompt variant `{a.prompt_variant}` · forcing `{a.forcing}`", file=sys.stderr)
        # run_id carries the provider: two self-checks running at once must not
        # overwrite each other's passes (2026-11-30: biancang and glm-air both
        # wrote selfcheck-a.json and the first one's evidence was lost).
        first = run(items, prov, run_id=f"selfcheck-{prov.name}-a", workers=a.workers, use_cache=False,
                    label="self-check pass A", forcing=a.forcing,
                    run_meta={"bench": a.bench, "limit": a.limit, "prompt_variant": a.prompt_variant})
        second = run(items, prov, run_id=f"selfcheck-{prov.name}-b", workers=a.workers, use_cache=False,
                     label="self-check pass B", forcing=a.forcing,
                     run_meta={"bench": a.bench, "limit": a.limit, "prompt_variant": a.prompt_variant})
        res = report.compare_full(first, second, delta=0.0001)
        print(res["markdown"])
        lo, hi = res["ci"]
        floor = max(abs(lo), abs(hi))
        sc_path = Path(a.out) if a.out else runner.RESULTS_DIR / "selfcheck.json"
        sc_path.parent.mkdir(parents=True, exist_ok=True)
        sc_path.write_text(json.dumps({
            "kind": "selfcheck", "harness_version": __version__, "provider": prov.name,
            "model": prov.model, "bench": a.bench, "limit": a.limit,
            # The floor is a property of model × prompt × forcing; record the
            # latter two so `compare` can refuse a floor from another config.
            "prompt_variant": a.prompt_variant, "forcing": a.forcing,
            "n_pairs": res["n_pairs"], "n_clusters": res["n_clusters"], "delta": res["delta"],
            "ci": [lo, hi], "level": res["level"],
            # SPEC §6.2: the noise floor is the larger end of |90% interval|.
            "noise_floor": floor,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds")}, indent=1),
            encoding="utf-8")
        print(f"\nnoise floor {floor:.3f} (max |end| of the {res['level']:.0%} interval) → {sc_path}\n"
              "Read the overall Δ and its interval as this model's noise floor. "
              "A gate margin smaller than that measures nothing; pass the file to "
              "`compare --selfcheck`.", file=sys.stderr)
        return 0

    if a.cmd == "plan":
        if a.delta <= 0:
            ap.error("--delta must be > 0")
        if not 0 < a.discordance <= 1:
            ap.error("--discordance must be in (0, 1]")
        if not 0 < a.alpha < 0.5 or not 0 < a.power < 1:
            ap.error("--alpha must be in (0, 0.5) and --power in (0, 1)")
        need = stats.paired_n_for_noninferiority(a.delta, a.discordance, a.alpha, a.power)
        print(f"δ = {a.delta}, ψ = {a.discordance}, one-sided α = {a.alpha}, power {a.power}: "
              f"{need} independent paired items")
        if a.n is not None:
            p = stats.pass_probability_if_equal(a.delta, a.discordance, a.n, a.alpha)
            print(f"at n = {a.n:g} independent paired items: P(PASS | equal) {p:.0%} "
                  f"(below {stats.MIN_CLUSTERS_FOR_VERDICT} clusters no verdict is reached)")
        print("(independent items: with case clusters divide the questions by the design "
              "effect 1 + (m − 1)·ICC)", file=sys.stderr)
        return 0

    if a.cmd == "contamination":
        from . import contamination as cont
        run_p = _res(a.run)
        doc = json.loads(run_p.read_text(encoding="utf-8"))
        shuffled = json.loads(_res(a.shuffled).read_text(encoding="utf-8")) if a.shuffled else None
        ids = {r["id"] for r in doc.get("rows", [])}
        all_items = datasets.load("all", strict=False)
        run_items = [it for it in all_items if it.id in ids]
        manifest_p = datasets.DATA_DIR / "manifest.json"
        manifest = (json.loads(manifest_p.read_text(encoding="utf-8"))
                    if manifest_p.exists() else {})
        from .providers import load_providers
        dates = cont.source_dates_from_manifest(manifest)
        dates = {i: dates.get(i) for i in ids}
        tsg = None
        if a.probes_out:
            w = cont.write_ts_guessing_probes(run_items, a.probes_out)
            tsg = {"status": "probes_written", "n_probes": w["n_probes"], "path": w["path"],
                   "note": "probe items written; nothing was sent — run them, then score with "
                           "contamination.ts_guessing_summary"}
        card = cont.build_card(
            shuffle=cont.shuffle_sensitivity(doc, shuffled),
            source_date=cont.source_date_audit(dates, {doc.get("provider", "?"):
                                                       load_providers().get(doc.get("provider"), {})}),
            fingerprint=cont.fingerprint_overlap(all_items),
            ts_guessing=tsg)
        out = Path(a.out) if a.out else run_p.with_name(run_p.stem + ".contamination.json")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")
        md = cont.card_markdown(card)
        out.with_suffix(".md").write_text(md, encoding="utf-8")
        print(md)
        print(f"→ {out} (pass it to `compare --contamination`; it never changes a verdict)",
              file=sys.stderr)
        return 0

    if a.cmd == "manifest":
        items = datasets.load("all", strict=False)
        problems = datasets.validate(items)
        m = report.manifest(items, problems)
        # In an installed wheel the package data is read-only as far as we are
        # concerned: write next to the user instead of into site-packages.
        p = (datasets.DATA_DIR / "manifest.json" if paths.in_source_checkout()
             else Path.cwd() / "manifest.json")
        p.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{m['n']} items in {m['clusters']} clusters (largest {m['largest_cluster']}), "
              f"per bench {m['per_bench']}, per kind {m['per_kind']}, "
              f"cross-bench duplicates {len(m['cross_bench_duplicates'])}, "
              f"same-bench duplicates {len(m['same_bench_duplicates'])}, "
              f"invalid items {len(problems)} → {p}")
        if problems:
            for pr in problems[:20]:
                print(f"  ! {pr['id']}: {pr['problem']}", file=sys.stderr)
            print("ERROR: the data has items that cannot be scored; fix the bank or exclude them",
                  file=sys.stderr)
            return 1
        return 0

    if a.cmd == "rescore":
        if a.out and len(a.result) != 1:
            ap.error("--out takes exactly one result")
        by_id = {it.id: it for it in datasets.load("all", strict=False)}
        for src in a.result:
            path = _res(src)
            doc = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(doc, dict) or not isinstance(doc.get("rows"), list):
                raise report.ReportError(f"{path}: not a run result (no `rows` list)")
            before = doc.get("summary", {}).get("overall")
            r = runner.rescore(doc, by_id)
            dest = Path(a.out) if a.out else path
            dest.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
            dest.with_suffix(".md").write_text(report.run_markdown(dest), encoding="utf-8")
            print(f"{dest}: overall {before} → {doc['summary']['overall']} · "
                  f"{len(r['changed'])} rows changed · {len(r['skipped'])} skipped · "
                  f"scorer {doc.get('rescored_from_scorer')} → {doc['scorer_version']}")
            for i in r["changed"]:
                print(f"  changed {i}")
            for i in r["skipped"]:
                print(f"  ! skipped {i}: no matching item or prompt moved", file=sys.stderr)
        return 0

    if a.cmd == "rubric":
        prof = rubric.load_profile(a.profile)
        res = rubric.evaluate(prof, rubric.load_rubric(a.rubric))
        print(json.dumps(res, ensure_ascii=False, indent=1) if a.json
              else rubric.render_markdown(res))
        return rubric.EXIT[res["verdict"]]

    if a.cmd == "web":
        # A viewer, not a gate. Imported lazily so the CLI pays nothing for it
        # and the harness itself keeps no web dependency.
        from . import web
        return web.serve(host=a.host, port=a.port, open_browser=not a.no_browser)

    return 2


def verdict_document(res: dict, *, overridden: bool, reason: str | None, actor: str,
                     now: str) -> dict:
    """verdict.json, SPEC.md §4 / tcm_eval/schemas/verdict-1.0.json."""
    keys = ("delta", "ci", "margin", "margin_rationale", "level", "alpha", "method", "iters",
            "seed", "n_pairs", "n_clusters", "min_clusters", "icc", "icc_raw", "design_effect",
            "effective_n", "needed_n", "p_pass_if_equal", "all_tied", "degenerate",
            "interval_verdict", "interval_cause", "reasons", "strict", "task_regressions",
            "candidate_error_rate", "baseline_error_rate", "max_error_rate", "headline",
            "baseline", "candidate", "baseline_ref", "candidate_ref", "selfcheck_noise_floor",
            "contamination", "scope_statement", "report_completeness", "report_fields_missing",
            "redact_gold")
    verdict = res["verdict"]
    return {"schema_version": report.VERDICT_SCHEMA_VERSION, "harness_version": __version__,
            "verdict": verdict, "overridden": overridden,
            "reason": reason.strip() if overridden and reason else None,
            "actor": actor if overridden else None, "time": now,
            **{k: res[k] for k in keys},
            "exit": 0 if overridden else EXIT[verdict]}


def _res(s: str) -> Path:
    p = Path(s)
    if p.exists():
        return p
    q = runner.RESULTS_DIR / f"{s}.json"
    if q.exists():
        return q
    raise FileNotFoundError(f"result not found: {s}")


if __name__ == "__main__":
    raise SystemExit(main())
