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
import random
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import yaml

from . import paths

ROOT = paths.SRC_ROOT

#: The two offline replay providers, built in so that `tcm-eval demo` works
#: from an installed wheel with no providers.yaml anywhere. A providers.yaml
#: that defines the same names wins.
BUILTIN_PROVIDERS: dict[str, dict] = {
    "replay-air": {"kind": "replay", "model": "glm-4.5-air",
                   "replay_file": "data/replay/glm-4.5-air.json"},
    "replay-glm": {"kind": "replay", "model": "glm-4.7",
                   "replay_file": "data/replay/glm-4.7.json"},
}

#: The longest a single Retry-After is honoured. A server that says "3600" is
#: asking for an hour of sleep per worker; the cap keeps a stuck endpoint from
#: turning an 800-item run into an afternoon of billable idling.
RETRY_AFTER_CAP_S = 60.0
#: Backoff between retries on network errors / 5xx (before jitter).
BACKOFF_CAP_S = 30.0

#: error_kind values the runner records on an error row. The first four are
#: provider failures; `scorer` is an exception in extract()/score(); `internal`
#: is anything else on our side (a corrupt cache file, an OSError). The last
#: two abort the run.
ERROR_KINDS = ("provider", "timeout", "ratelimit", "auth", "scorer", "internal")


def _sleep(seconds: float, stop: threading.Event | None = None) -> bool:
    """Back off, but return early (True) if the run has been stopped.

    Every retry sleep goes through here so that a circuit breaker in the runner
    can end an in-flight worker's retry loop at once instead of waiting out up
    to six more backoffs. Tests replace this function rather than time.sleep.
    """
    if stop is not None:
        return stop.wait(seconds)
    time.sleep(seconds)
    return False


class ProviderError(RuntimeError):
    """Infrastructure failure (rate limit, network, auth). Never a wrong answer —
    the runner records it as an error row, not as a score of 0.

    `kind` is one of ERROR_KINDS minus "scorer", so a report can say *what*
    failed instead of lumping a 401 in with a timeout.
    """

    def __init__(self, msg: str, kind: str = "provider"):
        super().__init__(msg)
        self.kind = kind if kind in ERROR_KINDS else "provider"


@dataclass
class Completion:
    """What came back, not just the text.

    `model` is the id the *server* reported — and only that. Provider aliases
    like `glm-4.7` are moving pointers: the weights behind them can change
    without the config file changing, and a comparison that silently spans that
    change is not a comparison. When the server sends no id the field stays
    empty and `served_model_reported` is False; filling it with the configured
    alias would guarantee the drift warning never fires on such endpoints.
    """
    text: str
    model: str = ""
    finish_reason: str = ""
    usage: dict | None = None
    served_model_reported: bool = False


def replay_key(prompt: str, system: str | None = None) -> str:
    """回放夹具的键：系统提示 + 用户提示的 sha256。

    不用请求体做键，是因为回放要跨 provider 配置生效——录制时用的是真实端点的
    base_url 和 max_tokens，回放时那些字段都没有意义。题目的提示词是确定的
    （datasets 从committed 的 JSON 加载），所以提示词本身就是稳定的键。
    """
    return hashlib.sha256(((system or "") + "\x00" + prompt).encode("utf-8")).hexdigest()


