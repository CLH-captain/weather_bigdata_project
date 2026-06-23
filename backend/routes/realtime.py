from flask import Blueprint, jsonify
import requests
import mysql.connector
from config import (
    DB_CONFIG, QWEATHER_ENABLED, QWEATHER_API_KEY, QWEATHER_API_HOST,
    WEATHER_SPARSE_DAY_THRESHOLD,
)
from datetime import datetime
from utils.city_scope import OVERLAP_CITIES
from utils.history_estimate import enrich_history_row

bp = Blueprint('realtime', __name__, url_prefix='/api/realtime')

# 30个城市及其和风天气 LocationID（API 开启时使用）
CITY_LOCATION = {
    '北京': '101010100', '上海': '101020100', '广州': '101280101',
    '深圳': '101280601', '成都': '101270101', '武汉': '101200101',
    '西安': '101110101', '南京': '101190101', '杭州': '101210101',
    '长沙': '101250101', '郑州': '101180101', '重庆': '101040100',
    '沈阳': '101070101', '哈尔滨': '101050101', '长春': '101060101',
    '天津': '101030100', '石家庄': '101090101', '太原': '101100101',
    '合肥': '101220101', '南昌': '101240101', '福州': '101230101',
    '济南': '101120101', '青岛': '101120201', '昆明': '101290101',
    '贵阳': '101260101', '南宁': '101300101', '海口': '101310101',
    '兰州': '101160101', '西宁': '101150101'
}

_HISTORY_SELECT = """
    SELECT city, date, day_weather, max_temp, min_temp, avg_temp,
           humidity, precipitation, wind_direction, wind_level,
           wind_speed_ms, pressure_hpa
    FROM weather_data
"""


def get_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    conn.set_charset_collation('utf8mb4')
    return conn

