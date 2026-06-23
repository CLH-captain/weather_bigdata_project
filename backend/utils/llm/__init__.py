"""LLM 提供方：本地 Ollama + 外部 OpenAI 兼容 API（DeepSeek 等）。"""
from __future__ import annotations

from config import LLM_PROVIDER

from .ollama import OllamaProvider
from .openai_compat import OpenAICompatProvider


def get_provider(name: str | None = None):
    key = (name or LLM_PROVIDER or 'ollama').strip().lower()
    registry = _registry()
    if key not in registry:
        raise ValueError(f'不支持的 LLM 提供方: {key}，可选: {", ".join(registry)}')
    return registry[key]


def list_providers() -> dict:
    registry = _registry()
    return {name: p.health() for name, p in registry.items()}


def _registry() -> dict:
    return {
        'ollama': OllamaProvider(),
        'deepseek': OpenAICompatProvider(key='deepseek'),
    }
