# -*- coding: utf-8 -*-
"""SPEC.md cannot drift from the code it specifies."""
from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import tcm_eval
from tcm_eval import report
from tcm_eval.stats import paired_n_for_noninferiority, pass_probability_if_equal

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "SPEC.md"
HARNESS = Path(tcm_eval.__path__[0]).parent


def _tool():
    spec = importlib.util.spec_from_file_location("spec_tables", ROOT / "tools" / "spec_tables.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_generated_tables_are_current():
    text = SPEC.read_text(encoding="utf-8")
    assert _tool().render(text) == text, "run: python tools/spec_tables.py"


def test_calculator_examples_match_the_functions():
    text = SPEC.read_text(encoding="utf-8")
    assert f"# → {paired_n_for_noninferiority(0.03, 0.20)}" in text
    assert f"P(PASS | equal) {pass_probability_if_equal(0.03, 0.20, 600):.0%}" in text


def test_every_reason_code_the_code_emits_is_specified():
    src = (HARNESS / "tcm_eval" / "report.py").read_text(encoding="utf-8")
    emitted = set(re.findall(r'reasons\.append\("([a-z_]+)"\)', src))
    assert emitted, "report.py no longer appends reason codes the way this test expects"
    text = SPEC.read_text(encoding="utf-8")
    for code in emitted:
        assert f"`{code}`" in text, code


def test_interval_causes_match_the_schema_enum():
    schema = json.loads((ROOT / "tcm_eval" / "schemas" / "verdict-1.0.json").read_text(encoding="utf-8"))
    enum = {c for c in schema["properties"]["interval_cause"]["enum"] if c}
    section = SPEC.read_text(encoding="utf-8").split("## 3.", 1)[1].split("## 4.", 1)[0]
    documented = set(re.findall(r"^\| `([a-z_]+)` \| (?:PASS|FAIL|INCONCLUSIVE) \|", section, re.M))
    assert documented == enum


def test_exit_codes_match_the_cli():
    from tcm_eval import cli
    assert cli.EXIT == {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2} and cli.EXIT_ERROR == 3


def test_defaults_quoted_in_the_spec_match_the_code():
    text = SPEC.read_text(encoding="utf-8")
    assert f"default {report.MAX_ERROR_RATE}" in text
    assert f"Default {report.DEFAULT_DELTA} is a starting point" in text
    assert f"q = {report.FDR_Q}" in text
