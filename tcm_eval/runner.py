# -*- coding: utf-8 -*-
"""Run a benchmark slice through a provider with an on-disk cache.

Two things here decide whether any number this harness prints can be trusted.

**The cache key.** It is the sha256 of the full request body plus the base URL.
v0.1 hashed only ``provider:model | temperature | max_tokens | prompt``, which
meant that enabling ``thinking`` in providers.yaml, or editing the system
prompt, hit the cache on every single item: zero tokens spent, and a report
saying "no change". A cache whose key omits part of the request does not speed
up comparisons, it fabricates them.

**Answer forcing.** v0.1 asked a follow-up question only for items whose first
response was unparseable, and that follow-up forbade any analysis. So items a
model fumbled were re-asked under harder conditions, and only for models that
fumble — a systematic, model-dependent bias sitting directly under every
cross-model comparison. Forcing is now symmetric: either every item gets the
second pass (``--forcing all``) or none does (the default), and when it runs it
carries the first response into the prompt so the second call extracts rather
than re-answers.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from . import scoring
from .datasets import Item
from .providers import Completion, Provider
from .scoring import extract, score

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = ROOT / ".cache"
RESULTS_DIR = ROOT / "results"

FORCE_SUFFIX = (
    "\n\n以上是你刚才的回答。请不要重新作答，只把其中的最终答案按格式输出，"
    "最后一行必须严格写成：【答案】: X <eoa>"
)


def scorer_version() -> str:
    """Hash of the scoring module's source.

    `compare` reads scores that were written at run time, so changing a scorer
    and re-comparing shows nothing: both files still hold the old numbers. The
    hash lets the report refuse to compare runs that were scored by different
    code instead of quietly mixing them.
    """
    src = Path(scoring.__file__).read_bytes()
    return hashlib.sha256(src).hexdigest()[:16]


def _cache_path(p: Provider, body: dict) -> Path:
    payload = json.dumps({"base_url": p.base_url, "body": body}, sort_keys=True, ensure_ascii=False)
    h = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return CACHE_DIR / p.name / f"{h}.json"


def _ask(p: Provider, prompt: str, system: str | None, use_cache: bool) -> tuple[Completion, bool, float]:
    body = p.request_body(prompt, system)
    cp = _cache_path(p, body)
    if use_cache and cp.exists():
        d = json.loads(cp.read_text(encoding="utf-8"))
        return (Completion(text=d["raw"], model=d.get("served_model", ""),
                           finish_reason=d.get("finish_reason", ""), usage=d.get("usage")), True, 0.0)
    t0 = time.time()
    comp = p.complete(prompt, system=system)
    dt = time.time() - t0
    # The write is gated too, not just the read. `--no-cache` and `selfcheck`
    # exist precisely to measure re-run variance with the cache out of the way;
    # if they still populate it, the next cached run silently inherits a
    # self-check response and the noise floor it measured becomes unrepeatable.
    if use_cache:
        cp.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps({"raw": comp.text, "served_model": comp.model,
                              "finish_reason": comp.finish_reason, "usage": comp.usage,
                              "at": datetime.now(timezone.utc).isoformat(),
                              "latency_s": round(dt, 2)}, ensure_ascii=False)
        # Temp file + replace: a Ctrl-C partway through write_text used to leave
        # truncated JSON that the next run hit as a decode error. That was caught
        # and recorded as a provider error row, so the slice quietly shrank and
        # the report showed a clean run over fewer items.
        tmp = cp.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, cp)
    return comp, False, dt


def run(items: list[Item], provider: Provider, *, run_id: str | None = None, workers: int = 4,
        system: str | None = None, use_cache: bool = True, label: str = "",
        forcing: str = "off") -> Path:
    run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"{run_id}.json"
    rows: list[dict] = []
    started = datetime.now(timezone.utc).isoformat()
    hits = 0

    def work(it: Item) -> dict:
        try:
            comp, cached, dt = _ask(provider, it.prompt, system, use_cache)
            raw = comp.text
            pred_first = extract(it, raw)
            score_first, _ = score(it, pred_first)
            pred, forced = pred_first, False
            if forcing == "all":
                # Symmetric: every item gets the same second pass, carrying the
                # first response so this is extraction, not a second attempt.
                comp2, _, dt2 = _ask(provider, it.prompt + "\n\n" + raw + FORCE_SUFFIX,
                                     system, use_cache)
                dt += dt2
                forced = True
                pred2 = extract(it, comp2.text)
                if pred2 is not None:
                    pred = pred2
                raw = raw + "\n\n--- extraction pass ---\n" + comp2.text
            s, detail = score(it, pred)
            return {"id": it.id, "bench": it.bench, "task": it.task, "kind": it.kind,
                    "cluster": it.cluster, "score": s, "pred": pred, "gold": it.answer,
                    "detail": detail, "cached": cached, "forced": forced,
                    "format_failure": bool(detail.get("format_failure")),
                    "critical": bool(detail.get("critical")),
                    "score_before_forcing": score_first,
                    "finish_reason": comp.finish_reason, "served_model": comp.model,
                    "latency_s": round(dt, 2), "fingerprint": it.fingerprint, "raw": raw}
        except Exception as e:  # keep the run alive; infra errors are recorded, NOT scored as 0
            return {"id": it.id, "bench": it.bench, "task": it.task, "kind": it.kind,
                    "cluster": it.cluster, "score": None, "pred": None, "gold": it.answer,
                    "detail": {"error": str(e)[:300]}, "cached": False, "forced": False,
                    "format_failure": False, "critical": False, "score_before_forcing": None,
                    "finish_reason": "", "served_model": "", "latency_s": 0.0,
                    "fingerprint": it.fingerprint, "raw": "", "error": True}

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(work, it): it for it in items}
        for n, f in enumerate(as_completed(futs), 1):
            r = f.result()
            rows.append(r)
            hits += r["cached"]
            # The carriage return only overwrites on a terminal. Piped into a file
            # or a CI log it emits one line per item, which buries the report the
            # command exists to print — so outside a tty it stays quiet.
            if sys.stderr.isatty():
                shown = "ERR" if r.get("error") else f"{r['score']:.1f}"
                print(f"\r  {n}/{len(items)}  cache={hits}  last={r['task']} {shown}",
                      end="", file=sys.stderr)
    if sys.stderr.isatty():
        print(file=sys.stderr)
    rows.sort(key=lambda r: r["id"])
    served = sorted({r["served_model"] for r in rows if r.get("served_model")})
    doc = {"run_id": run_id, "label": label, "provider": provider.name, "model": provider.model,
           "served_models": served, "temperature": provider.temperature,
           "scorer_version": scorer_version(), "forcing": forcing,
           "started": started, "finished": datetime.now(timezone.utc).isoformat(),
           "n": len(rows), "cache_hits": hits, "summary": summarize(rows), "rows": rows}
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
    before = [r["score_before_forcing"] for r in ok if r.get("score_before_forcing") is not None]
    return {"overall": round(sum(allv) / len(allv), 4) if allv else 0.0,
            "n": len(allv), "errors": len(rows) - len(ok),
            "no_answer": sum(1 for r in ok if r["pred"] is None),
            # Separating these two answers the question every reader of a TCM
            # leaderboard actually has: is this model short on knowledge, or
            # just bad at following the answer format?
            "format_failure_rate": round(sum(1 for r in ok if r.get("format_failure")) / len(ok), 4) if ok else 0.0,
            "critical_error_rate": round(sum(1 for r in ok if r.get("critical")) / len(ok), 4) if ok else 0.0,
            "forced": sum(1 for r in ok if r.get("forced")),
            "overall_before_forcing": round(sum(before) / len(before), 4) if before else None,
            "per_task": per_task}
