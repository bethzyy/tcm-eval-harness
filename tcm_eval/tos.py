"""Terms-of-service versions for a run, read from data/tos/index.json.

`compare` marks a report INCOMPLETE unless both runs carry `tos_versions`
(report.py, SPEC §8.1). Until 2026-11-30 nothing could write that field: the
check existed, no producer did. This module is the producer.

The index maps a provider name to the document it was served under, with the
document's own update date and the sha256 of the archived copy. Only the entry
for the provider being run is copied into the run, so a glm run never carries
DeepSeek's terms and the record stays about the model that was actually called.

`load_for` returns ``None`` when the index or the provider's entry is missing —
the run must still complete, and the verdict will say `tos_versions` is absent,
which is the truthful state.
"""
from __future__ import annotations

import json
from pathlib import Path

# data/tos/ is a sibling of the package directory: <repo>/tcm_eval/tos.py
INDEX = Path(__file__).resolve().parent.parent / "data" / "tos" / "index.json"

# Fields copied verbatim. `relevant` is a one-paragraph reading, not a legal
# text; the sha256_16 points at the archived full text.
KEEP = ("document", "document_updated", "url", "file", "sha256_16")


def load_index(path: Path = INDEX) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_for(provider: str, path: Path = INDEX) -> dict | None:
    """The ToS record for `provider`, or None if the index has no entry for it."""
    p = Path(path)
    if not p.exists():
        return None
    idx = load_index(p)
    for entry in idx.get("providers", {}).values():
        serves = entry.get("serves") or []
        # An entry serves a provider when any of its "serves" strings begins
        # with the provider name ("glm-air (glm-4.5-air)" serves "glm-air").
        if any(s.split(" ")[0] == provider for s in serves):
            out = {k: entry.get(k) for k in KEEP}
            out["archived_on"] = idx.get("archived_on")
            return out
    return None
