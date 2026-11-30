"""`tos_versions` must be producible; `compare` has required it since SPEC §8.1
but nothing wrote it until 2026-11-30."""
from __future__ import annotations

import json

import pytest

from tcm_eval import tos


@pytest.fixture
def index(tmp_path):
    idx = {
        "archived_on": "2026-11-30",
        "providers": {
            "zhipu-bigmodel": {
                "serves": ["glm-air (glm-4.5-air)", "glm (glm-4.7)"],
                "document": "大模型开放平台用户服务协议",
                "document_updated": "2026-11-27",
                "url": "https://docs.bigmodel.cn/cn/terms/user-agreement",
                "file": "zhipu.txt",
                "sha256_16": "AAAAAAAAAAAAAAAA",
                "relevant": "long paragraph that must not be copied into every run",
            },
            "deepseek": {
                "serves": ["deepseek (deepseek-chat)"],
                "document": "DeepSeek 用户协议",
                "document_updated": "2025-09-04",
                "url": "x",
                "file": "deepseek.txt",
                "sha256_16": "BBBBBBBBBBBBBBBB",
                "relevant": "also long",
            },
        },
    }
    p = tmp_path / "index.json"
    p.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    return p


def test_load_for_matches_provider_prefix(index):
    rec = tos.load_for("glm-air", index)
    assert rec is not None
    assert rec["document"] == "大模型开放平台用户服务协议"
    assert rec["document_updated"] == "2026-11-27"
    assert rec["archived_on"] == "2026-11-30"


def test_glm_run_does_not_carry_deepseek_terms(index):
    rec = tos.load_for("glm-air", index)
    assert "deepseek" not in json.dumps(rec, ensure_ascii=False).lower()


def test_only_short_fields_copied_not_the_reading(index):
    rec = tos.load_for("deepseek", index)
    assert "relevant" not in rec
    assert set(rec) == {*tos.KEEP, "archived_on"}


def test_unknown_provider_is_none_not_an_error(index):
    assert tos.load_for("some-other-provider", index) is None


def test_missing_index_is_none(tmp_path):
    assert tos.load_for("glm-air", tmp_path / "nope.json") is None


def test_real_index_in_repo_covers_all_three_providers():
    # The committed index is what the CLI reads by default; if a provider is
    # added to providers.yaml without a ToS entry, this is where it shows.
    # Pass the path explicitly: pytest's cwd is not the repo root.
    idx_path = tos.INDEX
    assert idx_path.exists(), f"committed index missing at {idx_path}"
    idx = tos.load_index(idx_path)
    for provider in ("glm-air", "deepseek", "biancang"):
        rec = tos.load_for(provider, idx_path)
        assert rec is not None, f"no ToS entry for {provider}"
        assert rec["document_updated"], provider
