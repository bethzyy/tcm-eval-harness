# -*- coding: utf-8 -*-
"""Where the harness reads its data and writes its output.

Two layouts have to work, and v0.4 only handled the first:

* **source checkout** — ``tcm_eval/`` next to ``data/``, ``providers.yaml``,
  ``results/`` and ``.cache/`` at the repository root (``pip install -e .`` is
  the same thing).
* **installed wheel** — the bank data ships inside the package as
  ``tcm_eval/data/`` (pyproject maps the repository's ``data/`` there), and the
  package directory is read-only as far as we are concerned.

Read-only data is located with ``importlib.resources`` so it follows the
package wherever it is installed. Writable paths never point into
site-packages:

    TCM_EVAL_HOME set         results/ and cache/ under it
    source checkout           <repo>/results and <repo>/.cache (unchanged)
    installed                 ./results (the current directory) and the user
                              cache directory (…/tcm-eval)

``TCM_EVAL_PROVIDERS`` points at a providers.yaml; otherwise ``./providers.yaml``,
then the checkout's, then the two offline replay providers built into the
package (enough for ``tcm-eval demo``).
"""
from __future__ import annotations

import os
import sys
from importlib import resources
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
#: The directory above the package: the repository root in a checkout,
#: site-packages when installed.
SRC_ROOT = PKG_DIR.parent


def in_source_checkout() -> bool:
    """True when running from the repository (or an editable install of it)."""
    return (SRC_ROOT / "pyproject.toml").is_file() and (SRC_ROOT / "data").is_dir()


def _packaged_data() -> Path | None:
    try:
        p = resources.files("tcm_eval") / "data"
    except (ModuleNotFoundError, TypeError):  # pragma: no cover - broken install
        return None
    # A wheel is installed unpacked, so the Traversable is a real directory.
    # Loaders need a Path (glob, rglob); a zipped import is not supported.
    path = Path(str(p))
    return path if path.is_dir() else None


def data_dir() -> Path:
    """Bank data, safety and synonym tables, replay fixtures, manifest."""
    if in_source_checkout():
        return SRC_ROOT / "data"
    packaged = _packaged_data()
    if packaged is not None:
        return packaged
    return SRC_ROOT / "data"          # let the caller's FileNotFoundError say where it looked


def _home() -> Path | None:
    h = os.environ.get("TCM_EVAL_HOME", "").strip()
    return Path(h).expanduser() if h else None


def _user_cache_root() -> Path:
    """The platform's per-user cache directory, without depending on platformdirs."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "tcm-eval" / "Cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "tcm-eval"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "tcm-eval"


def results_dir() -> Path:
    home = _home()
    if home is not None:
        return home / "results"
    if in_source_checkout():
        return SRC_ROOT / "results"
    return Path.cwd() / "results"


def cache_dir() -> Path:
    home = _home()
    if home is not None:
        return home / "cache"
    if in_source_checkout():
        return SRC_ROOT / ".cache"
    return _user_cache_root()


def providers_file() -> Path | None:
    """The providers.yaml in force, or None (built-in replay providers only)."""
    env = os.environ.get("TCM_EVAL_PROVIDERS", "").strip()
    if env:
        return Path(env).expanduser()
    for cand in (Path.cwd() / "providers.yaml", SRC_ROOT / "providers.yaml"):
        if cand.is_file():
            return cand
    return None


def resolve_data_path(rel: str) -> Path:
    """A path from providers.yaml such as ``data/replay/glm-4.7.json``.

    ``data/…`` is resolved against `data_dir()` so the same entry works in a
    checkout and in a wheel; anything else is relative to the providers file's
    directory (or absolute)."""
    p = Path(rel)
    if p.is_absolute():
        return p
    parts = p.parts
    if parts and parts[0] == "data":
        return data_dir().joinpath(*parts[1:])
    pf = providers_file()
    return (pf.parent if pf else Path.cwd()) / p
