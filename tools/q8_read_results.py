# -*- coding: utf-8 -*-
"""Print the readings that rules R1 / R2 / R3 of docs/q8-caveat-run-plan-2026-12-05.md need,
taken from the files themselves. Numbers only: no answer, no gold, no item text is printed.

Reads, if present (names are the Q8 defaults; other names can be given for a dry run):
  results/logs/q8-caveat-chain.log                         integrity result, exit marker
  results/biancang-q8-500f.json                            section 4 facts, generation failures
  results/selfcheck-biancang-q8-200.json                   R3 noise floor
  results/compare-500-qwen-base-500f-vs-biancang-q8-500f.verdict.json    R1
  results/compare-500-biancang-500f-vs-biancang-q8-500f.verdict.json     R2
  results/logs/llama-server-biancang-q8.err.log           requests over 600 s, answers at the cap

Each verdict is re-derived from its interval with the pre-registered rule (PASS: lower bound
> -0.05; FAIL: upper bound < -0.05; INCONCLUSIVE: the interval straddles -0.05) and set beside
the harness's own verdict. A mismatch is flagged, not resolved here.

Usage: python tools/q8_read_results.py [--run-doc NAME] [--selfcheck NAME] [--r1 NAME] [--r2 NAME]
                                        [--ref-run-doc NAME] [--chain-log PATH] [--server-log PATH]
--ref-run-doc (default biancang-500f.json, the Q4_K_M arm) prints the same run facts for that
arm, so the two can be read side by side; pass --ref-run-doc= to skip it.

The server-log block reuses tools/q8_speed_from_server_log.py: two requests per item (the
answer, then the extraction pass), told apart by request order, with the suffix check printed
next to the split so that a broken pairing shows up instead of being averaged in.
The extraction-pass accounting reads each row's `score_before_forcing` (None = the first
response did not parse) and `pred` (None = still no answer after the pass); counts only.

Written and tested on 2026-12-05/06 against the Q4 files before any Q8 score existed.
"""
import argparse, collections, json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
RES = ROOT / "results"
MARGIN = 0.05
EXTRACTION_MARKER = "\n\n--- extraction pass ---\n"

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from q8_speed_from_server_log import parse, summary, read_log as read_speed_log  # noqa: E402  (same folder, timing lines only)


def rule(ci):
    lo, hi = ci
    if lo > -MARGIN:
        return "PASS"
    if hi < -MARGIN:
        return "FAIL"
    return "INCONCLUSIVE"


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_verdict(name):
    path = RES / name
    if not path.exists():
        print(f"--- {name}: not present")
        return
    v = load(path)
    ci = v.get("ci") or [None, None]
    derived = rule(ci) if ci[0] is not None else None
    print(f"--- {name}")
    print(f"  harness verdict: {v.get('verdict')}   rule applied to the interval: {derived}"
          f"{'   MISMATCH' if derived != v.get('verdict') else ' (agree)'}")
    print(f"  delta {v.get('delta'):+.4f}   CI {ci}   level {v.get('level')}   margin {v.get('margin')}")
    print(f"  baseline {v.get('baseline')}  ->  candidate {v.get('candidate')}")
    print(f"  n_pairs {v.get('n_pairs')}   clusters {v.get('n_clusters')}   needed_n {v.get('needed_n')}"
          f"   p_pass_if_equal {v.get('p_pass_if_equal')}")
    print(f"  interval_verdict {v.get('interval_verdict')}   cause {v.get('interval_cause')}"
          f"   selfcheck_noise_floor {v.get('selfcheck_noise_floor')}")
    print(f"  error rate baseline {v.get('baseline_error_rate')}   candidate {v.get('candidate_error_rate')}"
          f"   max allowed {v.get('max_error_rate')}")
    print(f"  provider_parity: {v.get('provider_parity')}")
    print(f"  exit {v.get('exit')}   report_completeness {v.get('report_completeness')}   overridden {v.get('overridden')}")
    for side in ("baseline_ref", "candidate_ref"):
        r = v.get(side) or {}
        print(f"  {side}: run_id {r.get('run_id')}  provider {r.get('provider')}  served {r.get('served_models')}"
              f"  scorer {r.get('scorer_version')}  sha256 {str(r.get('sha256'))[:16]}")
    print(f"  regressed tasks (BH q=0.1): {v.get('task_regressions')}")
    print(f"  headline: {str(v.get('headline'))[:200]}")
    print(f"  time {v.get('time')}")


