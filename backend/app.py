from datetime import date, datetime
from decimal import Decimal

from flask import Flask, jsonify
from flask_cors import CORS
import mysql.connector
import threading
import time

from config import DB_CONFIG, DEBUG, QWEATHER_ENABLED
from routes import auth, ai, data, forecast, realtime

app = Flask(__name__)
CORS(app)


class NonAsciiJSONProvider(app.json_provider_class):
    def default(self, o):
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, datetime):
            return o.isoformat(sep=' ', timespec='seconds')
        if isinstance(o, date):
            return o.isoformat()
        return super().default(o)

    def dumps(self, obj, **kwargs):
        kwargs.setdefault('ensure_ascii', False)
        kwargs.setdefault('sort_keys', False)
        return super().dumps(obj, **kwargs)


app.json_provider_class = NonAsciiJSONProvider
app.json = NonAsciiJSONProvider(app)


@app.after_request
def after_request(response):
    response.headers['Content-Type'] = 'application/json; charset=utf-8'
    return response


app.register_blueprint(auth.bp)
app.register_blueprint(ai.bp)
app.register_blueprint(data.bp)
app.register_blueprint(forecast.bp)
app.register_blueprint(realtime.bp)

realtime.init_realtime_table()


def _scheduler():
    if not QWEATHER_ENABLED:
        print('[Realtime] 和风天气 API 已关闭，跳过定时刷新')
        return
    time.sleep(3)
    realtime.refresh_all_cities()
    while True:
        time.sleep(3600)
        realtime.refresh_all_cities()


if QWEATHER_ENABLED:
    threading.Thread(target=_scheduler, daemon=True).start()


def _forecast_service_ok():
    """天气预报功能是否可用：在线 ML 模型是否已加载。"""
    return forecast.service_ok()


def _fed_stgnn_ok():
    try:
        from services.fed_stgnn_service import service_ok
        return service_ok()
    except Exception:
        return False


@app.route('/api/health', methods=['GET'])
def health():
    payload = {
        'backend': True,
        'mysql': False,
        'qweather': realtime.probe_qweather(),
        'weather_forecast': _forecast_service_ok(),
        'fed_stgnn': _fed_stgnn_ok(),
    }
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        conn.close()
        payload['mysql'] = True
        payload['status'] = 'ok'
        payload['message'] = 'Database connected'
    except Exception as e:
        payload['status'] = 'degraded'
        payload['message'] = str(e)
    return jsonify(payload), 200


if __name__ == '__main__':
    app.run(debug=DEBUG, host='0.0.0.0', port=5000)
