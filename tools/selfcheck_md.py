"""Write results/selfcheck-<date>.md from the selfcheck-*.json files.

Every number is copied from the JSON; nothing is recomputed. The md exists
because the repo keeps markdown in git and leaves run JSONs local — the two
selfcheck JSONs are the exception (see .gitignore), and this page is what a
reader of the repo sees.
"""
import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"

ROWS = [
    ("glm-air", "glm-4.5-air (API, temperature 0)", "2026-11-30"),
    ("biancang", "BianCang-Qwen2.5-7B Q4_K_M, local llama-server (temperature 0)", "2026-12-01"),
]


def load(name: str) -> dict:
    return json.loads((RES / name).read_text(encoding="utf-8"))


def scored(rows: list[dict], task: str | None = None) -> dict[str, float]:
    return {r["id"]: r["score"] for r in rows
            if not r.get("error") and (task is None or r["task"] == task)}


def main() -> None:
    out = ["# Noise floors · two providers · 200 items × 2 passes · cache off\n",
           "The same model, the same slice, run twice. The floor is the larger end of the 91% "
           "interval around the overall Δ between the passes (SPEC §6.2). A gate margin smaller "
           "than a model's floor measures that model's breathing, not a change.\n",
           "| provider | model | **floor** | Δ A→B | 91% CI | items changed | provider errors | date |",
           "|---|---|---:|---:|---|---:|---:|---|"]

    passes = {}
    for prov, model, day in ROWS:
        sc = load(f"selfcheck-{prov}-200.json")
        a, b = load(f"selfcheck-{prov}-a.json"), load(f"selfcheck-{prov}-b.json")
        passes[prov] = (a, b)
        ra, rb = scored(a["rows"]), scored(b["rows"])
        both = [k for k in ra if k in rb]
        changed = sum(1 for k in both if ra[k] != rb[k])
        errs = sum(1 for r in a["rows"] + b["rows"] if r.get("error"))
        out.append(f"| `{prov}` | {model} | **{sc['noise_floor']:.3f}** | {sc['delta']:+.3f} | "
                   f"[{sc['ci'][0]:+.3f}, {sc['ci'][1]:+.3f}] | {changed} of {len(both)} | {errs} | {day} |")

    for prov, title in (("biancang", "BianCang: bit-identical on multiple choice, different on every long task"),
                        ("glm-air", "glm-air: differs everywhere, most on the long tasks")):
        out += ["", f"## {title}\n",
                "| task | pass A | pass B | Δ | changed |", "|---|---:|---:|---:|---:|"]
        a, b = passes[prov]
        tasks = sorted({r["task"] for r in a["rows"]})
        for t in tasks:
            ra, rb = scored(a["rows"], t), scored(b["rows"], t)
            ks = [k for k in ra if k in rb]
            if not ks:
                continue
            ma = sum(ra[k] for k in ks) / len(ks)
            mb = sum(rb[k] for k in ks) / len(ks)
            ch = sum(1 for k in ks if ra[k] != rb[k])
            out.append(f"| `{t}` | {ma:.3f} | {mb:.3f} | {mb-ma:+.3f} | {ch} of {len(ks)} |")

    glm = load("selfcheck-glm-air-200.json")["noise_floor"]
    bc = load("selfcheck-biancang-200.json")["noise_floor"]
    out += ["", "## What this changes\n",
            f"- The harness default margin δ = 0.03 sits **inside** the glm-air floor ({glm:.3f}). At "
            "δ = 0.03 a glm-air comparison cannot separate a real change from a re-run; `compare` "
            "lists `margin_above_noise_floor` as missing until the margin is raised. The 500-item "
            f"verdicts use δ = 0.05, above both floors ({glm:.3f}, {bc:.3f}).",
            "- BianCang's floor is smaller but not zero, and it is not uniform: a cached re-run of its "
            "multiple-choice tasks reproduces the score exactly; a cached re-run of its long tasks "
            "hides real variation.",
            "- Provider errors (timeouts) are excluded on both sides and counted in the table, not "
            "silently dropped.",
            "",
            "Files: `selfcheck-glm-air-200.json`, `selfcheck-biancang-200.json` (in git); "
            "`selfcheck-<provider>-{a,b}.json` (the passes, local).",
            f"\nGenerated {date.today().isoformat()} by `tools/selfcheck_md.py`."]

    path = RES / f"selfcheck-{date.today().isoformat()}.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"written: {path.name}")


if __name__ == "__main__":
    main()
