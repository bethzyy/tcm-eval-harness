"""Integrity checks for the BianCang Q8_0 caveat run.

The plan (docs/q8-caveat-run-plan-2026-12-05.md, section 4) fixes what the run document
must look like before anyone reads a score out of it. This script checks exactly that
list and nothing else: it prints no score, so a look at the chain log cannot turn into
an early conclusion. Exit 0 only when every check passes.

    python tools/q8_integrity_check.py results/biancang-q8-500f.json
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

RUN = "biancang-q8-500f"
MODEL_FILE = "D:\\models\\BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf"
ALIAS = "biancang-q8"
SIZE = 8098525504
SHA256 = "b8c7fb4098ea64dfc3ed4c37af69a2a681863efa49d755098dabdcd432f4baae"
ITEMS_MANIFEST = "64de6743fb8a9a511a416eb975bbc747fa956ce085650c078b677b38ee20a9a2"
SCORER = "0e4844f137f667e3"
FORCE_SUFFIX = "59d1af028c0815dd"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str]) -> int:
    here = Path(__file__).resolve().parent.parent
    path = Path(argv[1]) if len(argv) > 1 else here / "results" / f"{RUN}.json"
    if not path.exists():
        print(f"FAIL  run document exists ({path})")
        print("INTEGRITY FAIL")
        return 1
    d = json.loads(path.read_text(encoding="utf-8"))
    s = d.get("summary") or {}
    ps = d.get("provider_snapshot") or {}
    roe = d.get("rules_of_engagement") or {}
    served = d.get("served_models") or []
    if isinstance(served, str):
        served = [served]
    model = Path(MODEL_FILE)
    size = model.stat().st_size if model.exists() else -1

    checks = [
        (f"run_id = {RUN}", d.get("run_id") == RUN),
        ("n = 500 and n_requested = 500", d.get("n") == 500 and d.get("n_requested") == 500),
        ("no error rows", s.get("errors") == 0),
        ("items manifest hash is the control's 500 items", d.get("items_manifest_hash") == ITEMS_MANIFEST),
        ("served model file is the Q8_0 gguf", MODEL_FILE in served),
        ("served alias is biancang-q8", ALIAS in served),
        ("cache hits = 0 (a clean pass, nothing replayed)", d.get("cache_hits") == 0),
        (f"scorer version = {SCORER}", d.get("scorer_version") == SCORER),
        # timeout: 600 in the plan's v1, 1800 since revision 2 (2026-12-05 23:50). The first
        # attempt was stopped before any answer was read: at Q8 speed a full-length answer
        # needs about 670 s, so 600 would have turned it into a provider error by the clock.
        ("provider settings: temperature 0.0, max_tokens 512, timeout 1800 (plan revision 2)",
         ps.get("temperature") == 0.0 and ps.get("max_tokens") == 512 and ps.get("timeout") == 1800.0
         and ps.get("model") == ALIAS),
        ("rules of engagement: forcing all, no system prompt, same force suffix",
         roe.get("forcing") == "all" and roe.get("system_prompt_sha256") is None
         and roe.get("force_suffix_sha256") == FORCE_SUFFIX and roe.get("max_tokens") == 512),
        ("not aborted, not partial", not d.get("aborted") and not d.get("partial")),
        ("model file size = upstream record", size == SIZE),
        ("model file sha256 = upstream LFS oid", size == SIZE and _sha256(model) == SHA256),
    ]
    ok = all(passed for _, passed in checks)
    for name, passed in checks:
        print(("PASS  " if passed else "FAIL  ") + name)
    print("INTEGRITY " + ("OK" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