def read_run(name):
    path = RES / name
    if not path.exists():
        print(f"--- {name}: not present")
        return
    d = load(path)
    rows = d.get("rows") or []
    ps = d.get("provider_snapshot") or {}
    roe = d.get("rules_of_engagement") or {}
    s = d.get("summary") or {}
    print(f"--- {name}")
    print(f"  run_id {d.get('run_id')}  provider {d.get('provider')}  n {d.get('n')} / requested {d.get('n_requested')}"
          f"  cache_hits {d.get('cache_hits')}  aborted {d.get('aborted')}  partial {d.get('partial')}")
    print(f"  errors {s.get('errors')}  by kind {s.get('errors_by_kind')}")
    print(f"  provider_snapshot: temperature {ps.get('temperature')}  max_tokens {ps.get('max_tokens')}  timeout {ps.get('timeout')}")
    print(f"  rules_of_engagement: {roe}")
    print(f"  scorer_version {d.get('scorer_version')}  items_manifest_hash {d.get('items_manifest_hash')}")
    print(f"  served_models {d.get('served_models')}")
    print(f"  overall {s.get('overall')}  overall_before_forcing {s.get('overall_before_forcing')}")
    print(f"  format_failure_rate {s.get('format_failure_rate')}  truncated_rate {s.get('truncated_rate')}"
          f"  loop_rate {s.get('loop_rate')}  loop_by_task {s.get('loop_by_task')}  no_answer {s.get('no_answer')}")
    print(f"  finish_reason: {dict(collections.Counter(r.get('finish_reason') for r in rows))}")
    print(f"  rows truncated {sum(1 for r in rows if r.get('truncated'))}  degenerate {sum(1 for r in rows if r.get('degenerate'))}"
          f"  completion_tokens == 512: {sum(1 for r in rows if (r.get('usage') or {}).get('completion_tokens') == 512)}")
    lat = [r.get("latency_s") or 0 for r in rows]
    print(f"  latency_s populated: {sum(1 for x in lat if x > 0)} of {len(lat)}"
          + (f"  median {sorted(lat)[len(lat) // 2]:.0f}  max {max(lat):.0f}  total {sum(lat) / 3600:.2f} h (both passes)" if any(lat) else ""))
    # The extraction pass, accounted for: `score_before_forcing` is None when the first response
    # did not parse; `pred` is None when there is still no answer after the pass.
    with_pass = [r for r in rows if EXTRACTION_MARKER in (r.get("raw") or "")]
    first_bad = [r for r in with_pass if r.get("score_before_forcing") is None]
    both = [r for r in with_pass if r.get("score_before_forcing") is not None]
    print(f"  rows with an extraction pass: {len(with_pass)} of {len(rows)}")
    print(f"    first response unparseable: {len(first_bad)}  -> answer obtained by the pass: {sum(1 for r in first_bad if r.get('pred') is not None)}"
          f"   still no answer: {sum(1 for r in first_bad if r.get('pred') is None)}")
    print(f"    both responses parseable: {len(both)}  score raised by the pass: {sum(1 for r in both if r['score'] > r['score_before_forcing'])}"
          f"   lowered: {sum(1 for r in both if r['score'] < r['score_before_forcing'])}")
    print(f"  critical {sum(1 for r in rows if r.get('critical'))}  near_miss {sum(1 for r in rows if r.get('near_miss'))}"
          f"  format_failure {sum(1 for r in rows if r.get('format_failure'))}  cached {sum(1 for r in rows if r.get('cached'))}"
          f"  served_model_reported false: {sum(1 for r in rows if not r.get('served_model_reported'))}")
    by_task = collections.defaultdict(list)
    for r in rows:
        by_task[r.get("task")].append(r.get("score") or 0)
    print("  score by task: " + "  ".join(f"{t} {sum(x) / len(x):.3f} (n={len(x)})" for t, x in sorted(by_task.items())))