def init_realtime_table():
    """初始化实时天气表"""
    try:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS realtime_weather (
                id INT AUTO_INCREMENT PRIMARY KEY,
                city VARCHAR(50) NOT NULL,
                obs_time DATETIME,
                temp FLOAT,
                feels_like FLOAT,
                humidity INT,
                precip FLOAT,
                pressure INT,
                vis INT,
                wind_dir VARCHAR(20),
                wind_scale VARCHAR(10),
                wind_speed FLOAT,
                weather_text VARCHAR(50),
                weather_icon VARCHAR(10),
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                UNIQUE KEY uk_city (city)
            ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
        """)
        cursor.close()
        conn.close()
        print('[Realtime] 实时天气表初始化完成')
    except Exception as e:
        print(f'[Realtime] 表初始化失败: {e}')


def _get_sparse_cities(cursor) -> set[str]:
    cursor.execute(
        """
        SELECT city FROM weather_data
        GROUP BY city
        HAVING COUNT(*) < %s
        """,
        (WEATHER_SPARSE_DAY_THRESHOLD,),
    )
    return {r['city'] for r in cursor.fetchall()}


def _get_global_latest_date(cursor):
    cursor.execute('SELECT MAX(date) AS latest_date FROM weather_data')
    row = cursor.fetchone()
    return row['latest_date'] if row else None


def _load_aqi_map(cursor, snapshot_date) -> dict:
    """同日空气质量，供城市实况列表 AQI 列展示。"""
    cursor.execute(
        """
        SELECT city, aqi, air_quality
        FROM air_quality_data
        WHERE date = %s
        """,
        (snapshot_date,),
    )
    return {r['city']: r for r in cursor.fetchall()}


def _attach_aqi(item: dict, aqi_map: dict) -> dict:
    aqi_row = aqi_map.get(item.get('city'), {})
    item['aqi'] = aqi_row.get('aqi')
    item['air_quality'] = aqi_row.get('air_quality')
    return item


def _enrich_list_with_aqi(data: list) -> list:
    """为实况列表附加同日 AQI（和风模式 realtime_weather 不含空气质量）。"""
    if not data:
        return data
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        latest_date = _get_global_latest_date(cursor)
        if not latest_date:
            cursor.close()
            conn.close()
            return data
        aqi_map = _load_aqi_map(cursor, latest_date)
        cursor.close()
        conn.close()
        for item in data:
            _attach_aqi(item, aqi_map)
    except Exception as e:
        print(f'[Realtime] AQI 附加失败: {e}')
    return data


def _row_is_valid_snapshot(row) -> bool:
    if not row:
        return False
    city = row.get('city')
    if city not in OVERLAP_CITIES:
        return False
    if row.get('max_temp') is None and row.get('min_temp') is None:
        return False
    if not (row.get('day_weather') or '').strip():
        return False
    return True


def fetch_history_snapshot(city=None):
    """从 weather_data 全局最新日读取快照，不调用和风 API。"""
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        latest_date = _get_global_latest_date(cursor)
        if not latest_date:
            cursor.close()
            conn.close()
            return [] if city is None else None

        sparse_cities = _get_sparse_cities(cursor)

        if city:
            if city in sparse_cities or city not in OVERLAP_CITIES:
                cursor.close()
                conn.close()
                return None
            cursor.execute(
                f"""
                {_HISTORY_SELECT}
                WHERE city = %s AND date = %s
                LIMIT 1
                """,
                (city, latest_date),
            )
            row = cursor.fetchone()
            aqi_map = _load_aqi_map(cursor, latest_date)
            cursor.close()
            conn.close()
            if not _row_is_valid_snapshot(row):
                return None
            result = _attach_aqi(enrich_history_row(row), aqi_map)
            result['snapshot_date'] = str(latest_date)
            return result

        cursor.execute(
            f"""
            {_HISTORY_SELECT}
            WHERE date = %s
            ORDER BY city
            """,
            (latest_date,),
        )
        rows = cursor.fetchall()
        aqi_map = _load_aqi_map(cursor, latest_date)
        cursor.close()
        conn.close()

        data = []
        for row in rows:
            if row['city'] in sparse_cities:
                continue
            if not _row_is_valid_snapshot(row):
                continue
            item = _attach_aqi(enrich_history_row(row), aqi_map)
            item['snapshot_date'] = str(latest_date)
            data.append(item)

        return data
    except Exception as e:
        print(f'[Realtime] 历史数据读取失败: {e}')
        return [] if city is None else None


def _history_snapshot_meta(data: list) -> dict:
    snapshot_date = data[0].get('snapshot_date') if data else None
    return {
        'snapshot_date': snapshot_date,
        'overlap_scope': len(OVERLAP_CITIES),
        'sparse_threshold_days': WEATHER_SPARSE_DAY_THRESHOLD,
    }


def fetch_city_realtime(city, location_id):
    """从和风天气获取单个城市实时天气"""
    if not QWEATHER_ENABLED:
        return None
    try:
        url = f'https://{QWEATHER_API_HOST}/v7/weather/now?location={location_id}&key={QWEATHER_API_KEY}&lang=zh'
        resp = requests.get(url, timeout=8)
        data = resp.json()
        if data.get('code') != '200':
            print(f'[Realtime] {city} API错误: {data.get("code")}')
            return None
        now = data['now']
        return {
            'city': city,
            'obs_time': now.get('obsTime', '').replace('T', ' ').replace('+08:00', ''),
            'temp': float(now.get('temp', 0)),
            'feels_like': float(now.get('feelsLike', 0)),
            'humidity': int(now.get('humidity', 0)),
            'precip': float(now.get('precip', 0)),
            'pressure': int(now.get('pressure', 0)),
            'vis': int(now.get('vis', 0)),
            'wind_dir': now.get('windDir', ''),
            'wind_scale': now.get('windScale', ''),
            'wind_speed': float(now.get('windSpeed', 0)),
            'weather_text': now.get('text', ''),
            'weather_icon': now.get('icon', ''),
            'source': 'qweather',
        }
    except Exception as e:
        print(f'[Realtime] {city} 请求异常: {e}')
        return None

def refresh_all_cities():
    """刷新所有城市实时数据（供定时任务调用）"""
    if not QWEATHER_ENABLED:
        print('[Realtime] 和风天气 API 已关闭，跳过刷新')
        return 0
    print(f'[Realtime] 开始刷新实时数据 {datetime.now().strftime("%H:%M:%S")}')
    success = 0
    try:
        conn = get_db()
        cursor = conn.cursor()
        for city, loc_id in CITY_LOCATION.items():
            d = fetch_city_realtime(city, loc_id)
            if not d:
                continue
            cursor.execute("""
                INSERT INTO realtime_weather
                  (city, obs_time, temp, feels_like, humidity, precip, pressure,
                   vis, wind_dir, wind_scale, wind_speed, weather_text, weather_icon)
                VALUES
                  (%(city)s, %(obs_time)s, %(temp)s, %(feels_like)s, %(humidity)s,
                   %(precip)s, %(pressure)s, %(vis)s, %(wind_dir)s, %(wind_scale)s,
                   %(wind_speed)s, %(weather_text)s, %(weather_icon)s)
                ON DUPLICATE KEY UPDATE
                  obs_time=VALUES(obs_time), temp=VALUES(temp),
                  feels_like=VALUES(feels_like), humidity=VALUES(humidity),
                  precip=VALUES(precip), pressure=VALUES(pressure),
                  vis=VALUES(vis), wind_dir=VALUES(wind_dir),
                  wind_scale=VALUES(wind_scale), wind_speed=VALUES(wind_speed),
                  weather_text=VALUES(weather_text), weather_icon=VALUES(weather_icon),
                  updated_at=CURRENT_TIMESTAMP
            """, d)
            success += 1
        cursor.close()
        conn.close()
        print(f'[Realtime] 刷新完成，成功 {success}/{len(CITY_LOCATION)} 个城市')
    except Exception as e:
        print(f'[Realtime] 刷新失败: {e}')
    return success

def probe_qweather(timeout=5):
    """探测和风天气：是否启用且可连通（用于系统状态面板）。"""
    if not QWEATHER_ENABLED:
        return {'enabled': False, 'ok': False}
    try:
        loc_id = CITY_LOCATION.get('北京') or next(iter(CITY_LOCATION.values()))
        url = (
            f'https://{QWEATHER_API_HOST}/v7/weather/now'
            f'?location={loc_id}&key={QWEATHER_API_KEY}&lang=zh'
        )
        resp = requests.get(url, timeout=timeout)
        data = resp.json()
        return {'enabled': True, 'ok': data.get('code') == '200'}
    except Exception:
        return {'enabled': True, 'ok': False}


# ---- API 路由 ----

@bp.route('/debug', methods=['GET'])
def debug_api():
    """调试：直接返回和风天气API原始响应"""
    if not QWEATHER_ENABLED:
        sample = fetch_history_snapshot('北京')
        return jsonify({
            'status': 'success',
            'qweather_enabled': False,
            'message': '和风天气 API 已关闭，当前使用 weather_data 全局最新日快照',
            'meta': _history_snapshot_meta(fetch_history_snapshot() or []),
            'sample': sample,
        })
    try:
        city = '北京'
        loc_id = CITY_LOCATION[city]
        url = f'https://{QWEATHER_API_HOST}/v7/weather/now?location={loc_id}&key={QWEATHER_API_KEY}&lang=zh'
        resp = requests.get(url, timeout=10)
        return jsonify({'status': 'success', 'api_url': url, 'api_response': resp.json(), 'http_code': resp.status_code})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)})

@bp.route('/now', methods=['GET'])
def get_realtime_all():
    """获取所有城市最新实时天气"""
    try:
        if not QWEATHER_ENABLED:
            data = fetch_history_snapshot()
            meta = _history_snapshot_meta(data)
            return jsonify({
                'status': 'success',
                'data': data,
                'count': len(data),
                'source': 'history',
                'snapshot_date': meta.get('snapshot_date'),
                'server_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            })

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT city, temp, feels_like, humidity, precip, pressure,
                   vis, wind_dir, wind_scale, wind_speed,
                   weather_text, weather_icon,
                   DATE_FORMAT(updated_at, '%Y-%m-%d %H:%i:%S') as updated_at
            FROM realtime_weather ORDER BY city
        """)
        data = cursor.fetchall()
        cursor.close()
        conn.close()
        if not data:
            refresh_all_cities()
            conn = get_db()
            cursor = conn.cursor(dictionary=True)
            cursor.execute('SELECT * FROM realtime_weather ORDER BY city')
            data = cursor.fetchall()
            cursor.close()
            conn.close()
        data = _enrich_list_with_aqi(data)
        return jsonify({'status': 'success', 'data': data,
                        'count': len(data),
                        'source': 'qweather',
                        'server_time': datetime.now().strftime('%Y-%m-%d %H:%M:%S')})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@bp.route('/refresh', methods=['POST'])
