"""Summarise every biancang comparison in results/ into one table.

Reads verdict-*.json (the gate's own output) and the run files they point to.
Nothing here recomputes a score; it only tabulates what the harness already
decided, so the table can never disagree with verdict.json.

Usage:  python tools/compare_table.py [--runs results] [--out results/compare-YYYY-MM-DD.md]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RUNS: dict[str, dict] = {}


def load_run(results: Path, run_id: str) -> dict:
    if run_id not in RUNS:
        p = results / f"{run_id}.json"
        RUNS[run_id] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return RUNS[run_id]


def overall(run: dict) -> tuple[int, float | None]:
    """(n scored, overall) straight from the run's own summary block."""
    s = run.get("summary") or {}
    n = s.get("n") or 0
    o = s.get("overall")
    return int(n), o


def fmt(x: float | None, pct: bool = True) -> str:
    if x is None:
        return "—"
    return f"{x*100:.1f}%" if pct else f"{x:.3f}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default="results")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    results = Path(a.runs)

    rows = []
    for vf in sorted(results.glob("verdict-*.json")):
        d = json.loads(vf.read_text(encoding="utf-8"))
        if d.get("schema_version") is None:
            continue
        b_id, c_id = d.get("baseline"), d.get("candidate")
        if not b_id or not c_id:
            continue
        # Every 500-item pair, plus any pair involving biancang; the older
        # 200-item three-model pairs stay out of this table.
        if "biancang" not in (b_id + c_id) and "500" not in (b_id + c_id):
            continue
        b, c = load_run(results, b_id), load_run(results, c_id)
        bn, bo = overall(b)
        cn, co = overall(c)
        rows.append(
            dict(
                file=vf.name,
                verdict=d["verdict"],
                baseline=b_id,
                candidate=c_id,
                bn=bn,
                cn=cn,
                bo=bo,
                co=co,
                delta=d.get("delta"),
                ci=d.get("ci"),
                margin=d.get("margin"),
                n_pairs=d.get("n_pairs"),
                eff_n=d.get("effective_n"),
                needed=d.get("needed_n"),
                cause=d.get("interval_cause"),
                regress=d.get("task_regressions") or [],
                complete=d.get("report_completeness"),
                missing=d.get("report_fields_missing") or [],
            )
        )

    # Also list every biancang run on its own, scored or not.
    solo = []
    for rf in sorted(results.glob("biancang*.json")):
        if rf.name.startswith("verdict-"):
            continue
        r = json.loads(rf.read_text(encoding="utf-8"))
        n, o = overall(r)
        s = r.get("summary") or {}
        solo.append(
            dict(
                run=r.get("run_id") or rf.stem,
                n=r.get("limit"),
                variant=r.get("prompt_variant") or "default",
                scored=n,
                overall=o,
                fmt_fail=s.get("format_failure_rate"),
                trunc=s.get("truncated_rate"),
            )
        )

    out = []
    out.append("# BianCang comparisons · tabulated from verdict.json only\n")
    out.append("Every number below is copied from the gate's own output; nothing is recomputed here.\n")
    out.append("## Runs\n")
    out.append("| run | limit | prompt variant | scored | overall |")
    out.append("|---|---:|---|---:|---:|")
    for r in solo:
        out.append(f"| `{r['run']}` | {r['n'] or '—'} | {r['variant']} | {r['scored']} | **{fmt(r['overall'], pct=False)}** |")
    out.append("")
    out.append("## Gate verdicts (any pair involving biancang)\n")
    out.append("| verdict | baseline → candidate | n | Δ (cand − base) | 91% CI | eff. n | needed n | cause |")
    out.append("|---|---|---:|---:|---|---:|---:|---|")
    for r in rows:
        ci = r["ci"]
        cis = f"[{ci[0]:+.3f}, {ci[1]:+.3f}]" if ci else "—"
        dl = f"{r['delta']:+.3f}" if r["delta"] is not None else "—"
        out.append(
            f"| **{r['verdict']}** | `{r['baseline']}` → `{r['candidate']}` | {r['n_pairs'] or '—'} "
            f"| {dl} | {cis} | {r['eff_n'] or 0:.0f} | {r['needed'] or '—'} | {r['cause'] or ''} |"
        )
    out.append("")
    if any(r["regress"] for r in rows):
        out.append("## Per-task regressions with evidence (strict flag was off; listed anyway)\n")
        for r in rows:
            if r["regress"]:
                out.append(f"- `{r['candidate']}` vs `{r['baseline']}`: " + ", ".join(f"`{t}`" for t in r["regress"]))
        out.append("")
    inc = [r for r in rows if r["complete"] != "COMPLETE"]
    if inc:
        out.append("## Report completeness\n")
        out.append("The gate marks its own report INCOMPLETE when these are absent; they do not change the verdict but they belong in any published claim:\n")
        for r in inc[:1]:
            for m in r["missing"]:
                out.append(f"- `{m}`")
        out.append("")

    text = "\n".join(out)
    print(text)
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"\nwritten: {a.out}")


if __name__ == "__main__":
    main()
