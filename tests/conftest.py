import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _isolate_run_output(tmp_path, monkeypatch):
    """No test writes into the repository's results/ or .cache/.

    `tests/test_replay.py` used to run the replay pipeline with
    ``run_id="_test-replay"`` straight into ``results/``, and a parallel test
    run could delete another's file. Every test now gets its own directories;
    the two committed recordings are read, never written.
    """
    from tcm_eval import runner
    monkeypatch.setattr(runner, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(runner, "CACHE_DIR", tmp_path / "cache")
