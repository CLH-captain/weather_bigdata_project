from __future__ import annotations

import json
import re
import time
from typing import Iterator

import requests

from config import (
    OLLAMA_BASE_URL,
    OLLAMA_CHAT_URL,
    OLLAMA_MODEL,
    OLLAMA_THINK,
    OLLAMA_NUM_PREDICT,
    OLLAMA_THINK_TIMEOUT,
    OLLAMA_THINK_MAX_CHARS,
    LLM_SYSTEM_PROMPT,
    LLM_MAX_TOKENS,
)

_TIMEOUT = 180


def _format_thinking(text: str) -> str:
    """格式化思考过程，完整保留推理内容。"""
    text = (text or '').strip()
    if not text:
        return ''
    text = re.sub(r'^Thinking Process:\s*', '', text, flags=re.I).strip()
    if OLLAMA_THINK_MAX_CHARS > 0 and len(text) > OLLAMA_THINK_MAX_CHARS:
        return text[:OLLAMA_THINK_MAX_CHARS] + '…'
    return text


class OllamaProvider:
    key = 'ollama'
    label = '智能助手'

    def build_messages(self, user_message: str) -> list[dict]:
        messages = []
        if LLM_SYSTEM_PROMPT:
            messages.append({'role': 'system', 'content': LLM_SYSTEM_PROMPT})
        messages.append({'role': 'user', 'content': user_message})
        return messages

    def _payload(self, user_message: str, stream: bool, think: bool | None = None) -> dict:
        body = {
            'model': OLLAMA_MODEL,
            'messages': self.build_messages(user_message),
            'stream': stream,
            'options': {
                'num_predict': max(OLLAMA_NUM_PREDICT, LLM_MAX_TOKENS),
                'temperature': 0.65,
            },
        }
        use_think = OLLAMA_THINK if think is None else think
        if use_think:
            body['think'] = True
        return body

    def _raise_on_bad(self, response):
        if response.status_code == 200:
            return
        try:
            err = response.json().get('error', response.text)
        except Exception:
            err = response.text or f'HTTP {response.status_code}'
        raise RuntimeError(f'模型服务异常（{OLLAMA_MODEL}）：{err}')

    def chat_sync(self, user_message: str) -> dict:
        content, thinking = self._call_once(user_message, OLLAMA_THINK)
        if not content and OLLAMA_THINK:
            content, thinking = self._call_once(user_message, False)
        return {
            'content': content or '暂未获得模型回复，请稍后重试。',
            'thinking': thinking if OLLAMA_THINK else '',
            'provider': self.key,
        }

    def _call_once(self, user_message: str, think: bool):
        resp = requests.post(
            OLLAMA_CHAT_URL,
            json=self._payload(user_message, stream=False, think=think),
            timeout=_TIMEOUT,
        )
        self._raise_on_bad(resp)
        msg = resp.json().get('message') or {}
        return (
            (msg.get('content') or '').strip(),
            _format_thinking(msg.get('thinking') or ''),
        )

    def chat_stream(self, user_message: str) -> Iterator[dict]:
        content_acc: list[str] = []
        thinking_acc: list[str] = []

        def pipe(think: bool, emit_thinking: bool) -> Iterator[dict]:
            nonlocal content_acc, thinking_acc
            phase_start = time.time()
            last_activity = phase_start
            last_cleaned = ''
            resp = requests.post(
                OLLAMA_CHAT_URL,
                json=self._payload(user_message, stream=True, think=think),
                stream=True,
                timeout=(10, 120),
            )
            self._raise_on_bad(resp)
            try:
                for line in resp.iter_lines(decode_unicode=True):
                    if (
                        think
                        and not content_acc
                        and (time.time() - last_activity) > OLLAMA_THINK_TIMEOUT
                    ):
                        break
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    msg = chunk.get('message') or {}
                    if emit_thinking and msg.get('thinking'):
                        thinking_acc.append(msg['thinking'])
                        last_activity = time.time()
                        formatted = _format_thinking(''.join(thinking_acc))
                        if formatted and formatted != last_cleaned:
                            yield {'thinking': formatted, 'thinking_replace': True}
                            last_cleaned = formatted
                    if msg.get('content'):
                        content_acc.append(msg['content'])
                        last_activity = time.time()
                        yield {'text': msg['content']}
            finally:
                resp.close()

        yield from pipe(OLLAMA_THINK, emit_thinking=OLLAMA_THINK)

        full_thinking = _format_thinking(''.join(thinking_acc))
        if full_thinking:
            yield {'thinking': full_thinking, 'thinking_replace': True}

        if not ''.join(content_acc).strip() and OLLAMA_THINK:
            content_acc.clear()
            saved_thinking = full_thinking
            thinking_acc.clear()
            yield {'notice': '正在生成回答…'}
            yield from pipe(False, emit_thinking=False)
            if saved_thinking:
                yield {'thinking': saved_thinking, 'thinking_replace': True}

        if not ''.join(content_acc).strip():
            yield {'text': '暂未获得模型回复，请稍后重试。'}

    def health(self) -> dict:
        info = {
            'key': self.key,
            'label': self.label,
            'model': OLLAMA_MODEL,
            'configured': True,
            'available': False,
            'think_enabled': OLLAMA_THINK,
        }
        try:
            resp = requests.get(f'{OLLAMA_BASE_URL}/api/tags', timeout=5)
            if resp.status_code != 200:
                info['message'] = 'Ollama 服务异常'
                return info
            models = [m['name'] for m in resp.json().get('models', [])]
            model_ok = OLLAMA_MODEL in models or any(
                m.startswith(OLLAMA_MODEL.split(':')[0]) for m in models
            )
            info['available'] = model_ok
            info['models'] = models
            if not model_ok:
                info['message'] = f'未找到模型 {OLLAMA_MODEL}'
        except Exception as e:
            info['message'] = str(e)
        return info
