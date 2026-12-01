"""Unified multi-provider LLM router for Ana (Gemini, NVIDIA, OpenAI, OpenRouter, Groq, Anthropic, Ollama)."""

from __future__ import annotations

import logging
import os

import requests

log = logging.getLogger(__name__)


def call_provider(
    provider: str,
    model: str,
    system_instruction: str,
    user_prompt: str,
    *,
    temperature: float = 0.65,
    timeout_s: float = 12.0,
    base_url: str = "",
) -> str:
    """Call a non-Gemini LLM provider and return raw text (or empty string on failure)."""
    prov = (provider or "").strip().lower()
    if not prov or prov == "gemini":
        return ""

    if prov == "ollama":
        url = (base_url or os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434")).rstrip("/")
        try:
            resp = requests.post(
                f"{url}/api/chat",
                json={
                    "model": model or "llama3.2",
                    "stream": False,
                    "format": "json",
                    "options": {"temperature": temperature},
                    "messages": [
                        {"role": "system", "content": system_instruction},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=max(5.0, float(timeout_s)),
            )
            if resp.status_code == 200:
                return str((resp.json().get("message") or {}).get("content", "") or "")
        except requests.RequestException as exc:
            log.warning("Ollama request failed: %s", type(exc).__name__)
        return ""

    if prov == "anthropic":
        api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        if not api_key:
            return ""
        try:
            resp = requests.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model or "claude-3-5-haiku-latest",
                    "max_tokens": 1024,
                    "temperature": temperature,
                    "system": system_instruction,
                    "messages": [{"role": "user", "content": user_prompt}],
                },
                timeout=max(5.0, float(timeout_s)),
            )
            if resp.status_code == 200:
                blocks = resp.json().get("content") or []
                return "".join(str(b.get("text", "")) for b in blocks if isinstance(b, dict))
        except requests.RequestException as exc:
            log.warning("Anthropic request failed: %s", type(exc).__name__)
        return ""

    # OpenAI-compatible providers: nvidia, openai, openai_compatible, openrouter, groq
    endpoints = {
        "nvidia": ("NVIDIA_API_KEY", "https://integrate.api.nvidia.com/v1/chat/completions", "meta/llama-3.3-70b-instruct"),
        "openai": ("OPENAI_API_KEY", "https://api.openai.com/v1/chat/completions", "gpt-4o-mini"),
        "openai_compatible": ("OPENAI_API_KEY", (base_url or "http://localhost:1234/v1").rstrip("/") + "/chat/completions", model or "local-model"),
        "openrouter": ("OPENROUTER_API_KEY", "https://openrouter.ai/api/v1/chat/completions", "google/gemini-2.0-flash-001"),
        "groq": ("GROQ_API_KEY", "https://api.groq.com/openai/v1/chat/completions", "llama-3.3-70b-versatile"),
    }
    if prov not in endpoints:
        return ""
    env_key, default_url, default_model = endpoints[prov]
    api_key = os.environ.get(env_key, "").strip()
    if not api_key and prov != "openai_compatible":
        return ""
    url = (base_url.rstrip("/") + "/chat/completions") if (base_url and prov != "openai_compatible") else default_url
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    try:
        resp = requests.post(
            url,
            headers=headers,
            json={
                "model": model or default_model,
                "messages": [
                    {"role": "system", "content": system_instruction},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": temperature,
                "max_tokens": 1024,
            },
            timeout=max(5.0, float(timeout_s)),
        )
        if resp.status_code != 200:
            log.warning("%s returned HTTP %s", prov, resp.status_code)
            return ""
        choices = resp.json().get("choices") or []
        if choices:
            return str((choices[0].get("message") or {}).get("content", "") or "")
    except requests.RequestException as exc:
        log.warning("%s request failed: %s", prov, type(exc).__name__)
    return ""