def read_selfcheck(name):
    path = RES / name
    if not path.exists():
        print(f"--- {name}: not present")
        return
    s = load(path)
    print(f"--- {name}")
    print(f"  provider {s.get('provider')}  limit {s.get('limit')}  prompt_variant {s.get('prompt_variant')}  forcing {s.get('forcing')}")
    print(f"  noise_floor {s.get('noise_floor')}  delta {s.get('delta')}  ci {s.get('ci')}  level {s.get('level')}"
          f"  n_pairs {s.get('n_pairs')}  clusters {s.get('n_clusters')}  time {s.get('time')}")


def read_chain_log(path):
    """The chain's log, or the continuation's (tools/q8_caveat_continue.ps1): phase lines and
    every integrity-check line. No score is in these logs. The marker is named after the log."""
    if not path.exists():
        print(f"--- {path.name}: not present")
        return
    print(f"--- {path.name}")
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if re.search(r"INTEGRITY|\] +(PASS|FAIL) |STOP|selfcheck|compare|chain done|continuation|main run|server ready|model verified|smoke|OPERATOR NOTE", line):
            print("  " + line[:220])
    marker = path.with_name(path.stem + ".done.txt")
    print(f"  marker {marker.name}: {marker.read_text(encoding='utf-8').strip() if marker.exists() else 'none'}")


def launched_and_resent(text, completed):
    """(launched, in flight, re-sent) from line order: in flight = launch lines after the last
    completion line. launched - completed - in flight = requests that did not complete normally
    and were sent again. (An earlier version assumed exactly one request in flight, which reads
    0 on a finished log.)"""
    lines = text.splitlines()
    last_done = max((i for i, l in enumerate(lines) if "total time =" in l), default=-1)
    launch_lines = [i for i, l in enumerate(lines) if "launch_slot_: " in l and "processing task" in l]
    inflight = sum(1 for i in launch_lines if i > last_done)
    return len(launch_lines), inflight, max(0, len(launch_lines) - completed - inflight)


def read_server_log(path):
    """Timing lines only. First answers and extraction passes are told apart by request order
    (two requests per item, verified by the suffix check printed here)."""
    if not path.exists():
        return
    d = read_speed_log(str(path))
    t = path.read_text(encoding="utf-8", errors="replace")
    launched, inflight, resent = launched_and_resent(t, d["requests"])
    pc, f, e = d["pairing_check"], d["main_first_answers"], d["main_extraction_passes"]
    print(f"--- {path.name}")
    print(f"  requests completed {d['requests']}  launched {launched} (in flight {inflight})  re-sent after a failed request: {resent}"
          f"  items finished (two requests each) {d['items_finished_two_requests_each']}"
          + (f"  requests after the main run (selfcheck) {d['requests_after_main_run_selfcheck']['requests']}" if d["requests_after_main_run_selfcheck"] else ""))
    st = pc["suffix_tokens"]
    st_range = f"{st['min']}-{st['max']}" if st else "none"
    print(f"  pairing check: {pc['pairs']} pairs, suffix tokens {st_range}"
          f", outside 40-46: {pc['pairs_outside_40_to_46']}, sequence anomalies {pc['sequence_anomalies']}  -> split trustworthy: {pc['split_trustworthy']}")
    print(f"  first answers:      at the 512 cap {f['answers_at_max_tokens_512']}  over 600 s {f['requests_over_600s']}  over 1800 s {f['requests_over_1800s']}"
          f"  decode tok/s median {f['decode_tok_s']['median'] if f['decode_tok_s'] else None}  {f['request_hours']} h")
    print(f"  extraction passes:  at the 512 cap {e['answers_at_max_tokens_512']}  over 600 s {e['requests_over_600s']}  over 1800 s {e['requests_over_1800s']}"
          f"  decode tok/s median {e['decode_tok_s']['median'] if e['decode_tok_s'] else None}  {e['request_hours']} h")
    a = d["all_requests"]
    print(f"  all requests: {a['requests']}  longest {a['longest_request_s']} s  total {a['request_hours']} h  prompt eval tok/s median {a['prompt_eval_tok_s']['median'] if a['prompt_eval_tok_s'] else None}"
          f"  server truncated-flag ones {d['server_truncated_flag_ones']}")


