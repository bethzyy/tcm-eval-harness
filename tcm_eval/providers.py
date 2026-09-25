# -*- coding: utf-8 -*-
"""Provider abstraction: one `complete(prompt) -> str` over several wire formats.

Configured in providers.yaml. Keys are resolved in this order:
  1. env var named in `api_key_env`
  2. file named in `api_key_file` (raw key, or KEY=value / KEY="value" lines)
Nothing is ever written back; keys never appear in results or logs.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent


class ProviderError(RuntimeError):
    """Infrastructure failure (rate limit, network, auth). Never a wrong answer —
    the runner records it as an error row, not as a score of 0."""


@dataclass
class Completion:
    """What came back, not just the text.

    `model` is the id the *server* reported. Provider aliases like `glm-4.7`
    are moving pointers: the weights behind them can change without the config
    file changing, and a comparison that silently spans that change is not a
    comparison. Recording the served id makes the drift visible.
    """
    text: str
    model: str = ""
    finish_reason: str = ""
    usage: dict | None = None


def replay_key(prompt: str, system: str | None = None) -> str:
    """回放夹具的键：系统提示 + 用户提示的 sha256。

    不用请求体做键，是因为回放要跨 provider 配置生效——录制时用的是真实端点的
    base_url 和 max_tokens，回放时那些字段都没有意义。题目的提示词是确定的
    （datasets 从committed 的 JSON 加载），所以提示词本身就是稳定的键。
    """
    return hashlib.sha256(((system or "") + "\x00" + prompt).encode("utf-8")).hexdigest()


@dataclass
class Provider:
    name: str
    kind: str                # openai | anthropic | replay
    base_url: str
    model: str
    api_key: str
    temperature: float = 0.0
    max_tokens: int = 1024
    timeout: float = 90.0
    extra: dict | None = None
    # kind == "replay" 时保存录制好的应答；键见 replay_key()
    replay: dict | None = None

    # ── public ──
    def request_body(self, prompt: str, system: str | None = None) -> dict:
        """The exact payload that will be sent.

        The cache is keyed on this. v0.1 hashed only model, temperature,
        max_tokens and prompt, so turning `thinking` on in providers.yaml — or
        editing the system prompt — hit the cache on every item, spent zero
        tokens, and reported "no change". The request body is the only thing
        that fully determines the response, so it is the only honest key.
        """
        if self.kind == "replay":
            # 回放没有线上请求，但缓存键仍要唯一且确定，所以给它一个自洽的体。
            return {"model": self.model, "replay": replay_key(prompt, system)}
        if self.kind == "anthropic":
            body = {"model": self.model, "max_tokens": self.max_tokens,
                    "temperature": self.temperature,
                    "messages": [{"role": "user", "content": prompt}], **(self.extra or {})}
            if system:
                body["system"] = system
            return body
        msgs = ([{"role": "system", "content": system}] if system else []) +                [{"role": "user", "content": prompt}]
        return {"model": self.model, "messages": msgs, "temperature": self.temperature,
                "max_tokens": self.max_tokens, **(self.extra or {})}

    def complete(self, prompt: str, system: str | None = None, retries: int = 6) -> Completion:
        if self.kind == "replay":
            rec = (self.replay or {}).get(replay_key(prompt, system))
            if rec is None:
                # 不静默编造：夹具只覆盖录制过的那一份切片，越界就报错，
                # runner 会把它记成 error 行而不是 0 分。
                raise ProviderError(
                    f"{self.name}: no recorded response for this prompt. The replay fixture "
                    f"covers only the slice it was recorded from ({len(self.replay or {})} items).")
            return Completion(text=rec["raw"], model=rec.get("served_model", self.model),
                              finish_reason=rec.get("finish_reason", "stop"))
        last: Exception | None = None
        for attempt in range(retries):
            try:
                if self.kind == "anthropic":
                    return self._anthropic(prompt, system)
                return self._openai(prompt, system)
            except httpx.HTTPStatusError as e:
                last = e
                code = e.response.status_code
                if code in (400, 401, 403, 404):          # not going to get better by waiting
                    break
                # 429 / 5xx: exponential backoff, honour Retry-After when the server sends one
                ra = e.response.headers.get("retry-after")
                wait = float(ra) if ra and ra.replace(".", "", 1).isdigit() else min(60.0, 2.0 ** attempt * 2)
                time.sleep(wait)
            except (httpx.HTTPError, KeyError, ValueError) as e:  # network / malformed
                last = e
                time.sleep(min(30.0, 2.0 ** attempt))
        raise ProviderError(f"{self.name}/{self.model} failed after {retries} tries: {last}")

    @property
    def tag(self) -> str:
        return f"{self.name}:{self.model}"

    # ── wire formats ──
    def _openai(self, prompt: str, system: str | None) -> Completion:
        body = self.request_body(prompt, system)
        r = httpx.post(f"{self.base_url.rstrip('/')}/chat/completions", json=body, timeout=self.timeout,
                       headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        r.raise_for_status()
        d = r.json()
        ch = d["choices"][0]
        msg = ch["message"]
        # GLM/Qwen reasoning models may put the visible text after a reasoning block
        text = (msg.get("content") or "").strip() or (msg.get("reasoning_content") or "").strip()
        return Completion(text=text, model=str(d.get("model") or self.model),
                          finish_reason=str(ch.get("finish_reason") or ""), usage=d.get("usage"))

    def _anthropic(self, prompt: str, system: str | None) -> Completion:
        body = self.request_body(prompt, system)
        r = httpx.post(f"{self.base_url.rstrip('/')}/messages", json=body, timeout=self.timeout,
                       headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                                "Content-Type": "application/json"})
        r.raise_for_status()
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text").strip()
        return Completion(text=text, model=str(d.get("model") or self.model),
                          finish_reason=str(d.get("stop_reason") or ""), usage=d.get("usage"))


# ── config loading ──

def _read_key(spec: dict) -> str:
    env = spec.get("api_key_env")
    if env and os.environ.get(env):
        return os.environ[env].strip()
    f = spec.get("api_key_file")
    if f:
        p = Path(os.path.expandvars(f))
        if p.exists():
            text = p.read_text(encoding="utf-8", errors="ignore").strip()
            for line in text.splitlines():
                m = re.match(r"^\s*([A-Z0-9_]+)\s*=\s*\"?([^\"\s]+)\"?\s*$", line)
                if m and "KEY" in m.group(1):
                    return m.group(2)
            if "\n" not in text and "=" not in text:
                return text
    return ""


def load_providers(path: Path | None = None) -> dict[str, dict]:
    p = path or ROOT / "providers.yaml"
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def get_provider(name: str, model: str | None = None, path: Path | None = None) -> Provider:
    cfg = load_providers(path)
    if name not in cfg:
        raise SystemExit(f"unknown provider '{name}'; known: {', '.join(cfg)}")
    spec = cfg[name]
    kind = spec.get("kind", "openai")

    replay = None
    if kind == "replay":
        rf = ROOT / spec["replay_file"]
        if not rf.exists():
            raise SystemExit(f"replay fixture missing: {rf}\n"
                             f"rebuild it with: python tools/build_replay.py")
        replay = json.loads(rf.read_text(encoding="utf-8"))

    key = _read_key(spec)
    if not key and kind not in ("local", "replay"):
        raise SystemExit(f"no API key for provider '{name}' (set {spec.get('api_key_env')} "
                         f"or {spec.get('api_key_file')})")
    return Provider(name=name, kind=kind, base_url=spec.get("base_url", ""),
                    model=model or spec["model"], api_key=key or "local",
                    temperature=float(spec.get("temperature", 0.0)),
                    max_tokens=int(spec.get("max_tokens", 1024)),
                    timeout=float(spec.get("timeout", 90)), extra=spec.get("extra"),
                    replay=replay)
