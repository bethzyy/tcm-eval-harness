# -*- coding: utf-8 -*-
"""Independent verification of the assembled Q8_0 file (2026-12-05 23:35).
Does not trust download-biancang-q8.log: hashes the file itself and re-reads the upstream
LFS record now. Prints one JSON object; exit 0 only when size and sha256 both match."""
import hashlib, json, sys, time
import httpx

REPO = "mradermacher/BianCang-Qwen2.5-7B-Instruct-GGUF"
FILE = "BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf"
LOCAL = r"D:\models\BianCang-Qwen2.5-7B-Instruct.Q8_0.gguf"
PROXY = "http://127.0.0.1:7897"

t0 = time.time()
h = hashlib.sha256()
size = 0
with open(LOCAL, "rb") as fh:
    while True:
        b = fh.read(1 << 24)
        if not b:
            break
        size += len(b)
        h.update(b)
local = {"size": size, "sha256": h.hexdigest(), "hash_seconds": round(time.time() - t0, 1)}

up = None
tried = []
for host, proxy in (("hf-mirror.com", None), ("huggingface.co", PROXY)):
    # the listing endpoint; a single-file tree URL answers 404 for this repo (2026-12-05)
    url = f"https://{host}/api/models/{REPO}/tree/main"
    try:
        r = httpx.get(url, timeout=30, trust_env=False, proxy=proxy)
        tried.append(f"{host}: HTTP {r.status_code}")
        if r.status_code == 200:
            j = next(x for x in r.json() if x.get("path") == FILE)
            up = {"host": host, "path": j.get("path"), "size": j.get("size"), "lfs_oid": (j.get("lfs") or {}).get("oid"),
                  "lfs_size": (j.get("lfs") or {}).get("size"), "read_at": time.strftime("%Y-%m-%d %H:%M")}
            break
    except Exception as e:
        tried.append(f"{host}: {type(e).__name__}")
rev = None
for host, proxy in (("hf-mirror.com", None), ("huggingface.co", PROXY)):
    try:
        r = httpx.get(f"https://{host}/api/models/{REPO}/revision/main", timeout=30, trust_env=False, proxy=proxy)
        if r.status_code == 200:
            rev = {"host": host, "sha": r.json().get("sha"), "lastModified": r.json().get("lastModified")}
            break
    except Exception as e:
        tried.append(f"rev {host}: {type(e).__name__}")

ok = bool(up) and size == up["lfs_size"] == up["size"] and local["sha256"] == up["lfs_oid"]
print(json.dumps({"local": local, "upstream": up, "revision": rev, "tried": tried, "MATCH": ok}, ensure_ascii=False, indent=1))
sys.exit(0 if ok else 1)
