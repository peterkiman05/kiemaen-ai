"""Provider-neutral chat completion routing for Kiemaen.

The active chat engine uses the OpenAI-compatible Chat Completions surface
shared by Groq, Google's Gemini API, and OpenAI. Provider credentials remain
server-side and are never included in reprs or returned to clients.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import os
from typing import Any

import httpx


@dataclass(frozen=True)
class ProviderConfig:
    name: str
    endpoint: str
    api_key: str = field(repr=False)
    models: tuple[str, ...] = ()


_GROQ_ALIASES = {
    "llama-3.1-8b-instant": "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile": "openai/gpt-oss-120b",
    "meta-llama/llama-4-scout-17b-16e-instruct": "qwen/qwen3.8-27b",
    "qwen/qwen3.6-27b": "qwen/qwen3.8-27b",
}


def _clean_models(*models: str) -> tuple[str, ...]:
    result: list[str] = []
    for model in models:
        clean = (model or "").strip()
        if clean and clean not in result:
            result.append(clean)
    return tuple(result)


def _provider_order() -> tuple[str, ...]:
    raw = os.getenv("KIEMAEN_PROVIDER_ORDER", "groq,gemini,openai")
    allowed = {"groq", "gemini", "openai"}
    order = [item.strip().lower() for item in raw.split(",")]
    clean = [item for item in order if item in allowed]
    return tuple(dict.fromkeys(clean)) or ("groq", "gemini", "openai")


def configured_providers(mode: str = "quick", has_image: bool = False) -> list[ProviderConfig]:
    """Return configured providers in the selected fallback order."""
    selected_mode = "deep" if (mode or "").strip().lower() == "deep" else "quick"
    providers: dict[str, ProviderConfig] = {}

    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        quick_model = os.getenv("KIEMAEN_QUICK_MODEL", "openai/gpt-oss-20b").strip()
        deep_model = os.getenv("KIEMAEN_DEEP_MODEL", "openai/gpt-oss-120b").strip()
        vision_model = os.getenv("KIEMAEN_VISION_MODEL", "qwen/qwen3.8-27b").strip()
        requested = vision_model if has_image else (deep_model if selected_mode == "deep" else quick_model)
        requested = _GROQ_ALIASES.get(requested, requested)
        if has_image:
            models = _clean_models(requested)
        elif selected_mode == "deep":
            models = _clean_models(requested, "openai/gpt-oss-120b", "openai/gpt-oss-20b")
        else:
            models = _clean_models(requested, "openai/gpt-oss-20b", "openai/gpt-oss-120b")
        providers["groq"] = ProviderConfig(
            name="groq",
            endpoint="https://api.groq.com/openai/v1/chat/completions",
            api_key=groq_key,
            models=models,
        )

    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key:
        quick_model = os.getenv("KIEMAEN_GEMINI_QUICK_MODEL", "gemini-3.8-flash")
        deep_model = os.getenv("KIEMAEN_GEMINI_DEEP_MODEL", "gemini-2.5-pro")
        vision_model = os.getenv("KIEMAEN_GEMINI_VISION_MODEL", "gemini-3.8-flash")
        model = vision_model if has_image else (deep_model if selected_mode == "deep" else quick_model)
        fallback_model = "gemini-2.5-flash" if has_image or selected_mode == "quick" else "gemini-3.8-flash"
        providers["gemini"] = ProviderConfig(
            name="gemini",
            endpoint="https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
            api_key=gemini_key,
            models=_clean_models(model, fallback_model),
        )

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key:
        quick_model = os.getenv("KIEMAEN_OPENAI_QUICK_MODEL", "gpt-5-mini")
        deep_model = os.getenv("KIEMAEN_OPENAI_DEEP_MODEL", "gpt-5")
        vision_model = os.getenv("KIEMAEN_OPENAI_VISION_MODEL", "gpt-5-mini")
        model = vision_model if has_image else (deep_model if selected_mode == "deep" else quick_model)
        providers["openai"] = ProviderConfig(
            name="openai",
            endpoint="https://api.openai.com/v1/chat/completions",
            api_key=openai_key,
            models=_clean_models(model),
        )

    return [providers[name] for name in _provider_order() if name in providers]


def available_provider_names() -> list[str]:
    """Return configured provider names only; never expose credentials."""
    return [provider.name for provider in configured_providers()]


def should_fallback(error: Exception) -> bool:
    """Only fail over on provider availability, quota, auth, or model errors."""
    if isinstance(error, httpx.HTTPStatusError):
        status = error.response.status_code
        return status in {401, 403, 404, 408, 409, 429} or status >= 500
    return isinstance(error, (httpx.TransportError, TimeoutError, ConnectionError))


def error_status(error: Exception) -> int | None:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code
    status = getattr(error, "status_code", None)
    return status if isinstance(status, int) else None


async def create_chat_completion(
    provider: ProviderConfig,
    model: str,
    messages: list[dict[str, Any]],
    options: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Call one provider using the shared OpenAI-compatible chat schema."""
    payload: dict[str, Any] = {"model": model, "messages": messages}
    if options:
        payload.update(options)
    headers = {
        "Authorization": f"Bearer {provider.api_key}",
        "Content-Type": "application/json",
    }
    timeout = httpx.Timeout(60.0, connect=12.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(provider.endpoint, headers=headers, json=payload)
        response.raise_for_status()
        data = response.json()
    if not isinstance(data, dict) or not isinstance(data.get("choices"), list) or not data["choices"]:
        raise ValueError(f"{provider.name} returned an invalid chat completion response.")
    return data
