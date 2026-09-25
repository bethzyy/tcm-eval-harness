# -*- coding: utf-8 -*-
"""The installed wheel works on its own: build → non-editable install → demo.

    pytest -m wheel tests/test_wheel.py        # ~1–2 min, offline

v0.4's wheel held 17 files and no data/, so `tcm-eval demo` from an installed
package exited 3 with FileNotFoundError on .../site-packages/data/replay/
slice.json. This test builds the wheel from a copy of the source tree (so the
checkout gets no build/ or egg-info), installs it into a fresh venv without
-e, and runs the offline demo from an empty directory: it must reach the same
verdict, with the same headline, as the demo run from the checkout, and it must
not write anything into the directory it was started from.

Offline: `pip wheel --no-build-isolation --no-index` uses the setuptools that
is already installed, and the venv sees the runtime dependencies (httpx,
pyyaml) through --system-site-packages.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.wheel


def _env(**extra: str) -> dict:
    env = {k: v for k, v in os.environ.items()
           if k not in ("PYTHONPATH", "TCM_EVAL_HOME", "TCM_EVAL_PROVIDERS")}
    env.update({"PYTHONIOENCODING": "utf-8", "ZHIPU_API_KEY": "", "DASHSCOPE_API_KEY": "",
                "ANTHROPIC_API_KEY": ""})
    env.update(extra)
    return env


def _headline(stdout: str) -> str:
    return next(ln for ln in stdout.splitlines() if ln.startswith("**Verdict:"))


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("wheel")
    src = tmp / "src"
    src.mkdir()
    for name in ("pyproject.toml", "README.md", "LICENSE"):
        shutil.copy2(ROOT / name, src / name)
    shutil.copytree(ROOT / "tcm_eval", src / "tcm_eval",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    shutil.copytree(ROOT / "data", src / "data")
    dist = tmp / "dist"
    r = subprocess.run([sys.executable, "-m", "pip", "wheel", str(src), "--no-deps",
                        "--no-build-isolation", "--no-index", "-q", "-w", str(dist)],
                       capture_output=True, text=True, env=_env())
    assert r.returncode == 0, r.stderr[-2000:]
    wheels = list(dist.glob("*.whl"))
    assert len(wheels) == 1, wheels
    venv_dir = tmp / "venv"
    venv.EnvBuilder(with_pip=True, system_site_packages=True).create(venv_dir)
    py = venv_dir / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    r = subprocess.run([str(py), "-m", "pip", "install", "--no-deps", "--no-index", "-q",
                        str(wheels[0])], capture_output=True, text=True, env=_env())
    assert r.returncode == 0, r.stderr[-2000:]
    empty = tmp / "empty"
    empty.mkdir()
    return {"wheel": wheels[0], "python": py, "empty": empty, "home": tmp / "home"}


def test_the_wheel_ships_the_data_and_not_the_tcmbench_demo(installed):
    names = zipfile.ZipFile(installed["wheel"]).namelist()
    for need in ("tcm_eval/data/replay/slice.json", "tcm_eval/data/replay/glm-4.5-air.json",
                 "tcm_eval/data/replay/glm-4.7.json", "tcm_eval/data/manifest.json",
                 "tcm_eval/data/tcm_best4sdt/TCM-BEST4SDT.json", "tcm_eval/data/tcm_best4sdt/LICENSE",
                 "tcm_eval/data/mtcmb/LICENSE.txt", "tcm_eval/data/safety/shibafan.json",
                 "tcm_eval/data/synonyms/syndromes.json", "tcm_eval/data/ATTRIBUTION.md",
                 "tcm_eval/schemas/verdict-1.0.json", "tcm_eval/schemas/run-1.0.json"):
        assert need in names, need
    assert len([n for n in names if n.startswith("tcm_eval/data/mtcmb/") and n.endswith(".jsonl")]) == 12
    assert not [n for n in names if "tcmbench" in n], "TCMBench demo must stay out of the wheel"


def test_the_installed_package_is_the_one_under_test(installed):
    r = subprocess.run([str(installed["python"]), "-c",
                        "import tcm_eval, tcm_eval.paths as p; print(tcm_eval.__file__); "
                        "print(p.in_source_checkout()); print(p.data_dir())"],
                       cwd=installed["empty"], capture_output=True, text=True, env=_env())
    assert r.returncode == 0, r.stderr
    file_, checkout, data = r.stdout.splitlines()
    assert "site-packages" in file_ and str(ROOT) not in file_
    assert checkout == "False"
    assert Path(data).name == "data" and "site-packages" in data


def test_demo_from_the_wheel_matches_the_checkout(installed):
    wheel_run = subprocess.run([str(installed["python"]), "-m", "tcm_eval", "demo"],
                               cwd=installed["empty"], capture_output=True, text=True,
                               encoding="utf-8", env=_env(), timeout=900)
    assert wheel_run.returncode != 3, wheel_run.stderr[-3000:]
    repo_run = subprocess.run([sys.executable, "-m", "tcm_eval", "demo"], cwd=ROOT,
                              capture_output=True, text=True, encoding="utf-8", env=_env(),
                              timeout=900)
    assert repo_run.returncode != 3, repo_run.stderr[-3000:]
    assert wheel_run.returncode == repo_run.returncode
    assert _headline(wheel_run.stdout) == _headline(repo_run.stdout)
    # A demo writes into a temp directory, never into the user's cwd.
    assert list(installed["empty"].iterdir()) == []


def test_installed_list_and_writable_paths(installed):
    r = subprocess.run([str(installed["python"]), "-m", "tcm_eval", "list"],
                       cwd=installed["empty"], capture_output=True, text=True, encoding="utf-8",
                       env=_env())
    assert r.returncode == 0, r.stderr
    assert "tcmbench-demo: not installed" in r.stdout
    assert "mtcmb:" in r.stdout and "tcm_best4sdt:" in r.stdout
    home = installed["home"]
    r = subprocess.run([str(installed["python"]), "-c",
                        "from tcm_eval import runner; print(runner.RESULTS_DIR); print(runner.CACHE_DIR)"],
                       cwd=installed["empty"], capture_output=True, text=True,
                       env=_env(TCM_EVAL_HOME=str(home)))
    assert r.returncode == 0, r.stderr
    res, cache = r.stdout.splitlines()
    assert Path(res) == home / "results" and Path(cache) == home / "cache"
    r = subprocess.run([str(installed["python"]), "-c",
                        "from tcm_eval import runner; print(runner.RESULTS_DIR); print(runner.CACHE_DIR)"],
                       cwd=installed["empty"], capture_output=True, text=True, env=_env())
    res, cache = r.stdout.splitlines()
    assert Path(res) == installed["empty"] / "results"
    assert "site-packages" not in cache
