# -*- coding: utf-8 -*-
"""Decode / prompt-eval speed read from llama-server request logs (timing lines only).
Never reads an answer. Usage: python tools/q8_speed_from_server_log.py <server.err.log> [...]
Prints one JSON object per log. Written 2026-12-05 23:45 for the Q8 caveat run, revision 2;
reworked 2026-12-06 to pair requests into items.

Why pairing: under `--forcing all` every item is exactly two requests, sent one after the other
(workers 1): the first answer, then an extraction pass whose prompt is the item + the first
answer + a fixed suffix. The server only re-evaluates the part of a prompt it has not just seen,
so the extraction pass shows (first answer's tokens + suffix) new prompt tokens. Checked on
attempt 2 at 15:52 on 306 pairs: all within 42-44 tokens. That check is repeated here; if it
fails, the first/extraction split below must not be trusted (the tool says so).
Request #1 is the chain's smoke test, not an item. Requests 2..1001 are the main run's 500
items; anything after that is the selfcheck. That boundary is specific to this chain's log:
on any other log only `all_requests` means what it says.
"""
import json, re, statistics, sys

PROMPT = re.compile(r"prompt eval time =\s+([\d.]+) ms /\s+(\d+) tokens")
EVAL = re.compile(r"(?<!prompt )eval time =\s+([\d.]+) ms /\s+(\d+) tokens")
TOTAL = re.compile(r"total time =\s+([\d.]+) ms /\s+(\d+) tokens")
TRUNC = re.compile(r"stop processing: n_tokens =\s+(\d+), truncated =\s+(\d)")


def parse(text):
    """Completed requests in completion order. A `total time` line closes a request; a request
    whose prompt was fully cached prints no prompt-eval line, so prompt may be None."""
    reqs, cur, anomalies = [], {"prompt": None, "eval": None}, 0
    for line in text.splitlines():
        m = PROMPT.search(line)
        if m:
            if cur["prompt"] is not None or cur["eval"] is not None:
                anomalies += 1
            cur["prompt"] = (float(m.group(1)), int(m.group(2)))
            continue
        m = EVAL.search(line)
        if m:
            if cur["eval"] is not None:
                anomalies += 1
            cur["eval"] = (float(m.group(1)), int(m.group(2)))
            continue
        m = TOTAL.search(line)
        if m:
            reqs.append({"prompt": cur["prompt"], "eval": cur["eval"], "total": (float(m.group(1)), int(m.group(2)))})
            cur = {"prompt": None, "eval": None}
    return reqs, anomalies, (cur["prompt"] is not None or cur["eval"] is not None)


def q(values):
    a = sorted(values)
    if not a:
        return None
    return {"n": len(a), "min": round(a[0], 2), "median": round(a[len(a) // 2], 2), "max": round(a[-1], 2)}


def summary(reqs):
    """Speed figures for a list of requests (or one pass of them)."""
    dec = [r["eval"][1] / (r["eval"][0] / 1000) for r in reqs if r["eval"] and r["eval"][1]]
    pe = [r["prompt"][1] / (r["prompt"][0] / 1000) for r in reqs if r["prompt"] and r["prompt"][1]]
    return {
        "requests": len(reqs),
        "without_eval_line": sum(1 for r in reqs if not r["eval"]),
        "decode_tok_s": q(dec),
        "prompt_eval_tok_s": q(pe),
        "generated_tokens": sum(r["eval"][1] for r in reqs if r["eval"]),
        "answers_at_max_tokens_512": sum(1 for r in reqs if r["eval"] and r["eval"][1] == 512),
        "requests_over_600s": sum(1 for r in reqs if r["total"][0] > 600000),
        "requests_over_1800s": sum(1 for r in reqs if r["total"][0] > 1800000),
        "longest_request_s": round(max((r["total"][0] for r in reqs), default=0) / 1000, 1),
        "request_hours": round(sum(r["total"][0] for r in reqs) / 3600000, 2),
    }


def read_log(path):
    """Everything this tool can say about one server log (see the module docstring)."""
    text = open(path, encoding="utf-8", errors="replace").read()
    reqs, anomalies, open_tail = parse(text)
    tr = [int(m.group(2)) for m in TRUNC.finditer(text)]
    rest = reqs[1:]                                             # request 1 is the smoke test
    main, after = rest[:1000], rest[1000:]
    first = [r for i, r in enumerate(main) if i % 2 == 0]       # k = 1, 3, 5, ... after the smoke
    extr = [r for i, r in enumerate(main) if i % 2 == 1]        # k = 2, 4, 6, ...
    # the pairing check: new prompt tokens of an extraction pass = tokens the first pass generated + suffix
    suffix = [e["prompt"][1] - f["eval"][1] for f, e in zip(first, extr)
              if f["eval"] and e["prompt"]]
    off = sum(1 for s in suffix if not 40 <= s <= 46)
    all_dec = [r["eval"][1] / (r["eval"][0] / 1000) for r in reqs if r["eval"] and r["eval"][1]]
    med = statistics.median(all_dec) if all_dec else None
    return {
        "log": path.replace("\\", "/").split("/")[-1],
        "requests": len(reqs),
        "requests_after_smoke": len(rest),
        "items_finished_two_requests_each": len(main) // 2,
        "pairing_check": {
            "pairs": len(suffix), "suffix_tokens": q(suffix), "pairs_outside_40_to_46": off,
            "sequence_anomalies": anomalies, "request_open_at_log_end": open_tail,
            "split_trustworthy": bool(suffix) and off == 0 and anomalies == 0,
        },
        "all_requests": summary(reqs),
        "main_run": summary(main),
        "main_first_answers": summary(first),
        "main_extraction_passes": summary(extr),
        "requests_after_main_run_selfcheck": summary(after) if after else None,
        "s_per_512_tokens_at_median": (round(512 / med, 0) if med else None),
        "server_truncated_flag_ones": sum(tr),
        # kept from the first version of this tool (2026-12-05), same meaning
        "generated_tokens_longest": max((r["eval"][1] for r in reqs if r["eval"]), default=0),
        "answers_at_max_tokens_512": sum(1 for r in reqs if r["eval"] and r["eval"][1] == 512),
    }


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(json.dumps(read_log(path), ensure_ascii=False))
