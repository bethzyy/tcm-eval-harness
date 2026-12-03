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

**What counts as an error row.** Only a provider failure (``ProviderError`` or
an httpx exception) becomes an error row. Anything else — a bug in the scorer,
a loader that produced an item the extractor cannot handle — aborts the run
with a non-zero exit. The old ``except Exception`` recorded a ``TypeError``
from the scorer as a "provider error", excluded the item from every mean, and
let the gate pass over the top of it.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from datetime import datetime, timezone
from pathlib import Path

import httpx

from . import __version__, paths, scoring
from .datasets import Item
from .degeneration import detect as detect_loop
from .degeneration import is_answer_loop, row_loop
from .providers import Completion, Provider, ProviderError
from .scoring import extract, score

ROOT = paths.SRC_ROOT
#: Writable locations (see `tcm_eval.paths`): the repository's .cache/ and
#: results/ in a checkout, the user cache dir and ./results when installed,
#: both under $TCM_EVAL_HOME when that is set.
CACHE_DIR = paths.cache_dir()
RESULTS_DIR = paths.results_dir()

FORCE_SUFFIX = (
    "\n\n以上是你刚才的回答。请不要重新作答，只把其中的最终答案按格式输出，"
    "最后一行必须严格写成：【答案】: X <eoa>"
)

#: Circuit breaker. A run stops — writing what it has, marked ``aborted`` —
#: after this many provider errors in a row, or when the first
#: ``EARLY_WINDOW`` items came back with more than ``EARLY_ERROR_RATE`` errors.
#: An endpoint that is down should cost minutes, not hours and a bill.
MAX_CONSECUTIVE_ERRORS = 8
EARLY_WINDOW = 50
EARLY_ERROR_RATE = 0.20

#: After the breaker trips, how long to wait for workers that are mid-request
#: before writing the partial file without them. The stop event ends their
#: retry sleeps at once, so this only covers a request already on the wire.
ABORT_GRACE_S = 30.0

#: Version of the run-result document this module writes (SPEC.md §5,
#: tcm_eval/schemas/run-1.0.json).
RUN_SCHEMA_VERSION = "1.0"

#: Provider config fields that may go into a run file. Anything else — and in
#: particular the key and where it came from — stays out; the run schema
#: rejects key-like property names on top of this allow-list.
_SNAPSHOT_FIELDS = ("kind", "base_url", "model", "temperature", "max_tokens", "timeout")


def manifest_hash() -> str | None:
    """sha256 of data/manifest.json (line endings normalised), or None."""
    p = paths.data_dir() / "manifest.json"
    try:
        return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def provider_snapshot(provider: Provider) -> dict:
    """The request parameters that shaped the answers, without any secret."""
    snap = {k: getattr(provider, k, None) for k in _SNAPSHOT_FIELDS}
    extra = getattr(provider, "extra", None)
    if extra:
        snap["extra"] = {k: v for k, v in extra.items()
                         if not any(s in k.lower() for s in ("key", "secret", "token", "auth", "password"))}
    return snap


#: finish_reason values that mean the response was cut off by max_tokens.
TRUNCATED_REASONS = ("length", "max_tokens")


class RunAborted(RuntimeError):
    """The run stopped early. `path` is the partial result file that was written."""

    def __init__(self, msg: str, path: Path):
        super().__init__(msg)
        self.path = path


def scorer_inputs() -> list[Path]:
    """Everything a score depends on besides the item and the response: the
    scorer, the safety checker, the synonym module, and the tables they read.
    Editing one synonym group changes scores as surely as editing the scorer."""
    here = Path(scoring.__file__).resolve().parent
    data = paths.data_dir()
    return ([here / "scoring.py", here / "safety.py", here / "synonyms.py"]
            + sorted((data / "safety").glob("*.json")) + sorted((data / "synonyms").glob("*.json")))


