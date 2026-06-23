from __future__ import annotations

from typing import Iterator, Protocol


class LLMProvider(Protocol):
    key: str
    label: str

    def build_messages(self, user_message: str) -> list[dict]:
        ...

    def chat_sync(self, user_message: str) -> dict:
        """返回 {content, thinking, provider}"""
        ...

    def chat_stream(self, user_message: str) -> Iterator[dict]:
        """产出 SSE 事件字典：text / thinking / thinking_replace / thinking_clear / notice / error"""
        ...

    def health(self) -> dict:
        ...