def manual_refresh():
    """手动触发刷新"""
    if not QWEATHER_ENABLED:
        data = fetch_history_snapshot()
        meta = _history_snapshot_meta(data)
        return jsonify({
            'status': 'success',
            'message': f'和风 API 已关闭，已返回 {len(data)} 个城市历史快照（{meta.get("snapshot_date")}）',
            'source': 'history',
            'snapshot_date': meta.get('snapshot_date'),
            'time': datetime.now().strftime('%H:%M:%S'),
        })
    try:
        count = refresh_all_cities()
        return jsonify({'status': 'success', 'message': f'已刷新 {count} 个城市', 'time': datetime.now().strftime('%H:%M:%S')})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@bp.route('/city/<city>', methods=['GET'])
def get_city_realtime(city):
    """获取单个城市实时天气（直接调API，最新）"""
    if not QWEATHER_ENABLED:
        d = fetch_history_snapshot(city)
        if not d:
            return jsonify({'status': 'error', 'message': '未找到该城市在最新日的有效历史数据'}), 404
        return jsonify({'status': 'success', 'data': d, 'source': 'history'})

    loc_id = CITY_LOCATION.get(city)
    if not loc_id:
        return jsonify({'status': 'error', 'message': '城市不支持'}), 404
    d = fetch_city_realtime(city, loc_id)
    if not d:
        return jsonify({'status': 'error', 'message': 'API请求失败'}), 500
    return jsonify({'status': 'success', 'data': d, 'source': 'qweather'})