def scorer_version() -> str:
    """Hash of the scorer's source and its tables.

    `compare` reads scores that were written at run time, so changing a scorer
    and re-comparing shows nothing: both files still hold the old numbers. The
    hash lets the report refuse to compare runs that were scored by different
    code instead of quietly mixing them. Since v0.4 it also covers
    `safety.py`, `synonyms.py` and the JSON tables under `data/safety/` and
    `data/synonyms/`.
    """
    h = hashlib.sha256()
    for f in scorer_inputs():
        if f.exists():
            h.update(f.name.encode("utf-8") + b"\0")
            # Line endings are normalised so a Windows checkout and a Linux CI
            # runner agree on the hash of the same text.
            h.update(f.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()[:16]


def _cache_path(p: Provider, body: dict) -> Path:
    payload = json.dumps({"base_url": p.base_url, "body": body}, sort_keys=True, ensure_ascii=False)
    h = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return CACHE_DIR / p.name / f"{h}.json"


def _atomic_write(cp: Path, payload: str) -> None:
    """Write via a unique temp file and rename into place.

    The temp name used to be ``<hash>.<pid>.tmp`` — unique per process, not per
    thread. Two workers on the same prompt (TCMBench has identical items under
    different task names) shared one temp file: 105 of 160 concurrent writes
    raised on Windows, and every one of those became an "error row".
    ``mkstemp`` is unique per call. If the rename still loses a race, the other
    writer has put the same bytes there and the loss is harmless.
    """
    cp.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=cp.parent, prefix=cp.stem + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
        try:
            os.replace(tmp, cp)
        except OSError:
            if not cp.exists():
                raise
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _ask(p: Provider, prompt: str, system: str | None, use_cache: bool) -> tuple[Completion, bool, float]:
    body = p.request_body(prompt, system)
    cp = _cache_path(p, body)
    if use_cache and cp.exists():
        try:
            d = json.loads(cp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            d = None                     # being replaced by another worker: treat as a miss
        if not isinstance(d, dict) or "raw" not in d:
            d = None                     # valid JSON that is not a cache entry: also a miss
        if d is not None:
            served = d.get("served_model", "")
            return (Completion(text=d["raw"], model=served,
                               finish_reason=d.get("finish_reason", ""), usage=d.get("usage"),
                               served_model_reported=bool(d.get("served_model_reported", served))),
                    True, 0.0)
    t0 = time.time()
    comp = p.complete(prompt, system=system)
    dt = time.time() - t0
    # The write is gated too, not just the read. `--no-cache` and `selfcheck`
    # exist precisely to measure re-run variance with the cache out of the way;
    # if they still populate it, the next cached run silently inherits a
    # self-check response and the noise floor it measured becomes unrepeatable.
    if use_cache:
        payload = json.dumps({"raw": comp.text, "served_model": comp.model,
                              "served_model_reported": comp.served_model_reported,
                              "finish_reason": comp.finish_reason, "usage": comp.usage,
                              "at": datetime.now(timezone.utc).isoformat(),
                              "latency_s": round(dt, 2)}, ensure_ascii=False)
        _atomic_write(cp, payload)
    return comp, False, dt


def _error_row(it: Item, e: BaseException, kind: str) -> dict:
    return {"id": it.id, "bench": it.bench, "task": it.task, "kind": it.kind,
            "cluster": it.cluster, "score": None, "pred": None, "gold": it.answer,
            "detail": {"error": str(e)[:300], "error_kind": kind}, "cached": False,
            "forced": False, "format_failure": False, "critical": False,
            "score_before_forcing": None, "finish_reason": "", "served_model": "",
            "served_model_reported": False, "truncated": False, "latency_s": 0.0,
            "fingerprint": it.fingerprint, "raw": "", "error": True, "error_kind": kind,
            "degenerate": False, "degeneration": None}


def run(items: list[Item], provider: Provider, *, run_id: str | None = None, workers: int = 4,
        system: str | None = None, use_cache: bool = True, label: str = "",
        forcing: str = "off", open_outside_slice: int = 0, max_consecutive_errors: int = MAX_CONSECUTIVE_ERRORS,
        early_window: int = EARLY_WINDOW, early_error_rate: float = EARLY_ERROR_RATE,
        abort_grace_s: float = ABORT_GRACE_S, run_meta: dict | None = None) -> Path:
    """Run `items` through `provider` and write results/<run_id>.json.

    ``run_meta`` carries how the items were selected (bench, tasks, limit, seed,
    shuffle_options, slice); it is written into the run document as-is."""
    run_id = run_id or datetime.now().strftime("%Y%m%d-%H%M%S")
    out = RESULTS_DIR / f"{run_id}.json"
    rows: list[dict] = []
    # kind=open items are never sent: no deterministic scorer exists for them,
    # and a judge is out of scope for this harness. They are counted, so the
    # report can say how much of the selection was not measured.
    open_items = [it for it in items if it.kind == "open"]
    items = [it for it in items if it.kind != "open"]
    open_by_task: dict[str, int] = {}
    for it in open_items:
        k = f"{it.bench}/{it.task}"
        open_by_task[k] = open_by_task.get(k, 0) + 1
    started = datetime.now(timezone.utc).isoformat()
    hits = 0

    # Identical prompts are asked once. Besides saving tokens, this is what
    # removes the same-prompt write race at the source.
    groups: dict[str, list[Item]] = {}
    for it in items:
        groups.setdefault(it.prompt, []).append(it)

    stop = threading.Event()
    provider.stop = stop

    def work(group: list[Item]) -> list[dict]:
        it0 = group[0]
        try:
            try:
                comp, cached, dt = _ask(provider, it0.prompt, system, use_cache)
                raw = comp.text
                comp2 = None
                if forcing == "all":
                    # Symmetric: every item gets the same second pass, carrying
                    # the first response so this is extraction, not a second
                    # attempt.
                    comp2, _, dt2 = _ask(provider, it0.prompt + "\n\n" + raw + FORCE_SUFFIX,
                                         system, use_cache)
                    dt += dt2
            except (ProviderError, httpx.HTTPError) as e:
                kind = getattr(e, "kind", "timeout" if isinstance(e, httpx.TimeoutException) else "provider")
                return [_error_row(it, e, kind) for it in group]

            out_rows = []
            for it in group:
                try:
                    pred_first = extract(it, raw)
                    score_first, _ = score(it, pred_first)
                    pred, forced, raw_it = pred_first, False, raw
                    if comp2 is not None:
                        forced = True
                        pred2 = extract(it, comp2.text)
                        if pred2 is not None:
                            pred = pred2
                        raw_it = raw + "\n\n--- extraction pass ---\n" + comp2.text
                    s, detail = score(it, pred)
                except Exception as e:
                    # Not a provider failure: a bug on our side. Recorded with
                    # its own kind and flagged fatal so the run stops instead
                    # of quietly excluding the item.
                    r = _error_row(it, e, "scorer")
                    r["fatal"] = True
                    out_rows.append(r)
                    continue
                # A cycle is named, not repaired: the score stands, and the
                # per-task breakdown in `compare` can then say a task's zeros
                # are loops rather than ignorance. Checked over the whole stored
                # text, first pass and extraction pass separately.
                loop = detect_loop(raw_it)
                out_rows.append({
                    "id": it.id, "bench": it.bench, "task": it.task, "kind": it.kind,
                    "cluster": it.cluster, "score": s, "pred": pred, "gold": it.answer,
                    "detail": detail, "cached": cached, "forced": forced,
                    "format_failure": bool(detail.get("format_failure")),
                    "critical": bool(detail.get("critical")),
                    **_derived(detail),
                    "near_miss": bool(detail.get("near_miss")),
                    "score_before_forcing": score_first,
                    "finish_reason": comp.finish_reason, "served_model": comp.model,
                    "served_model_reported": comp.served_model_reported,
                    "truncated": comp.finish_reason in TRUNCATED_REASONS,
                    "degenerate": loop is not None, "degeneration": loop,
                    "latency_s": round(dt, 2), "fingerprint": it.fingerprint, "raw": raw_it,
                    "usage": comp.usage})
            return out_rows
        except Exception as e:
            # Anything else — a corrupt cache entry, an OSError from the temp
            # file — is ours too. Same treatment: fatal rows, partial file,
            # non-zero exit. Never a silent "provider error".
            fatal = [_error_row(it, e, "internal") for it in group]
            for r in fatal:
                r["fatal"] = True
            return fatal

    aborted: str | None = None
    done = 0
    consecutive = 0          # consecutive *groups* (prompts) that failed
    early_checked = False
    dropped = 0
    ex = ThreadPoolExecutor(max_workers=workers)
    futs = [ex.submit(work, g) for g in groups.values()]
    pending = set(futs)

    def take(group_rows: list[dict]) -> None:
        nonlocal done, hits, aborted
        hits += bool(group_rows and group_rows[0].get("cached"))
        for r in group_rows:
            rows.append(r)
            done += 1
            if r.get("fatal") and aborted is None:
                aborted = f"internal error on {r['id']}: {r['detail']['error']}"
            # The carriage return only overwrites on a terminal. Piped into a
            # file or a CI log it emits one line per item, which buries the
            # report the command exists to print — so outside a tty it stays
            # quiet.
            if sys.stderr.isatty():
                shown = "ERR" if r.get("error") else f"{r['score']:.1f}"
                print(f"\r  {done}/{len(items)}  cache={hits}  last={r['task']} {shown}",
                      end="", file=sys.stderr)

    try:
        for f in as_completed(futs):
            pending.discard(f)
            group_rows = f.result()
            take(group_rows)
            consecutive = consecutive + 1 if any(r.get("error") for r in group_rows) else 0
            errs = sum(1 for r in rows if r.get("error"))
            if aborted is None and consecutive >= max_consecutive_errors:
                aborted = f"{consecutive} consecutive provider errors"
            elif aborted is None and not early_checked and done >= early_window:
                early_checked = True
                if errs / done > early_error_rate:
                    aborted = f"{errs}/{done} errors in the first {done} items"
            if aborted:
                # Stop: no new work, in-flight retries return at once, and
                # anything that finishes within the grace period is kept.
                stop.set()
                for g in pending:
                    g.cancel()
                running = {g for g in pending if not g.cancelled()}
                finished, still = wait(running, timeout=abort_grace_s)
                for g in finished:
                    try:
                        take(g.result())
                    except Exception:      # a worker that died on the way out
                        pass
                dropped = len(still)
                break
    finally:
        provider.stop = None
        ex.shutdown(wait=False, cancel_futures=True)
    if sys.stderr.isatty():
        print(file=sys.stderr)
    rows.sort(key=lambda r: r["id"])
    served = sorted({r["served_model"] for r in rows if r.get("served_model")})
    summary = summarize(rows, open_skipped=len(open_items), open_by_task=open_by_task)
    meta = {"bench": None, "tasks": None, "limit": None, "seed": None, "shuffle_options": False,
            "slice": None, **(run_meta or {})}
    doc = {"schema_version": RUN_SCHEMA_VERSION, "harness_version": __version__,
           "python_version": platform.python_version(),
           "run_id": run_id, "label": label, "provider": provider.name, "model": provider.model,
           **meta,
           "items_manifest_hash": manifest_hash(),
           "provider_snapshot": provider_snapshot(provider),
           "rules_of_engagement": {
               "forcing": forcing,
               "system_prompt_sha256": (hashlib.sha256(system.encode("utf-8")).hexdigest()
                                        if system else None),
                # The second pass is part of the measurement contract: a suffix
                # that spells out the required answer shape extracts more from
                # some models than one that says "【答案】: X". Two runs that
                # both say `forcing: all` are comparable only if this matches.
                "force_suffix_sha256": (hashlib.sha256(FORCE_SUFFIX.encode("utf-8")).hexdigest()[:16]
                                        if forcing == "all" else None),
                "max_tokens": getattr(provider, "max_tokens", None)},
           "served_models": served,
           "served_model_reported": any(r.get("served_model_reported") for r in rows),
           "temperature": provider.temperature,
           "scorer_version": scorer_version(), "forcing": forcing,
           "started": started, "finished": datetime.now(timezone.utc).isoformat(),
           "n": len(rows), "n_requested": len(items), "cache_hits": hits,
           "open_skipped": len(open_items), "open_skipped_by_task": open_by_task,
           "open_outside_slice": open_outside_slice,
           "aborted": bool(aborted), "abort_reason": aborted,
           "partial": bool(aborted),
           "abort": ({"reason": aborted, "in_flight_dropped": dropped,
                      "errors_by_kind": summary["errors_by_kind"]} if aborted else None),
           "summary": summary, "rows": rows}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    if aborted:
        raise RunAborted(f"run {run_id} aborted: {aborted}"
                         + (f"; {dropped} in-flight prompts dropped" if dropped else "")
                         + f"; partial results in {out}", out)
    return out


def rescore(doc: dict, items_by_id: dict[str, Item]) -> dict:
    """Re-run extract() + score() over a result file's recorded raw responses.

    `compare` refuses two runs scored by different versions of scoring.py, so
    whenever the scorer changes the committed recordings have to be brought
    forward — otherwise the CI gate declares itself "not comparable" on its
    first run. Only the derived fields move: `raw`, `finish_reason`,
    `served_model`, `latency_s`, `cached` and the error rows are untouched.
    Returns {"changed": [...ids...], "skipped": [...ids without an item or
    with a moved fingerprint...]}.
    """
    changed, skipped = [], []
    # Rows for items that are kind=open now (TCM_SE_A since v0.4) leave the
    # scored rows: they keep their recorded response under
    # `skipped_open_rows`, and are counted, not scored.
    moved = [r for r in doc["rows"] if getattr(items_by_id.get(r["id"]), "kind", None) == "open"]
    # A run made since v0.4 never has rows for open items — they were counted
    # at run time — so the recorded count is kept and only newly moved rows
    # are added to it.
    open_by_task: dict[str, int] = dict(doc.get("open_skipped_by_task") or {})
    if moved:
        moved_ids = {r["id"] for r in moved}
        doc["rows"] = [r for r in doc["rows"] if r["id"] not in moved_ids]
        doc.setdefault("skipped_open_rows", []).extend(moved)
        changed.extend(r["id"] for r in moved)
        for r in moved:
            k = f"{r['bench']}/{r['task']}"
            open_by_task[k] = open_by_task.get(k, 0) + 1
    n_open = sum(open_by_task.values())
    doc["open_skipped"] = n_open
    doc["open_skipped_by_task"] = open_by_task
    for r in doc["rows"]:
        if r.get("error"):
            continue
        it = items_by_id.get(r["id"])
        if it is None or (r.get("fingerprint") and r["fingerprint"] != it.fingerprint):
            skipped.append(r["id"])
            continue
        raw = r.get("raw") or ""
        first, sep, second = raw.partition("\n\n--- extraction pass ---\n")
        pred_first = extract(it, first)
        score_first, _ = score(it, pred_first)
        pred = pred_first
        if sep:
            pred2 = extract(it, second)
            if pred2 is not None:
                pred = pred2
        s, detail = score(it, pred)
        before = (r.get("score"), r.get("pred"), r.get("critical"))
        r.update({"score": s, "pred": pred, "detail": detail,
                  "format_failure": bool(detail.get("format_failure")),
                  "critical": bool(detail.get("critical")),
                  **_derived(detail),
                  "near_miss": bool(detail.get("near_miss")),
                  "score_before_forcing": score_first,
                  "truncated": r.get("finish_reason") in TRUNCATED_REASONS,
                  "gold": it.answer, "cluster": it.cluster})
        if before != (s, pred, bool(detail.get("critical"))):
            changed.append(r["id"])
    doc["summary"] = summarize(doc["rows"], open_skipped=n_open, open_by_task=open_by_task)
    doc["rescored_from_scorer"] = doc.get("scorer_version")
    doc["scorer_version"] = scorer_version()
    doc["rescored_at"] = datetime.now(timezone.utc).isoformat()
    return {"changed": changed, "skipped": skipped}


def _derived(detail: dict) -> dict:
    """Row fields the summary counts: which kind of critical error, whether a
    synonym changed the verdict, how many safety warnings there were."""
    kinds = detail.get("critical_kind")
    if kinds is None:
        kinds = ["polarity"] if detail.get("critical") else []
    return {"critical_kind": list(kinds),
            "synonym_changed": bool(detail.get("synonym_changed")),
            "synonym_c_grade": bool(detail.get("synonym_changed") and detail.get("synonym_c_grade")),
            "safety_warnings": len(detail.get("safety_warnings") or []),
            # Only prescription (`kind=set`) items carry these; None everywhere
            # else, so a mean over them cannot silently include a blank as zero.
            "task2_official": detail.get("task2_official"),
            "task2_normalised": detail.get("task2_normalised")}


def summarize(rows: list[dict], open_skipped: int = 0, open_by_task: dict | None = None) -> dict:
    """Errors (provider failures) are counted separately and excluded from every mean."""
    ok = [r for r in rows if not r.get("error")]
    by: dict[str, list[float]] = {}
    for r in ok:
        by.setdefault(f"{r['bench']}/{r['task']}", []).append(r["score"])
    per_task = {k: {"n": len(v), "score": round(sum(v) / len(v), 4)} for k, v in sorted(by.items())}
    allv = [r["score"] for r in ok]
    before = [r["score_before_forcing"] for r in ok if r.get("score_before_forcing") is not None]
    errors_by_kind: dict[str, int] = {}
    errors_by_task: dict[str, int] = {}
    for r in rows:
        if r.get("error"):
            k = r.get("error_kind") or "provider"
            errors_by_kind[k] = errors_by_kind.get(k, 0) + 1
            t = f"{r['bench']}/{r['task']}"
            errors_by_task[t] = errors_by_task.get(t, 0) + 1
    fills = [r for r in ok if r.get("kind") == "fill"]
    # Prescription items carry the benchmark's own task2_score beside ours.
    # Averaged per task and kept out of `overall`: it is a second ruler, not a
    # second vote on the same question.
    t2: dict[str, list[dict]] = {}
    for r in ok:
        if r.get("task2_official") is None and r.get("task2_normalised") is None:
            continue
        t2.setdefault(f"{r['bench']}/{r['task']}", []).append(r)

    def _avg(key: str, rs: list[dict]) -> float | None:
        vals = [r[key] for r in rs if r.get(key) is not None]
        return round(sum(vals) / len(vals), 4) if vals else None

    task2 = {k: {"n": len(v), "official": _avg("task2_official", v),
                 "normalised": _avg("task2_normalised", v)}
             for k, v in sorted(t2.items())}
    return {"overall": round(sum(allv) / len(allv), 4) if allv else 0.0,
            "n": len(allv), "errors": len(rows) - len(ok),
            "errors_by_kind": errors_by_kind, "errors_by_task": errors_by_task,
            "no_answer": sum(1 for r in ok if r["pred"] is None),
            # Separating these two answers the question every reader of a TCM
            # leaderboard actually has: is this model short on knowledge, or
            # just bad at following the answer format?
            "format_failure_rate": round(sum(1 for r in ok if r.get("format_failure")) / len(ok), 4) if ok else 0.0,
            "critical_error_rate": round(sum(1 for r in ok if r.get("critical")) / len(ok), 4) if ok else 0.0,
            # The two kinds of critical error, counted apart: a reversed axis
            # (cold/heat ...) and a contraindicated prescription (十八反, 妊娠禁用,
            # toxic dose ...). One item can be both; the any-kind rate is above.
            "critical_polarity_rate": _rate(ok, lambda r: "polarity" in _kinds(r)),
            "critical_contraindication_rate": _rate(ok, lambda r: "contraindication" in _kinds(r)),
            "safety_warning_items": sum(1 for r in ok if r.get("safety_warnings")),
            # Verdicts the synonym tables changed, and how many of those rested
            # on at least one C-grade (experience-only) group.
            "synonym_changed": sum(1 for r in ok if r.get("synonym_changed")),
            "synonym_changed_c_grade": sum(1 for r in ok if r.get("synonym_c_grade")),
            "open_skipped": open_skipped,
            "open_skipped_by_task": dict(sorted((open_by_task or {}).items())),
            # A response cut off by max_tokens is a configuration effect, not a
            # knowledge effect. Shrinking max_tokens used to show up as the model
            # "getting dumber"; now it shows up here.
            "truncated_rate": round(sum(1 for r in ok if r.get("truncated")) / len(ok), 4) if ok else 0.0,
            # A cycle is a generation failure no budget fixes; a truncation
            # that is not a cycle is a budget effect. Counted apart, by task,
            # because a task whose zeros are mostly cycles is not "the model
            # does not know the formula" — it is "the model cannot stop".
            "loop_rate": _rate(ok, is_answer_loop),
            "loop_by_task": dict(sorted(Counter(
                f"{r['bench']}/{r['task']}" for r in ok if is_answer_loop(r)).items())),
            "loop_extraction_pass": sum(1 for r in ok if row_loop(r) and not is_answer_loop(r)),
            "near_miss_rate": round(sum(1 for r in fills if r.get("near_miss")) / len(fills), 4) if fills else 0.0,
            "forced": sum(1 for r in ok if r.get("forced")),
            "overall_before_forcing": round(sum(before) / len(before), 4) if before else None,
            "task2": task2,
            "per_task": per_task}


def _kinds(r: dict) -> list[str]:
    k = r.get("critical_kind")
    if k is None:                       # a row written before v0.4
        return ["polarity"] if r.get("critical") else []
    return k


def _rate(rows: list[dict], pred) -> float:
    return round(sum(1 for r in rows if pred(r)) / len(rows), 4) if rows else 0.0