def _classify_status(code: int) -> str:
    if code == 429:
        return "ratelimit"
    if code in (401, 403):
        return "auth"
    return "provider"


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
    # Tests inject an httpx.MockTransport here; production leaves it None.
    transport: object | None = field(default=None, repr=False, compare=False)
    # Set by the runner: when the breaker trips, retries stop waiting.
    stop: threading.Event | None = field(default=None, repr=False, compare=False)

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
        msgs = ([{"role": "system", "content": system}] if system else []) + \
               [{"role": "user", "content": prompt}]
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
            served = rec.get("served_model", "")
            return Completion(text=rec["raw"], model=served,
                              finish_reason=rec.get("finish_reason", "stop"),
                              served_model_reported=bool(served))
        last: Exception | None = None
        kind = "provider"
        for attempt in range(retries):
            if self.stop is not None and self.stop.is_set():
                raise ProviderError(f"{self.name}/{self.model}: run stopped after {attempt} "
                                    f"tries: {last}", kind)
            try:
                if self.kind == "anthropic":
                    return self._anthropic(prompt, system)
                return self._openai(prompt, system)
            except httpx.HTTPStatusError as e:
                last = e
                code = e.response.status_code
                kind = _classify_status(code)
                if code in (400, 401, 403, 404):          # not going to get better by waiting
                    break
                # 429 / 5xx: exponential backoff, honour Retry-After when the
                # server sends one — capped, and with 0–1 s of jitter so four
                # workers that were refused together do not retry together.
                ra = e.response.headers.get("retry-after")
                if ra and ra.replace(".", "", 1).isdigit():
                    wait = min(RETRY_AFTER_CAP_S, float(ra))
                else:
                    wait = min(RETRY_AFTER_CAP_S, 2.0 ** attempt * 2)
                _sleep(wait + random.random(), self.stop)
            except httpx.TimeoutException as e:
                last = e
                kind = "timeout"
                _sleep(min(BACKOFF_CAP_S, 2.0 ** attempt) + random.random(), self.stop)
            except (httpx.HTTPError, KeyError, ValueError) as e:  # network / malformed
                last = e
                kind = "provider"
                _sleep(min(BACKOFF_CAP_S, 2.0 ** attempt) + random.random(), self.stop)
        raise ProviderError(f"{self.name}/{self.model} failed after {retries} tries: {last}", kind)

    @property
    def tag(self) -> str:
        return f"{self.name}:{self.model}"

    # ── wire formats ──
    def _post(self, url: str, body: dict, headers: dict) -> httpx.Response:
        with httpx.Client(timeout=self.timeout, transport=self.transport) as client:  # type: ignore[arg-type]
            return client.post(url, json=body, headers=headers)

    def _openai(self, prompt: str, system: str | None) -> Completion:
        body = self.request_body(prompt, system)
        r = self._post(f"{self.base_url.rstrip('/')}/chat/completions", body,
                       {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"})
        r.raise_for_status()
        d = r.json()
        ch = d["choices"][0]
        msg = ch["message"]
        # GLM/Qwen reasoning models may put the visible text after a reasoning block
        text = (msg.get("content") or "").strip() or (msg.get("reasoning_content") or "").strip()
        served = str(d.get("model") or "")
        return Completion(text=text, model=served, served_model_reported=bool(served),
                          finish_reason=str(ch.get("finish_reason") or ""), usage=d.get("usage"))

    def _anthropic(self, prompt: str, system: str | None) -> Completion:
        body = self.request_body(prompt, system)
        r = self._post(f"{self.base_url.rstrip('/')}/messages", body,
                       {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                        "Content-Type": "application/json"})
        r.raise_for_status()
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text").strip()
        served = str(d.get("model") or "")
        return Completion(text=text, model=served, served_model_reported=bool(served),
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
    """providers.yaml (see `paths.providers_file` for the lookup order) over the
    built-in replay providers."""
    p = path or paths.providers_file()
    cfg = dict(BUILTIN_PROVIDERS)
    if p is not None:
        cfg.update(yaml.safe_load(Path(p).read_text(encoding="utf-8")) or {})
    return cfg


def get_provider(name: str, model: str | None = None, path: Path | None = None) -> Provider:
    cfg = load_providers(path)
    if name not in cfg:
        where = paths.providers_file()
        raise SystemExit(f"unknown provider '{name}'; known: {', '.join(cfg)} "
                         f"(providers file: {where or 'none found — set TCM_EVAL_PROVIDERS or put a '
                                                         'providers.yaml in the current directory'})")
    spec = cfg[name]
    kind = spec.get("kind", "openai")

    replay = None
    if kind == "replay":
        rf = paths.resolve_data_path(spec["replay_file"])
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
