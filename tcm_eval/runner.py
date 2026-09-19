# -*- coding: utf-8 -*-
"""Run a benchmark slice through a provider with an on-disk cache.

Cache key = sha256(provider:model | prompt | temperature). A re-run with the
same key never hits the network, so `compare` runs are cheap and CI can
re-score old outputs after a scorer change without paying for tokens.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from .datasets import Item
from .providers import Provider
from .scoring import extract, score

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache"
RESULTS_DIR = ROOT / "results"


def _cache_path(p: Provider, prompt: str) -> Path:
    h = hashlib.sha256(f"{p.tag}|{p.temperature}|{p.max_tokens}|{prompt}".encode("utf-8")).hexdigest()
    return CACHE_DIR / p.name / f"{h}.json"


def _ask(p: Provider, it: Item, system: str | None, use_cache: bool) -> tuple[str, bool, float]:
    cp = _cache_path(p, it.prompt)
    if use_cache and cp.exists():
        return json.loads(cp.read_text(encoding="utf-8"))["raw"], True, 0.0
    t0 = time.time()
    raw = p.complete(it.prompt, system=system)
    dt = time.time() - t0
    cp.parent.mkdir(parents=True, exist_ok=True)
    cp.write_text(json.dumps({"raw": raw, "model": p.tag, "at": datetime.now(timezone.utc).isoformat(),
                              "latency_s": round(dt, 2)}, ensure_ascii=False), encoding="utf-8")
    return raw, False, dt


def run(items: list[Item], provider: Provider, *, run_id: str | None = None, workers: int = 4,
        system: str | None = None, use_cache: bool = True, label: str = "") -> Path:
    run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"{run_id}.json"
    rows: list[dict] = []
    started = datetime.now(timezone.utc).isoformat()
    hits = 0

    def work(it: Item) -> dict:
        try:
            raw, cached, dt = _ask(provider, it, system, use_cache)
            pred = extract(it, raw)
            forced = False
            if pred is None and raw:            # answer-forcing: one short follow-up, no reasoning
                force = Item(it.id, it.bench, it.task, it.kind,
                             it.prompt + "\n\n你上一次的回答被截断或没有给出最终答案。现在只输出最后一行，格式严格为：【答案】: X <eoa>，不要任何分析。",
                             it.answer, it.options, it.meta)
                raw2, _, dt2 = _ask(provider, force, system, use_cache)
                pred = extract(it, raw2)
                raw = raw + "\n\n--- answer-forcing ---\n" + raw2
                dt += dt2
                forced = True
            s, detail = score(it, pred)
            return {"id": it.id, "bench": it.bench, "task": it.task, "kind": it.kind, "score": s,
                    "pred": pred, "gold": it.answer, "detail": detail, "cached": cached, "forced": forced,
                    "latency_s": round(dt, 2), "fingerprint": it.fingerprint, "raw": raw}
        except Exception as e:  # keep the run alive; infra errors are recorded, NOT scored as 0
            return {"id": it.id, "bench": it.bench, "task": it.task, "kind": it.kind, "score": None,
                    "pred": None, "gold": it.answer, "detail": {"error": str(e)[:300]}, "cached": False,
                    "forced": False, "latency_s": 0.0, "fingerprint": it.fingerprint, "raw": "", "error": True}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(work, it): it for it in items}
        for n, f in enumerate(as_completed(futs), 1):
            r = f.result()
            rows.append(r)
            hits += r["cached"]
            shown = "ERR" if r.get("error") else f"{r['score']:.1f}"
            print(f"\r  {n}/{len(items)}  cache={hits}  last={r['task']} {shown}", end="", file=sys.stderr)
    print(file=sys.stderr)
    rows.sort(key=lambda r: r["id"])
    summary = summarize(rows)
    doc = {"run_id": run_id, "label": label, "provider": provider.name, "model": provider.model,
           "temperature": provider.temperature, "started": started, "finished": datetime.now(timezone.utc).isoformat(),
           "n": len(rows), "cache_hits": hits, "summary": summary, "rows": rows}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def summarize(rows: list[dict]) -> dict:
    """Errors (provider failures) are counted separately and excluded from every mean."""
    ok = [r for r in rows if not r.get("error")]
    by: dict[str, list[float]] = {}
    for r in ok:
        by.setdefault(f"{r['bench']}/{r['task']}", []).append(r["score"])
    per_task = {k: {"n": len(v), "score": round(sum(v) / len(v), 4)} for k, v in sorted(by.items())}
    allv = [r["score"] for r in ok]
    return {"overall": round(sum(allv) / len(allv), 4) if allv else 0.0,
            "n": len(allv), "errors": len(rows) - len(ok),
            "no_answer": sum(1 for r in ok if r["pred"] is None),
            "forced": sum(1 for r in ok if r.get("forced")), "per_task": per_task}
