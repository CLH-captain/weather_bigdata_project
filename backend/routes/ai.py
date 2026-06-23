from flask import Blueprint, jsonify, request, Response, stream_with_context
import json

import requests

from config import LLM_PROVIDER
from utils.llm import get_provider

bp = Blueprint('ai', __name__, url_prefix='/api/ai')


def _resolve_provider():
    name = (request.json or {}).get('provider') or LLM_PROVIDER
    return get_provider(name)


def _sse(payload):
    return f'data: {json.dumps(payload, ensure_ascii=False)}\n\n'


@bp.route('/chat', methods=['POST'])
def chat():
    try:
        user_message = (request.json or {}).get('message', '').strip()
        if not user_message:
            return jsonify({'status': 'error', 'message': '消息不能为空'}), 400

        provider = _resolve_provider()
        health = provider.health()
        if not health.get('available'):
            return jsonify({'status': 'error', 'message': '智能助手暂不可用，请稍后重试'}), 503

        result = provider.chat_sync(user_message)
        return jsonify({
            'status': 'success',
            'response': result['content'],
            'thinking': result.get('thinking') or '',
        }), 200

    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400
    except requests.exceptions.Timeout:
        return jsonify({'status': 'error', 'message': '响应超时，请稍后重试'}), 504
    except requests.exceptions.ConnectionError:
        return jsonify({'status': 'error', 'message': '服务连接失败'}), 503
    except RuntimeError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/chat-stream', methods=['POST'])
def chat_stream():
    user_message = (request.json or {}).get('message', '').strip()
    if not user_message:
        return jsonify({'status': 'error', 'message': '消息不能为空'}), 400

    try:
        provider = _resolve_provider()
    except ValueError as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400

    health = provider.health()
    if not health.get('available'):
        return jsonify({'status': 'error', 'message': '智能助手暂不可用，请稍后重试'}), 503

    def event_stream():
        try:
            for event in provider.chat_stream(user_message):
                yield _sse(event)
            yield _sse({'done': True})
        except requests.exceptions.Timeout:
            yield _sse({'error': '响应超时，请稍后重试'})
        except requests.exceptions.ConnectionError:
            yield _sse({'error': '服务连接失败'})
        except RuntimeError as e:
            yield _sse({'error': str(e)})
        except Exception as e:
            yield _sse({'error': str(e)})

    return Response(
        stream_with_context(event_stream()),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'X-Accel-Buffering': 'no',
            'Connection': 'keep-alive',
        },
    )


@bp.route('/status', methods=['GET'])
def check_status():
    try:
        provider = get_provider(LLM_PROVIDER)
        health = provider.health()
        return jsonify({
            'status': 'success',
            'available': bool(health.get('available')),
            'think_enabled': bool(health.get('think_enabled')),
            'ollama_running': bool(health.get('configured')),
            'model_ready': bool(health.get('available')),
        }), 200
    except Exception:
        return jsonify({'status': 'success', 'available': False, 'think_enabled': False,
                       'ollama_running': False, 'model_ready': False}), 200
