"""Backfill `tos_versions` into run JSONs written before the field existed.

Only the field is added; every other byte of the file is re-serialised with
the same indent the runner uses (indent=1, ensure_ascii=False). Backfills are
a one-off: after 2026-11-30 `run` writes the field itself.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tcm_eval import tos  # noqa: E402

RUNS = {
    "glm-air-500": "glm-air",
    "deepseek-500": "deepseek",
    "biancang-500f": "biancang",
    "biancang-500": "biancang",
}

for run, prov in RUNS.items():
    p = Path(__file__).resolve().parent.parent / "results" / f"{run}.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    if d.get("tos_versions"):
        print(f"{run:15s} already has tos_versions, skipped")
        continue
    rec = tos.load_for(prov)
    assert rec, f"no ToS entry for {prov}"
    d["tos_versions"] = rec
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{run:15s} + tos_versions = {rec['document']} ({rec['document_updated']})")
