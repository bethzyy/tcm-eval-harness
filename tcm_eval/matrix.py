"""One table for many runs — a *view*, never a verdict.

Why this exists
---------------
`run` prints one model's report. `compare` answers one question about two runs
with an interval and an exit code. Neither answers the question a review
actually asks — "how did the five models we tried line up on this bank?" — so
that table kept being rebuilt by hand, and a hand-built table is where a row
gets copied one line too far or a column slips one place — the two mistakes that
second-hand tables actually make. A command that reads the JSON directly cannot
make either.

What this deliberately does not do
----------------------------------
No intervals, no p-values, no exit code, no PASS/FAIL. Point estimates and
counts only. Nothing here may be quoted as "non-inferior" — that word belongs to
`compare`, which needs a paired sample and a declared margin. `matrix` exists so
people stop hand-typing numbers, not so they can skip the gate.

`format_failure_rate` is printed for every column because a score that hides a
format failure is exactly the confusion this harness exists to remove; a column
that is missing it says "n/a" rather than 0%.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from . import report


def load(paths: list[Path]) -> list[tuple[str, dict]]:
    """Read result files, validate the schema major, label them by run id."""
    docs: list[tuple[str, dict]] = []
    for p in paths:
        p = Path(p)
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            raise report.ReportError(f"{p}: not a readable JSON result file ({e})") from e
        if not isinstance(d, dict) or not isinstance(d.get("rows"), list):
            raise report.ReportError(f"{p}: not a run result (no `rows` list)")
        report.check_run_schema(d, p.name)
        docs.append((str(d.get("run_id") or p.stem), d))
    return docs


def _scored(d: dict) -> list[dict]:
    return [r for r in d["rows"] if not r.get("error") and r.get("score") is not None]


def _per_task(d: dict) -> dict[str, list[float]]:
    out: dict[str, list[float]] = {}
    for r in _scored(d):
        task = r.get("task")
        if task is None:
            continue
        out.setdefault(str(task), []).append(float(r["score"]))
    return out


def _mean(xs: list[float]) -> float | None:
    return sum(xs) / len(xs) if xs else None


def _fmt(x: float | None) -> str:
    return "—" if x is None else f"{x:.3f}"


def _rate(x: object) -> str:
    return "n/a" if x is None else f"{float(x) * 100:.1f}%"


def _column(label: str, d: dict) -> dict:
    s = d.get("summary") if isinstance(d.get("summary"), dict) else {}
    scored = _scored(d)
    overall = s.get("overall")
    if not isinstance(overall, (int, float)):
        overall = _mean([float(r["score"]) for r in scored])
    return {
        "label": label,
        "model": str(d.get("model") or "?"),
        "provider": str(d.get("provider") or "?"),
        "n_requested": d.get("n_requested", d.get("n")),
        "n_scored": len(scored),
        "n_error": len(d["rows"]) - len(scored),
        "overall": overall,
        "format_failure_rate": s.get("format_failure_rate"),
        "aborted": bool(d.get("aborted")),
        "tasks": _per_task(d),
        "task2": s.get("task2") or {},
    }


def _task2_block(cols: list[dict]) -> str:
    """The prescription column on the two rulers, when a run carries both.

    Kept out of the main table because it exists for one task and because it is
    a *second ruler on the same items*, not a second task. A reader who sees
    "PR 0.226" beside a paper's "PR 39.0" concludes the model is worse; the same
    items scored with the benchmark's own formula say otherwise.
    """
    keys = sorted({k for c in cols for k in c["task2"]})
    if not keys:
        return ""
    out = ["", "**prescription rulers** (same items, two formulas — not two tasks)", ""]
    for task in keys:
        # summary keys are `bench/task`; the main table's are the bare task name.
        bare = task.split("/", 1)[-1]
        head = "| " + task + " | " + " | ".join(c["label"] for c in cols) + " |"
        sep = "|---|" + "|".join("---:" for _ in cols) + "|"
        rows = [head, sep]
        for field, name in (("official", "benchmark task2 (raw herb strings)"),
                            ("normalised", "task2 after alias+synonym normalisation"),
                            ("scored", "our scored column (F1, above)")):
            cells = []
            for c in cols:
                if field == "scored":
                    vals = c["tasks"].get(bare, [])
                    cells.append(_fmt(_mean(vals)))
                else:
                    v = (c["task2"].get(task) or {}).get(field)
                    cells.append(_fmt(v))
            rows.append(f"| {name} | " + " | ".join(cells) + " |")
        out += rows + [""]
    out.append("> The scored column is what the gate uses. The task2 rows exist so a paper's PR "
               "number can be compared on its own formula instead of against a stricter one.")
    return "\n".join(out) + "\n"


def build(docs: list[tuple[str, dict]]) -> dict:
    """Aggregate N run documents into one table.

    Task order follows the first run's row order (that is the bank's own order),
    with any later-only tasks appended in the order they first appear, so a
    column that dropped a task does not reshuffle the table."""
    if not docs:
        raise report.ReportError("matrix needs at least one run")

    cols = [_column(label, d) for label, d in docs]

    order: list[str] = []
    for c in cols:
        for task in c["tasks"]:
            if task not in order:
                order.append(task)

    warnings: list[str] = []
    for c in cols:
        if c["aborted"]:
            warnings.append(f"`{c['label']}` is an aborted run — its numbers are partial")
        missing = [t for t in order if t not in c["tasks"]]
        if missing:
            warnings.append(f"`{c['label']}` has no scored rows for: {', '.join(missing)}")
        if c["n_error"]:
            warnings.append(f"`{c['label']}` has {c['n_error']} error row(s), excluded from every mean")

    rows: list[dict] = []
    for task in order:
        rows.append({
            "task": task,
            "values": [_mean(c["tasks"].get(task, [])) for c in cols],
            "counts": [len(c["tasks"].get(task, [])) for c in cols],
        })

    head = "| task | " + " | ".join(c["label"] for c in cols) + " |"
    sep = "|---|" + "|".join("---:" for _ in cols) + "|"
    lines = [head, sep]
    for r in rows:
        lines.append(f"| {r['task']} | " + " | ".join(_fmt(v) for v in r["values"]) + " |")
    lines.append("| **overall** | " + " | ".join(_fmt(c["overall"]) for c in cols) + " |")
    lines.append("| scored items | " + " | ".join(str(c["n_scored"]) for c in cols) + " |")
    lines.append("| format failure | "
                 + " | ".join(_rate(c["format_failure_rate"]) for c in cols) + " |")

    legend = [f"- `{c['label']}` — {c['model']} ({c['provider']}), "
              f"{c['n_scored']}/{c['n_requested']} scored" for c in cols]

    md = "\n".join([
        f"### {len(cols)} run(s) · {len(order)} task(s)",
        "",
        *lines,
        "",
        "**overall** is the mean over every scored item, so it mixes metrics that are not on "
        "the same scale. Rank on it if you like; quote the per-task columns.",
        "",
        "columns:",
        *legend,
        *(["", "warnings:", *[f"- {w}" for w in warnings]] if warnings else []),
        "",
    ])
    md += _task2_block(cols)

    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["task"] + [c["label"] for c in cols])
    for r in rows:
        w.writerow([r["task"]] + ["" if v is None else f"{v:.4f}" for v in r["values"]])
    w.writerow(["overall"] + ["" if c["overall"] is None else f"{c['overall']:.4f}" for c in cols])
    w.writerow(["scored_items"] + [c["n_scored"] for c in cols])

    return {"columns": cols, "tasks": rows, "markdown": md,
            "warnings": warnings, "csv": buf.getvalue()}
