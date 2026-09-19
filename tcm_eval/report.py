# -*- coding: utf-8 -*-
"""Markdown reports: single-run summary, baseline-vs-candidate regression diff,
and the item manifest used for versioning / cross-benchmark leakage checks."""
from __future__ import annotations

import json
from pathlib import Path

from .datasets import Item


def _load(p: Path) -> dict:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def run_markdown(p: Path) -> str:
    d = _load(p)
    s = d["summary"]
    lines = [f"# {d['run_id']}  ·  {d['provider']}:{d['model']}",
             f"{d.get('label','')}  ",
             f"scored **{s['n']}** · overall **{s['overall']:.3f}** · no-answer {s['no_answer']} · "
             f"answer-forced {s.get('forced', 0)} · provider errors {s.get('errors', 0)} · cache hits {d['cache_hits']}",
             "", "| task | n | score |", "|---|---:|---:|"]
    for k, v in s["per_task"].items():
        lines.append(f"| {k} | {v['n']} | {v['score']:.3f} |")
    return "\n".join(lines) + "\n"


def compare(base_p: Path, cand_p: Path, threshold: float = 0.05) -> tuple[str, bool]:
    """Return (markdown, passed). Fails when overall or any task drops by > threshold,
    measured only on items both runs share (so different slices don't fake a regression)."""
    b, c = _load(base_p), _load(cand_p)
    bi = {r["id"]: r for r in b["rows"] if not r.get("error")}
    ci = {r["id"]: r for r in c["rows"] if not r.get("error")}
    errs = sum(1 for r in b["rows"] if r.get("error")) + sum(1 for r in c["rows"] if r.get("error"))
    shared = sorted(set(bi) & set(ci))
    drift = [i for i in shared if bi[i]["fingerprint"] != ci[i]["fingerprint"]]
    by: dict[str, list[tuple[float, float]]] = {}
    flips_down, flips_up = [], []
    for i in shared:
        k = f"{bi[i]['bench']}/{bi[i]['task']}"
        by.setdefault(k, []).append((bi[i]["score"], ci[i]["score"]))
        if bi[i]["score"] > ci[i]["score"]:
            flips_down.append(i)
        elif bi[i]["score"] < ci[i]["score"]:
            flips_up.append(i)
    lines = [f"# Regression check", "",
             f"baseline **{b['run_id']}** ({b['provider']}:{b['model']})  →  candidate **{c['run_id']}** ({c['provider']}:{c['model']})",
             f"shared items: {len(shared)} · only-in-baseline {len(set(bi)-set(ci))} · only-in-candidate {len(set(ci)-set(bi))}"
             + (f" · **prompt drift on {len(drift)} items**" if drift else "")
             + (f" · provider errors excluded: {errs}" if errs else ""),
             "", "| task | n | baseline | candidate | Δ | |", "|---|---:|---:|---:|---:|---|"]
    passed = True
    tot_b = tot_c = 0.0
    for k, pairs in sorted(by.items()):
        mb = sum(p[0] for p in pairs) / len(pairs)
        mc = sum(p[1] for p in pairs) / len(pairs)
        tot_b += sum(p[0] for p in pairs)
        tot_c += sum(p[1] for p in pairs)
        d = mc - mb
        flag = "🔴" if d < -threshold else ("🟢" if d > threshold else "")
        if d < -threshold:
            passed = False
        lines.append(f"| {k} | {len(pairs)} | {mb:.3f} | {mc:.3f} | {d:+.3f} | {flag} |")
    if shared:
        ob, oc = tot_b / len(shared), tot_c / len(shared)
        if oc - ob < -threshold:
            passed = False
        lines.append(f"| **overall** | {len(shared)} | **{ob:.3f}** | **{oc:.3f}** | **{oc-ob:+.3f}** | {'🔴' if oc-ob < -threshold else ''} |")
    lines += ["", f"flipped ✓→✗: {len(flips_down)}   ✗→✓: {len(flips_up)}   threshold {threshold}   → **{'PASS' if passed else 'FAIL'}**"]
    if flips_down:
        lines += ["", "<details><summary>items that got worse</summary>", ""]
        for i in flips_down[:50]:
            lines.append(f"- `{i}` gold {bi[i]['gold']} · base {bi[i]['pred']} → cand {ci[i]['pred']}")
        lines += ["", "</details>"]
    return "\n".join(lines) + "\n", passed


def manifest(items: list[Item]) -> dict:
    """Item fingerprints + cross-benchmark duplicates (same prompt body in two benches
    means a model that saw one has effectively seen the other)."""
    body = {}
    for it in items:
        key = it.prompt.split("\n\n", 1)[-1].strip()
        body.setdefault(key, []).append(it.id)
    dups = [ids for ids in body.values() if len({i.split(":")[0] for i in ids}) > 1]
    return {"n": len(items),
            "per_bench": {b: sum(1 for it in items if it.bench == b) for b in sorted({it.bench for it in items})},
            "cross_bench_duplicates": dups,
            "items": {it.id: it.fingerprint for it in items}}
