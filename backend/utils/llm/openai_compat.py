from __future__ import annotations

import json
from typing import Iterator

import requests

from config import (
    LLM_API_BASE_URL,
    LLM_API_KEY,
    LLM_API_MODEL,
    LLM_API_TIMEOUT,
    LLM_SYSTEM_PROMPT,
    LLM_MAX_TOKENS,
)


class OpenAICompatProvider:
    """OpenAI Chat Completions 兼容接口（DeepSeek / OpenAI / 通义等）。"""

    def __init__(self, key: str, label: str = '智能助手'):
        self.key = key
        self.label = label

    def build_messages(self, user_message: str) -> list[dict]:
        messages = []
        if LLM_SYSTEM_PROMPT:
            messages.append({'role': 'system', 'content': LLM_SYSTEM_PROMPT})
        messages.append({'role': 'user', 'content': user_message})
        return messages

    def _headers(self) -> dict:
        return {
            'Authorization': f'Bearer {LLM_API_KEY}',
            'Content-Type': 'application/json',
        }

    def _endpoint(self) -> str:
        base = LLM_API_BASE_URL.rstrip('/')
        if base.endswith('/chat/completions'):
            return base
        return f'{base}/chat/completions'

    def _ensure_configured(self):
        if not LLM_API_KEY:
            raise RuntimeError('智能助手服务未就绪，请稍后重试')

    def chat_sync(self, user_message: str) -> dict:
        self._ensure_configured()
        resp = requests.post(
            self._endpoint(),
            headers=self._headers(),
            json={
                'model': LLM_API_MODEL,
                'messages': self.build_messages(user_message),
                'stream': False,
                'temperature': 0.7,
                'max_tokens': LLM_MAX_TOKENS,
            },
            timeout=LLM_API_TIMEOUT,
        )
        if resp.status_code != 200:
            try:
                err = resp.json().get('error', {}).get('message') or resp.text
            except Exception:
                err = resp.text or f'HTTP {resp.status_code}'
            raise RuntimeError('智能助手服务异常，请稍后重试')
        choice = (resp.json().get('choices') or [{}])[0]
        msg = choice.get('message') or {}
        return {
            'content': (msg.get('content') or '').strip() or '模型未返回内容',
            'thinking': (msg.get('reasoning_content') or '').strip(),
            'provider': self.key,
        }

    def chat_stream(self, user_message: str) -> Iterator[dict]:
        self._ensure_configured()
        resp = requests.post(
            self._endpoint(),
            headers=self._headers(),
            json={
                'model': LLM_API_MODEL,
                'messages': self.build_messages(user_message),
                'stream': True,
                'temperature': 0.7,
                'max_tokens': LLM_MAX_TOKENS,
            },
            stream=True,
            timeout=(10, LLM_API_TIMEOUT),
        )
        if resp.status_code != 200:
            try:
                err = resp.json().get('error', {}).get('message') or resp.text
            except Exception:
                err = resp.text or f'HTTP {resp.status_code}'
            yield {'error': '智能助手服务异常，请稍后重试'}
            return

        thinking_acc = []
        try:
            for raw in resp.iter_lines(decode_unicode=True):
                if not raw or not raw.startswith('data:'):
                    continue
                payload = raw[5:].strip()
                if payload == '[DONE]':
                    break
                try:
                    chunk = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                choices = chunk.get('choices') or []
                if not choices:
                    continue
                delta = choices[0].get('delta') or {}
                reasoning = delta.get('reasoning_content')
                if reasoning:
                    thinking_acc.append(reasoning)
                    yield {'thinking': ''.join(thinking_acc), 'thinking_replace': True}
                content = delta.get('content')
                if content:
                    yield {'text': content}
        finally:
            resp.close()

    def health(self) -> dict:
        info = {
            'key': self.key,
            'label': self.label,
            'model': LLM_API_MODEL,
            'configured': bool(LLM_API_KEY),
            'available': False,
            'base_url': LLM_API_BASE_URL,
        }
        if not LLM_API_KEY:
            info['message'] = '未配置'
            return info
        info['available'] = True
        info['message'] = '已就绪'
        return info
