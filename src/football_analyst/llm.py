"""A thin layer over the OpenAI-compatible "chat completions" protocol.

Ollama (local), DeepSeek and Anthropic all accept this protocol, so a single client serves all
of them. The agent only knows `LLM.chat(messages, tools) -> Reply`; it does not know which model
is behind it. Switching models = switching profiles in models.toml.
"""

from __future__ import annotations

import json
import os
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import httpx

MODELS_FILE = Path(__file__).resolve().parents[2] / "models.toml"


@dataclass
class Profile:
    name: str
    base_url: str
    model: str
    api_key_env: str = ""
    price_in_per_mtok: float = 0.0
    price_out_per_mtok: float = 0.0
    extra_body: dict = field(default_factory=dict)  # provider-specific parameters
    temperature: float = 0.0  # 0 = near-deterministic; qwen3 in reasoning mode needs ~0.6
    context_window: int = 0  # tokens; 0 = unknown. Used to warn before the context is cut.


def load_profile(name: str | None = None, path: Path = MODELS_FILE) -> Profile:
    cfg = tomllib.loads(path.read_text())
    name = name or os.environ.get("FA_PROFILE") or cfg["default"]
    if name not in cfg["profiles"]:
        raise SystemExit(
            f"Profile '{name}' does not exist. Available: {', '.join(cfg['profiles'])}"
        )
    return Profile(name=name, **cfg["profiles"][name])


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Reply:
    content: str
    tool_calls: list[ToolCall]
    raw_message: dict  # the message as is, to append it to the history
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0
    extra: dict = field(default_factory=dict)


class LLMError(Exception):
    """The model did not answer (timeout, server down, API error)."""


class LLM:
    def __init__(self, profile: Profile, timeout_s: float = 180.0):
        self.profile = profile
        headers = {}
        if profile.api_key_env:
            key = os.environ.get(profile.api_key_env)
            if not key:
                raise SystemExit(f"Missing environment variable {profile.api_key_env}")
            headers["Authorization"] = f"Bearer {key}"
        self.http = httpx.Client(base_url=profile.base_url, headers=headers, timeout=timeout_s)

    def cost_usd(self, input_tokens: int, output_tokens: int) -> float:
        p = self.profile
        return (input_tokens * p.price_in_per_mtok + output_tokens * p.price_out_per_mtok) / 1e6

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        body: dict = {
            "model": self.profile.model,
            "messages": messages,
            "temperature": self.profile.temperature,
            **self.profile.extra_body,
        }
        if tools:
            body["tools"] = tools
        start = time.perf_counter()
        try:
            resp = self.http.post("/chat/completions", json=body)
            resp.raise_for_status()
        except httpx.TimeoutException as exc:
            raise LLMError(
                f"The model did not answer within {self.http.timeout.read:.0f} s "
                f"({self.profile.model})."
            ) from exc
        except httpx.HTTPError as exc:  # server down, 4xx/5xx from the API...
            raise LLMError(f"Error calling model {self.profile.model}: {exc}") from exc
        latency_ms = (time.perf_counter() - start) * 1000
        data = resp.json()
        msg = data["choices"][0]["message"]
        calls = []
        for tc in msg.get("tool_calls") or []:
            args = tc["function"].get("arguments") or "{}"
            try:
                parsed = json.loads(args) if isinstance(args, str) else args
            except json.JSONDecodeError:
                parsed = {"_invalid_json": args}  # sent back to the model as an error
            calls.append(ToolCall(tc["id"], tc["function"]["name"], parsed))
        usage = data.get("usage") or {}
        raw = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            raw["tool_calls"] = msg["tool_calls"]
        return Reply(
            content=msg.get("content") or "",
            tool_calls=calls,
            raw_message=raw,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            latency_ms=latency_ms,
        )