def read_selfcheck_server_log(path):
    """The continuation's server log (the selfcheck). Timing lines only. Request #1 is the smoke
    request; under `--forcing all` every item-pass is two requests, so item-passes finished =
    (requests - 1) / 2, out of 400 (200 items x 2 passes)."""
    if not path.exists():
        return
    text = path.read_text(encoding="utf-8", errors="replace")
    reqs, anomalies, open_tail = parse(text)
    a = summary(reqs[1:]) if len(reqs) > 1 else None
    launched, inflight, resent = launched_and_resent(text, len(reqs))
    print(f"--- {path.name} (selfcheck server log)")
    print(f"  requests completed {len(reqs)} (the first one is the smoke)  launched {launched} (in flight {inflight})  re-sent after a failed request: {resent}"
          f"  a request open at log end: {open_tail}  sequence anomalies {anomalies}")
    if a:
        print(f"  item-passes finished about {(len(reqs) - 1) // 2} of 400  at the 512 cap {a['answers_at_max_tokens_512']}  over 600 s {a['requests_over_600s']}  over 1800 s {a['requests_over_1800s']}"
              f"  longest {a['longest_request_s']} s  total {a['request_hours']} h  decode tok/s median {a['decode_tok_s']['median'] if a['decode_tok_s'] else None}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-doc", default="biancang-q8-500f.json")
    ap.add_argument("--ref-run-doc", default="biancang-500f.json",
                    help="the Q4_K_M arm's run document, printed with the same facts for a side-by-side reading ('' to skip)")
    ap.add_argument("--selfcheck", default="selfcheck-biancang-q8-200.json")
    ap.add_argument("--r1", default="compare-500-qwen-base-500f-vs-biancang-q8-500f.verdict.json")
    ap.add_argument("--r2", default="compare-500-biancang-500f-vs-biancang-q8-500f.verdict.json")
    ap.add_argument("--chain-log", default=str(RES / "logs" / "q8-caveat-chain.log"))
    ap.add_argument("--continue-log", default=str(RES / "logs" / "q8-caveat-continue.log"),
                    help="the continuation after the chain's integrity stop (plan revision 3)")
    ap.add_argument("--server-log", default=str(RES / "logs" / "llama-server-biancang-q8.err.log"))
    ap.add_argument("--continue-server-log", default=str(RES / "logs" / "llama-server-biancang-q8.continue.err.log"))
    ap.add_argument("--logs-only", action="store_true",
                    help="print the logs (timing and phase lines only) and stop: no run document, no selfcheck file, no verdict")
    a = ap.parse_args()
    read_chain_log(pathlib.Path(a.chain_log))
    read_chain_log(pathlib.Path(a.continue_log))
    read_server_log(pathlib.Path(a.server_log))
    read_selfcheck_server_log(pathlib.Path(a.continue_server_log))
    if a.logs_only:
        return
    read_run(a.run_doc)
    if a.ref_run_doc:
        read_run(a.ref_run_doc)
    read_selfcheck(a.selfcheck)
    read_verdict(a.r1)
    read_verdict(a.r2)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
