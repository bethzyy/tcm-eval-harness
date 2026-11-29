# -*- coding: utf-8 -*-
"""The prescription column on two rulers: the report half of the check."""
from __future__ import annotations

from tcm_eval import report

def test_pr_two_rulers_are_printed_and_the_gap_is_named_as_spelling():
    """处方分有两个尺子时，报告要说清差在哪，而不是让读者以为是两种能力。

    MTCMB 的 task2 数的是原始药材字符串（「炒白术」不等于「白术」），我们先把
    别名归一。两个数都印，差值必须被解释成拼写差异——否则读者会以为模型多会
    开一倍的方子。
    """
    md = "\n".join(report._task2_lines({"task2": {"mtcmb/TCM_PR": {
        "n": 25, "official": 0.312, "normalised": 0.226}}}))
    assert "two rulers" in md
    assert "0.312" in md and "0.226" in md
    assert "+0.086" in md
    assert "spelling, not prescribing" in md


def test_no_prescriptions_means_no_line():
    assert report._task2_lines({}) == []
    assert report._task2_lines({"task2": {"mtcmb/TCM_PR": {
        "n": 2, "official": None, "normalised": None}}}) == []
