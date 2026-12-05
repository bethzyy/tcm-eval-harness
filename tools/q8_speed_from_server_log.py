# -*- coding: utf-8 -*-
"""Decode / prompt-eval speed read from llama-server request logs (timing lines only).
Never reads an answer. Usage: python tools/q8_speed_from_server_log.py <server.err.log> [...]
Prints one JSON object per log. Written 2026-12-05 23:45 for the Q8 caveat run, revision 2."""
import json, re, statistics, sys

PROMPT = re.compile(r"prompt eval time =\s+([\d.]+) ms /\s+(\d+) tokens")
EVAL = re.compile(r"\|\s+eval time =\s+([\d.]+) ms /\s+(\d+) tokens")
TOTAL = re.compile(r"total time =\s+([\d.]+) ms /\s+(\d+) tokens")
TRUNC = re.compile(r"stop processing: n_tokens =\s+(\d+), truncated =\s+(\d)")

for path in sys.argv[1:]:
    text = open(path, encoding="utf-8", errors="replace").read()
    pe, ev, tot, tr = [], [], [], []
    for m in PROMPT.finditer(text):
        ms, n = float(m.group(1)), int(m.group(2))
        if n:
            pe.append(n / (ms / 1000))
    for m in EVAL.finditer(text):
        ms, n = float(m.group(1)), int(m.group(2))
        if n:
            ev.append({"tok_s": n / (ms / 1000), "ms": ms, "n": n})
    for m in TOTAL.finditer(text):
        tot.append({"ms": float(m.group(1)), "n": int(m.group(2))})
    for m in TRUNC.finditer(text):
        tr.append(int(m.group(2)))

    def q(a, k="tok_s"):
        a = sorted(x[k] for x in a) if a and isinstance(a[0], dict) else sorted(a)
        if not a:
            return None
        return {"n": len(a), "min": round(a[0], 2), "median": round(a[len(a) // 2], 2), "max": round(a[-1], 2)}
    longest_gen = max((x["n"] for x in ev), default=0)
    print(json.dumps({
        "log": path.replace("\\", "/").split("/")[-1],
        "requests": len(tot),
        "prompt_eval_tok_s": q(pe),
        "eval_tok_s": q(ev),
        "generated_tokens_longest": longest_gen,
        "s_per_512_tokens_at_median": (round(512 / statistics.median(x["tok_s"] for x in ev), 0) if ev else None),
        "request_total_s": q([{"tok_s": x["ms"] / 1000} for x in tot]),
        "truncated_requests": sum(tr),
    }, ensure_ascii=False))
