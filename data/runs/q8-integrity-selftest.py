# -*- coding: utf-8 -*-
"""Does the integrity check accept timeout 1800 (plan revision 2) and still reject 600?
Builds a run document with every required field, changes only the timeout, runs the real
check on it. Prints no score because there is none: the document is synthetic."""
import json, pathlib, subprocess, sys, tempfile

doc = {
    "run_id": "biancang-q8-500f", "n": 500, "n_requested": 500, "cache_hits": 0,
    "summary": {"errors": 0},
    "items_manifest_hash": "64de6743fb8a9a511a416eb975bbc747fa956ce085650c078b677b38ee20a9a2",
    "served_models": ["D:\\models\\BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf", "biancang-q8"],
    "scorer_version": "0e4844f137f667e3",
    "provider_snapshot": {"temperature": 0.0, "max_tokens": 512, "timeout": 1800.0, "model": "biancang-q8"},
    "rules_of_engagement": {"forcing": "all", "system_prompt_sha256": None,
                            "force_suffix_sha256": "59d1af028c0815dd", "max_tokens": 512},
    "aborted": False, "partial": False,
}
p = pathlib.Path(tempfile.gettempdir()) / "q8-integrity-selftest.json"
for timeout, expect, code in ((1800.0, "INTEGRITY OK", 0), (600.0, "INTEGRITY FAIL", 1)):
    doc["provider_snapshot"]["timeout"] = timeout
    p.write_text(json.dumps(doc), encoding="utf-8")
    r = subprocess.run([sys.executable, "tools/q8_integrity_check.py", str(p)], capture_output=True, text=True)
    lines = r.stdout.strip().splitlines()
    failed = [l for l in lines if l.startswith("FAIL")]
    print(f"timeout {timeout}: exit {r.returncode}, {lines[-1]}, failed lines: {failed}")
    assert r.returncode == code and lines[-1] == expect, "unexpected result"
p.unlink()
print("SELF-TEST OK")
