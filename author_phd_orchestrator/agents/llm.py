from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

import requests


class LLMUnavailable(RuntimeError):
    """Raised when no supported LLM API key is configured."""


@dataclass
class LLMConfig:
    provider: str = "openrouter"
    model: str = ""
    timeout: int = 60
    max_tokens: int = 1200

    @classmethod
    def from_env(cls, provider: str = "openrouter", model: str = "") -> "LLMConfig":
        if provider == "openai":
            return cls(provider=provider, model=model or os.environ.get("OPENAI_MODEL", "gpt-4.1-mini"))
        return cls(provider=provider, model=model or os.environ.get("AUTHOR_PHD_LLM_MODEL", "openai/gpt-4.1-mini"))


def llm_available(provider: str = "openrouter") -> bool:
    if provider == "openai":
        return bool(os.environ.get("OPENAI_API_KEY"))
    return bool(os.environ.get("OPENROUTER_API_KEY"))


def extract_json_object(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.I | re.M).strip()
    candidates = [cleaned]
    if "{" in cleaned and "}" in cleaned:
        candidates.append(cleaned[cleaned.find("{") : cleaned.rfind("}") + 1])
    for candidate in candidates:
        try:
            payload = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(payload, dict):
            return payload
    raise ValueError("LLM response did not contain a JSON object")


def chat_json(system_prompt: str, user_payload: dict[str, Any], config: LLMConfig | None = None) -> dict[str, Any]:
    config = config or LLMConfig.from_env()
    if config.provider == "openai":
        return _openai_chat_json(system_prompt, user_payload, config)
    return _openrouter_chat_json(system_prompt, user_payload, config)


def _openrouter_chat_json(system_prompt: str, user_payload: dict[str, Any], config: LLMConfig) -> dict[str, Any]:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise LLMUnavailable("OPENROUTER_API_KEY is not configured")
    response = requests.post(
        "https://openrouter.ai/api/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/mishakgg/author-phd-search",
            "X-Title": "Author PhD Search",
        },
        json={
            "model": config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            "max_tokens": config.max_tokens,
            "response_format": {"type": "json_object"},
        },
        timeout=config.timeout,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"].get("content", "")
    return extract_json_object(content)


def _openai_chat_json(system_prompt: str, user_payload: dict[str, Any], config: LLMConfig) -> dict[str, Any]:
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        raise LLMUnavailable("OPENAI_API_KEY is not configured")
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json={
            "model": config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)},
            ],
            "max_tokens": config.max_tokens,
            "response_format": {"type": "json_object"},
        },
        timeout=config.timeout,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"].get("content", "")
    return extract_json_object(content)

