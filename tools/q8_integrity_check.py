"""Integrity checks for the BianCang Q8_0 caveat run.

The plan (docs/q8-caveat-run-plan-2026-12-05.md, section 4) fixes what the run document
must look like before anyone reads a score out of it. This script checks exactly that
list and nothing else: it prints no score, so a look at the chain log cannot turn into
an early conclusion. Exit 0 only when every check passes.

    python tools/q8_integrity_check.py results/biancang-q8-500f.json [server.err.log]

Revision 3 (2026-12-07, plan revision record): the item "served model file is the Q8_0
gguf" used to test whether the file path appears in the run document's `served_models`.
That was a wrong expectation about the field. `served_models` is the set of `model` names
the server put in its completion responses (tcm_eval/runner.py, `served = sorted({...})`),
and a llama-server started with `--alias` reports the alias, never the path. The Q4_K_M
document shows both only because its 500 rows were replayed from a cache written by
several servers, some started without an alias (results/.cache/biancang: 1234 entries
naming the file, written 11-15 to 11-29; 514 naming the alias, written 11-29 to 12-05).
So the file identity is taken from where it is actually recorded: the server's own
startup line in its log. The alias check is made stricter (every row, nothing else).
"""
from __future__ import annotations

import hashlib
import json
import re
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
LOADING = re.compile(r"load_model: loading model '([^']+)'")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main(argv: list[str]) -> int:
    here = Path(__file__).resolve().parent.parent
    path = Path(argv[1]) if len(argv) > 1 else here / "results" / f"{RUN}.json"
    server_log = Path(argv[2]) if len(argv) > 2 else here / "results" / "logs" / "llama-server-biancang-q8.err.log"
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
    rows = d.get("rows") or []
    model = Path(MODEL_FILE)
    size = model.stat().st_size if model.exists() else -1
    # what the server says it loaded, from its own startup banner (one line per model load)
    loaded = LOADING.findall(server_log.read_text(encoding="utf-8", errors="replace")[:20000]) if server_log.exists() else []
    row_names = sorted({str(r.get("served_model")) for r in rows})
    all_reported = bool(rows) and all(r.get("served_model_reported") for r in rows)

    checks = [
        (f"run_id = {RUN}", d.get("run_id") == RUN),
        ("n = 500 and n_requested = 500", d.get("n") == 500 and d.get("n_requested") == 500),
        ("no error rows", s.get("errors") == 0),
        ("items manifest hash is the control's 500 items", d.get("items_manifest_hash") == ITEMS_MANIFEST),
        (f"every row names the alias {ALIAS} and nothing else (the alias of this launch alone)",
         served == [ALIAS] and len(rows) == 500 and row_names == [ALIAS] and all_reported),
        (f"the server's startup line names the Q8_0 gguf, loaded once ({server_log.name})",
         loaded == [MODEL_FILE]),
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
