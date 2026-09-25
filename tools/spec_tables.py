# -*- coding: utf-8 -*-
"""Regenerate the numeric tables in SPEC.md from the harness's own functions.

    python tools/spec_tables.py            # rewrite the marked blocks in SPEC.md
    python tools/spec_tables.py --check    # exit 1 if SPEC.md is stale (CI / tests)

Every number in those tables comes from ``tcm_eval.stats``; nobody types them.
A block is delimited by ``<!-- BEGIN:<name> -->`` and ``<!-- END:<name> -->``.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARNESS = Path(os.environ.get("TCM_EVAL_HARNESS_ROOT") or ROOT).resolve()
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from tcm_eval.stats import (GATE_ALPHA, MIN_CLUSTERS_FOR_VERDICT,  # noqa: E402
                            paired_n_for_noninferiority, pass_probability_if_equal)

DELTAS = (0.01, 0.02, 0.03, 0.05)
PSIS = (0.1, 0.2, 0.3)
NS = (150, 300, 600, 1374, 3000)


def delta_table(alpha: float = 0.05, power: float = 0.80) -> str:
    head = "| δ \\ ψ (discordance) | " + " | ".join(f"ψ = {p}" for p in PSIS) + " |"
    lines = [head, "|---:|" + "---:|" * len(PSIS)]
    for d in DELTAS:
        lines.append(f"| **{d}** | " + " | ".join(f"{paired_n_for_noninferiority(d, p, alpha, power):,}"
                                               for p in PSIS) + " |")
    return "\n".join(lines)


def power_table() -> str:
    lines = ["| paired items (independent) | " + " | ".join(f"δ = {d}" for d in DELTAS) + " |",
             "|---:|" + "---:|" * len(DELTAS)]
    for n in NS:
        lines.append(f"| {n:,} | " + " | ".join(f"{pass_probability_if_equal(d, 0.20, n, GATE_ALPHA):.0%}"
                                              for d in DELTAS) + " |")
    return "\n".join(lines)


def blocks() -> dict[str, str]:
    # Tables are block-level (on their own lines); min-clusters is inline, inside a table cell.
    return {"delta-table": "\n" + delta_table() + "\n",
            "delta-table-power90": "\n" + delta_table(power=0.90) + "\n",
            "power-table": "\n" + power_table() + "\n",
            "min-clusters": str(MIN_CLUSTERS_FOR_VERDICT),
            "gate-alpha": str(GATE_ALPHA)}


def render(text: str) -> str:
    for name, body in blocks().items():
        pat = re.compile(rf"(<!-- BEGIN:{re.escape(name)} -->).*?(<!-- END:{re.escape(name)} -->)", re.S)
        if not pat.search(text):
            raise SystemExit(f"SPEC.md has no block {name}")
        text = pat.sub(lambda m: m.group(1) + body + m.group(2), text)
    return text


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--spec", default=str(ROOT / "SPEC.md"))
    a = ap.parse_args(argv)
    p = Path(a.spec)
    old = p.read_text(encoding="utf-8")
    new = render(old)
    if a.check:
        if new != old:
            print(f"{p} is stale: run python tools/spec_tables.py", file=sys.stderr)
            return 1
        return 0
    p.write_text(new, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
