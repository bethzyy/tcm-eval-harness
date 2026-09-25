# -*- coding: utf-8 -*-
"""Rebuild the offline replay fixtures from runs that actually happened.

    python tools/build_replay.py

Reads `results/baseline.json` and `results/candidate.json` — two real runs over
200 MTCMB items — and writes `data/replay/<model>.json`, a map from prompt hash
to the response that model actually returned.

Why this exists: the quickstart in the README needs an API key, which means the
one project here whose whole point is a *verdict* was the one a stranger could
not run. Replay fixes that without faking anything. The demo scores and gates
real recorded answers; the statistics, the cluster correction and the verdict
are all computed from scratch, exactly as they are on a live run.

Two deliberate choices:

* **Error rows are not recorded.** The candidate run had seven provider
  failures. Leaving them out of the fixture means the replay provider raises on
  those items and the runner records them as error rows — which is what
  happened, and it keeps the demo honest about the fact that runs fail.
* **Keyed by prompt, not by request body.** The body recorded at run time
  carries the live endpoint's `base_url` and `max_tokens`; neither has meaning
  on replay. Prompts are deterministic (loaders read committed JSON), so the
  prompt is the stable key. See `providers.replay_key`.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tcm_eval import datasets                      # noqa: E402
from tcm_eval.providers import replay_key          # noqa: E402

# (fixture name, recorded run, the bench slice it was recorded over)
SOURCES = [
    ("glm-4.5-air", "results/baseline.json", ("mtcmb", 200)),
    ("glm-4.7", "results/candidate.json", ("mtcmb", 200)),
]


def build() -> int:
    out_dir = ROOT / "data" / "replay"
    out_dir.mkdir(parents=True, exist_ok=True)
    rc = 0
    for name, src, (bench, limit) in SOURCES:
        src_p = ROOT / src
        if not src_p.exists():
            print(f"skip {name}: {src} not found")
            rc = 1
            continue
        doc = json.loads(src_p.read_text(encoding="utf-8"))
        # The pinned slice (data/replay/slice.json), not a re-run of the
        # sampler: its output moved when the other MTCMB subsets arrived.
        items = {it.id: it for it in datasets.demo_slice()}
        assert len(items) == limit, f"pinned slice has {len(items)} items, expected {limit}"
        fixture, missing, errors = {}, 0, 0
        # Rows of items that became kind=open (TCM_SE_A) moved to skipped_open_rows
        # on rescore; their recordings stay in the fixture.
        for row in doc["rows"] + doc.get("skipped_open_rows", []):
            it = items.get(row["id"])
            if it is None:
                missing += 1
                continue
            if row.get("error") or not row.get("raw"):
                errors += 1          # left out on purpose — see the module docstring
                continue
            fixture[replay_key(it.prompt)] = {
                "raw": row["raw"],
                "served_model": row.get("served_model") or name,
                "finish_reason": row.get("finish_reason") or "stop",
            }
        out = out_dir / f"{name}.json"
        out.write_text(json.dumps(fixture, ensure_ascii=False, indent=0), encoding="utf-8")
        print(f"{name:14} {len(fixture):3d} recorded · {errors} error rows left out · "
              f"{missing} unmatched · {out.stat().st_size // 1024} KB → {out.relative_to(ROOT)}")
        if missing:
            print(f"  ! {missing} rows in {src} have no matching item — the slice moved; "
                  f"re-record before trusting the demo")
            rc = 1
    return rc


if __name__ == "__main__":
    raise SystemExit(build())
