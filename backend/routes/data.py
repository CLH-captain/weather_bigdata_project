from flask import Blueprint, jsonify, request
import math
import mysql.connector
from datetime import datetime, timedelta
from config import DB_CONFIG, WEATHER_SPARSE_DAY_THRESHOLD
from utils.warning_rules import (
    TYPE_META,
    LEVEL_META,
    classify_weather_row,
    classify_air_row,
    build_warning_stats,
    sort_warnings,
    filter_warnings,
)

SPARSE_EXCLUDE_TABLES = frozenset({'weather_data', 'industry_index'})
EXCLUSION_REASON = '气象日级有效样本量不足，不予参评'

bp = Blueprint('data', __name__, url_prefix='/api/data')

def get_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    conn.set_charset_collation('utf8mb4')
    return conn


def _table_has_rows(cursor, table):
    try:
        cursor.execute(f'SELECT 1 FROM {table} LIMIT 1')
        return cursor.fetchone() is not None
    except Exception:
        return False


def _fetch_sparse_cities(cursor):
    cursor.execute(
        """
        SELECT city, COUNT(*) AS weather_days
        FROM weather_data
        GROUP BY city
        HAVING weather_days < %s
        ORDER BY weather_days, city
        """,
        (WEATHER_SPARSE_DAY_THRESHOLD,),
    )
    return [
        {
            'city': row['city'],
            'weather_days': int(row['weather_days']),
            'reason': EXCLUSION_REASON,
        }
        for row in cursor.fetchall()
    ]


def _parse_date_range(start, end, max_days=90):
    s = datetime.strptime(start[:10], '%Y-%m-%d').date()
    e = datetime.strptime(end[:10], '%Y-%m-%d').date()
    if e < s:
        s, e = e, s
    if (e - s).days > max_days:
        e = s + timedelta(days=max_days)
    return s, e


def _parse_date_range_open(start, end):
    s = datetime.strptime(start[:10], '%Y-%m-%d').date()
    e = datetime.strptime(end[:10], '%Y-%m-%d').date()
    if e < s:
        s, e = e, s
    return s, e


def _optional_date_bounds(start, end):
    """可选起止日期，返回 SQL 片段与参数（含首尾日）。"""
    if not start or not end:
        return '', []
    s, e = _parse_date_range_open(start, end)
    return ' AND date BETWEEN %s AND %s', [s, e]


def _pick_temp_granularity(span_days):
    """根据查询跨度（含首尾日）自动选择组距：月 / 日 / 小时。"""
    if span_days > 180:
        return 'month'
    if span_days > 30:
        return 'day'
    return 'hour'


def _humidity_from_dewpoint(temp_c, dew_c):
    """由气温与露点推算相对湿度（与 cleaning_utils 一致）。"""
    if temp_c is None or dew_c is None:
        return None
    a, b = 17.625, 243.04
    try:
        rh = 100.0 * math.exp((a * float(dew_c)) / (b + float(dew_c))) / math.exp(
            (a * float(temp_c)) / (b + float(temp_c))
        )
        return round(max(5.0, min(100.0, rh)), 1)
    except (OverflowError, ZeroDivisionError, ValueError):
        return None


def _resolve_temp_granularity(span_days, requested=None):
    """支持前端传入 gran 强制组距，非法值则回退自动规则。"""
    if requested in TEMP_GRANULARITY_LABELS:
        return requested
    return _pick_temp_granularity(span_days)


TEMP_GRANULARITY_LABELS = {
    'month': '按月',
    'day': '按日',
    'hour': '按小时',
}

# 1. 获取城市列表
@bp.route('/cities', methods=['GET'])
def get_cities():
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT DISTINCT city FROM weather_data ORDER BY city")
        data = [r['city'] for r in cursor.fetchall()]
        if not data:
            cursor.execute("SELECT DISTINCT city FROM ads_city_monthly_trend ORDER BY city")
            data = [r['city'] for r in cursor.fetchall()]
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/weather/sparse-cities', methods=['GET'])
def weather_sparse_cities():
    """原始气象爬取记录不足的城市（可视化图表仅供参考）。"""
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT city, COUNT(*) AS weather_days
            FROM weather_data
            GROUP BY city
            HAVING weather_days < %s
            ORDER BY weather_days
        """, (WEATHER_SPARSE_DAY_THRESHOLD,))
        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        return jsonify({
            'status': 'success',
            'threshold': WEATHER_SPARSE_DAY_THRESHOLD,
            'data': rows,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# 2. 天气趋势（按月均值）
@bp.route('/weather/trend', methods=['GET'])
def weather_trend():
    try:
        city = request.args.get('city', '上海')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT DATE_FORMAT(date, '%Y-%m') as month,
                   ROUND(AVG(max_temp),1) as avg_max,
                   ROUND(AVG(min_temp),1) as avg_min,
                   ROUND(AVG(COALESCE(avg_temp, (max_temp+min_temp)/2)),1) as avg_temp,
                   ROUND(AVG(humidity),1) as avg_humidity,
                   ROUND(SUM(precipitation),1) as total_precip
            FROM weather_data WHERE city=%s
            GROUP BY DATE_FORMAT(date, '%Y-%m') ORDER BY month
        """, (city,))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 3. 多城市温度对比（数据齐全城市，月/日/小时自动组距）
@bp.route('/weather/city-compare', methods=['GET'])
def city_temp_compare():
    try:
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        sparse_set = {r['city'] for r in _fetch_sparse_cities(cursor)}

        if start and end:
            s, e = _parse_date_range_open(start, end)
            span_days = (e - s).days + 1
        else:
            cursor.execute('SELECT MAX(date) AS md FROM weather_data')
            max_d = cursor.fetchone()['md']
            e = max_d
            s = e - timedelta(days=364)
            span_days = 365

        gran = _resolve_temp_granularity(span_days, request.args.get('gran', '').strip().lower())

        if gran == 'hour':
            if not _table_has_rows(cursor, 'weather_hourly'):
                gran = 'day'
            else:
                cursor.execute("""
                    SELECT city,
                           DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                           obs_time,
                           ROUND(temp_c, 1) AS avg_temp
                    FROM weather_hourly
                    WHERE obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
                    ORDER BY obs_time, city
                """, (s, e))
                rows = cursor.fetchall()
                data = [{
                    'city': r['city'],
                    'label': r['label'],
                    'avg_temp': float(r['avg_temp']) if r['avg_temp'] is not None else None,
                } for r in rows if r['city'] not in sparse_set]
                qualified = sorted({r['city'] for r in data})
                cursor.close()
                conn.close()
                return jsonify({
                    'status': 'success',
                    'granularity': gran,
                    'granularity_label': TEMP_GRANULARITY_LABELS[gran],
                    'start': str(s),
                    'end': str(e),
                    'span_days': span_days,
                    'data': data,
                    'qualified_cities': qualified,
                    'excluded_cities': sorted(sparse_set),
                    'sparse_threshold': WEATHER_SPARSE_DAY_THRESHOLD,
                })

        if gran == 'month':
            cursor.execute("""
                SELECT city, DATE_FORMAT(date, '%Y-%m') AS label,
                       ROUND(AVG(COALESCE(avg_temp, (max_temp + min_temp) / 2)), 1) AS avg_temp
                FROM weather_data
                WHERE date BETWEEN %s AND %s
                GROUP BY city, DATE_FORMAT(date, '%Y-%m')
                ORDER BY label, city
            """, (s, e))
        else:
            cursor.execute("""
                SELECT city, DATE_FORMAT(date, '%Y-%m-%d') AS label,
                       ROUND(COALESCE(avg_temp, (max_temp + min_temp) / 2), 1) AS avg_temp
                FROM weather_data
                WHERE date BETWEEN %s AND %s
                ORDER BY date, city
            """, (s, e))

        rows = cursor.fetchall()
        data = [{
            'city': r['city'],
            'label': r['label'],
            'avg_temp': float(r['avg_temp']) if r['avg_temp'] is not None else None,
        } for r in rows if r['city'] not in sparse_set]
        qualified = sorted({r['city'] for r in data})
        excluded = sorted(sparse_set & {r['city'] for r in rows})

        cursor.close()
        conn.close()
        return jsonify({
            'status': 'success',
            'granularity': gran,
            'granularity_label': TEMP_GRANULARITY_LABELS[gran],
            'start': str(s),
            'end': str(e),
            'span_days': span_days,
            'data': data,
            'qualified_cities': qualified,
            'excluded_cities': excluded,
            'sparse_threshold': WEATHER_SPARSE_DAY_THRESHOLD,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 4. 天气类型分布
@bp.route('/weather/type-distribution', methods=['GET'])
def weather_type_dist():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        date_clause, date_params = _optional_date_bounds(start, end)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT day_weather as weather_type, COUNT(*) as count
            FROM weather_data
            WHERE city=%s{date_clause}
              AND day_weather IS NOT NULL AND day_weather != ''
            GROUP BY day_weather ORDER BY count DESC LIMIT 10
        """, (city, *date_params))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 4b. 全局天气类型占比（大屏用，仅返回有数据的类型）
WEATHER_DIST_BUCKETS = {
    'storm': {'label': '暴雨', 'icon': '⛈️', 'color': '#6366f1'},
    'thunder': {'label': '雷雨', 'icon': '🌩️', 'color': '#8b5cf6'},
    'heavy_rain': {'label': '大雨', 'icon': '🌧️', 'color': '#0284c7'},
    'moderate_rain': {'label': '中雨', 'icon': '🌦️', 'color': '#06b6d4'},
    'light_rain': {'label': '小雨/阵雨', 'icon': '🌦️', 'color': '#22d3ee'},
    'sunny': {'label': '晴', 'icon': '☀️', 'color': '#f59e0b'},
    'cloudy': {'label': '多云', 'icon': '⛅', 'color': '#fbbf24'},
    'overcast': {'label': '阴', 'icon': '☁️', 'color': '#94a3b8'},
    'fog': {'label': '雾/霾', 'icon': '🌫️', 'color': '#64748b'},
    'snow': {'label': '雪', 'icon': '❄️', 'color': '#a5f3fc'},
}


def _classify_weather_dist_bucket(day_weather):
    w = (day_weather or '').strip()
    if not w:
        return None
    if '暴雨' in w or '大暴雨' in w or '特大暴雨' in w:
        return 'storm'
    if '雷' in w:
        return 'thunder'
    if '大雨' in w:
        return 'heavy_rain'
    if '中雨' in w:
        return 'moderate_rain'
    if '小雨' in w or '阵雨' in w or '雨' in w:
        return 'light_rain'
    if '雪' in w:
        return 'snow'
    if '雾' in w or '霾' in w:
        return 'fog'
    if '晴' in w and '云' not in w and '阴' not in w:
        return 'sunny'
    if '多云' in w or ('云' in w and '阴' not in w):
        return 'cloudy'
    if '阴' in w:
        return 'overcast'
    return None


@bp.route('/weather/type-summary', methods=['GET'])
def weather_type_summary():
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT day_weather, COUNT(*) AS count
            FROM weather_data
            WHERE day_weather IS NOT NULL AND day_weather != ''
            GROUP BY day_weather
        """)
        rows = cursor.fetchall()
        cursor.close()
        conn.close()

        counts = {key: 0 for key in WEATHER_DIST_BUCKETS}
        for row in rows:
            bucket = _classify_weather_dist_bucket(row['day_weather'])
            if bucket:
                counts[bucket] += int(row['count'])

        total = sum(counts.values()) or 1
        data = []
        for key, meta in WEATHER_DIST_BUCKETS.items():
            cnt = counts[key]
            if cnt <= 0:
                continue
            pct = round(cnt * 100 / total)
            data.append({
                'key': key,
                'label': meta['label'],
                'icon': meta['icon'],
                'color': meta['color'],
                'count': cnt,
                'pct': pct,
                'value': f'{pct}%',
            })
        data.sort(key=lambda x: x['count'], reverse=True)
        return jsonify({'status': 'success', 'data': data, 'total': total})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 5. 湿度热力图（按月按城市）
@bp.route('/weather/humidity-heatmap', methods=['GET'])
def humidity_heatmap():
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT city, MONTH(date) as month, ROUND(AVG(humidity),1) as avg_humidity
            FROM weather_data
            GROUP BY city, MONTH(date) ORDER BY city, month
        """)
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 6. 风向分布
@bp.route('/weather/wind-distribution', methods=['GET'])
def wind_distribution():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        date_clause, date_params = _optional_date_bounds(start, end)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT wind_direction, COUNT(*) as count
            FROM weather_data
            WHERE city=%s AND wind_direction != ''{date_clause}
            GROUP BY wind_direction ORDER BY count DESC LIMIT 16
        """, (city, *date_params))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 7. 降水量分析
@bp.route('/weather/precipitation', methods=['GET'])
def precipitation():
    try:
        city = request.args.get('city', '上海')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT DATE_FORMAT(date, '%Y-%m') as month,
                   ROUND(SUM(precipitation),1) as total,
                   ROUND(AVG(precipitation),2) as avg,
                   COUNT(CASE WHEN COALESCE(is_rainy, CASE WHEN precipitation > 0.1 THEN 1 ELSE 0 END) = 1 THEN 1 END) as rainy_days
            FROM weather_data WHERE city=%s
            GROUP BY DATE_FORMAT(date,'%Y-%m') ORDER BY month
        """, (city,))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 7b. 气象小时趋势（需先 import_warehouse_hourly.py）
@bp.route('/weather/hourly', methods=['GET'])
def weather_hourly():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        if not start or not end:
            return jsonify({'status': 'error', 'message': '请提供 start 与 end（YYYY-MM-DD）'}), 400
        s, e = _parse_date_range(start, end, max_days=31)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        if not _table_has_rows(cursor, 'weather_hourly'):
            cursor.close(); conn.close()
            return jsonify({'status': 'error', 'message': '小时数据未导入，请运行 import_warehouse_hourly.py --weather'}), 404
        cursor.execute("""
            SELECT DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                   obs_time, temp_c, precip_1h_mm, wind_speed_ms
            FROM weather_hourly
            WHERE city=%s AND obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
            ORDER BY obs_time
        """, (city, s, e))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data, 'city': city, 'start': str(s), 'end': str(e)})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# 7c. 气温时间序列（按查询跨度自动选择月/日/小时组距）
@bp.route('/weather/temp-series', methods=['GET'])
def weather_temp_series():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        if not start or not end:
            return jsonify({'status': 'error', 'message': '请提供 start 与 end（YYYY-MM-DD）'}), 400

        s, e = _parse_date_range_open(start, end)
        span_days = (e - s).days + 1
        gran = _resolve_temp_granularity(span_days, request.args.get('gran', '').strip().lower())

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if gran == 'hour':
            if not _table_has_rows(cursor, 'weather_hourly'):
                gran = 'day'
            else:
                cursor.execute("""
                    SELECT DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                           obs_time,
                           ROUND(temp_c, 1) AS temp
                    FROM weather_hourly
                    WHERE city=%s AND obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
                    ORDER BY obs_time
                """, (city, s, e))
                rows = cursor.fetchall()
                cursor.close()
                conn.close()
                data = [{
                    'label': r['label'],
                    'date': r['obs_time'].strftime('%Y-%m-%d %H:%M:%S') if r['obs_time'] else None,
                    'temp': float(r['temp']) if r['temp'] is not None else None,
                } for r in rows]
                return jsonify({
                    'status': 'success',
                    'city': city,
                    'start': str(s),
                    'end': str(e),
                    'span_days': span_days,
                    'granularity': gran,
                    'granularity_label': TEMP_GRANULARITY_LABELS[gran],
                    'series_mode': 'single',
                    'data': data,
                })

        if gran == 'month':
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m') AS label,
                       MIN(date) AS point_date,
                       ROUND(AVG(max_temp), 1) AS max_temp,
                       ROUND(AVG(min_temp), 1) AS min_temp,
                       ROUND(AVG(COALESCE(avg_temp, (max_temp + min_temp) / 2)), 1) AS avg_temp
                FROM weather_data
                WHERE city=%s AND date BETWEEN %s AND %s
                GROUP BY DATE_FORMAT(date, '%Y-%m')
                ORDER BY label
            """, (city, s, e))
        else:
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m-%d') AS label,
                       date AS point_date,
                       ROUND(max_temp, 1) AS max_temp,
                       ROUND(min_temp, 1) AS min_temp,
                       ROUND(COALESCE(avg_temp, (max_temp + min_temp) / 2), 1) AS avg_temp
                FROM weather_data
                WHERE city=%s AND date BETWEEN %s AND %s
                ORDER BY date
            """, (city, s, e))

        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        data = [{
            'label': r['label'],
            'date': r['point_date'].strftime('%Y-%m-%d') if r.get('point_date') else r['label'],
            'max_temp': float(r['max_temp']) if r['max_temp'] is not None else None,
            'min_temp': float(r['min_temp']) if r['min_temp'] is not None else None,
            'avg_temp': float(r['avg_temp']) if r['avg_temp'] is not None else None,
        } for r in rows]

        return jsonify({
            'status': 'success',
            'city': city,
            'start': str(s),
            'end': str(e),
            'span_days': span_days,
            'granularity': gran,
            'granularity_label': TEMP_GRANULARITY_LABELS[gran],
            'series_mode': 'band',
            'data': data,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# 7d. 降水量时间序列（月/日/小时自动组距）
@bp.route('/weather/precip-series', methods=['GET'])
def weather_precip_series():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        if not start or not end:
            return jsonify({'status': 'error', 'message': '请提供 start 与 end（YYYY-MM-DD）'}), 400

        s, e = _parse_date_range_open(start, end)
        span_days = (e - s).days + 1
        gran = _resolve_temp_granularity(span_days, request.args.get('gran', '').strip().lower())

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if gran == 'hour':
            if not _table_has_rows(cursor, 'weather_hourly'):
                gran = 'day'
            else:
                cursor.execute("""
                    SELECT DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                           obs_time,
                           ROUND(COALESCE(precip_1h_mm, 0), 2) AS value
                    FROM weather_hourly
                    WHERE city=%s AND obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
                    ORDER BY obs_time
                """, (city, s, e))
                rows = cursor.fetchall()
                cursor.close()
                conn.close()
                data = [{
                    'label': r['label'],
                    'date': r['obs_time'].strftime('%Y-%m-%d %H:%M:%S') if r['obs_time'] else None,
                    'value': float(r['value']) if r['value'] is not None else 0.0,
                } for r in rows]
                return jsonify({
                    'status': 'success',
                    'city': city,
                    'start': str(s),
                    'end': str(e),
                    'span_days': span_days,
                    'granularity': gran,
                    'granularity_label': TEMP_GRANULARITY_LABELS[gran],
                    'series_mode': 'single',
                    'unit': 'mm',
                    'data': data,
                })

        if gran == 'month':
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m') AS label,
                       MIN(date) AS point_date,
                       ROUND(SUM(precipitation), 1) AS value
                FROM weather_data
                WHERE city=%s AND date BETWEEN %s AND %s
                GROUP BY DATE_FORMAT(date, '%Y-%m')
                ORDER BY label
            """, (city, s, e))
        else:
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m-%d') AS label,
                       date AS point_date,
                       ROUND(COALESCE(precipitation, 0), 1) AS value
                FROM weather_data
                WHERE city=%s AND date BETWEEN %s AND %s
                ORDER BY date
            """, (city, s, e))

        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        data = [{
            'label': r['label'],
            'date': r['point_date'].strftime('%Y-%m-%d') if r.get('point_date') else r['label'],
            'value': float(r['value']) if r['value'] is not None else 0.0,
        } for r in rows]

        return jsonify({
            'status': 'success',
            'city': city,
            'start': str(s),
            'end': str(e),
            'span_days': span_days,
            'granularity': gran,
            'granularity_label': TEMP_GRANULARITY_LABELS[gran],
            'series_mode': 'single',
            'unit': 'mm',
            'data': data,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


# 7e. 湿度时间序列（月/日/小时；小时级由 temp_c + dew_point_c 推算）
@bp.route('/weather/humidity-series', methods=['GET'])
def weather_humidity_series():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        if not start or not end:
            return jsonify({'status': 'error', 'message': '请提供 start 与 end（YYYY-MM-DD）'}), 400

        s, e = _parse_date_range_open(start, end)
        span_days = (e - s).days + 1
        gran = _resolve_temp_granularity(span_days, request.args.get('gran', '').strip().lower())

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if gran == 'hour':
            if not _table_has_rows(cursor, 'weather_hourly'):
                gran = 'day'
            else:
                cursor.execute("""
                    SELECT DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                           obs_time, temp_c, dew_point_c
                    FROM weather_hourly
                    WHERE city=%s AND obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
                    ORDER BY obs_time
                """, (city, s, e))
                rows = cursor.fetchall()
                cursor.close()
                conn.close()
                data = []
                for r in rows:
                    hum = _humidity_from_dewpoint(r.get('temp_c'), r.get('dew_point_c'))
                    data.append({
                        'label': r['label'],
                        'date': r['obs_time'].strftime('%Y-%m-%d %H:%M:%S') if r['obs_time'] else None,
                        'value': hum,
                    })
                return jsonify({
                    'status': 'success',
                    'city': city,
                    'start': str(s),
                    'end': str(e),
                    'span_days': span_days,
                    'granularity': gran,
                    'granularity_label': TEMP_GRANULARITY_LABELS[gran],
                    'series_mode': 'single',
                    'unit': '%',
                    'data': data,
                })

        if gran == 'month':
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m') AS label,
                       MIN(date) AS point_date,
                       ROUND(AVG(humidity), 1) AS value
                FROM weather_data
                WHERE city=%s AND date BETWEEN %s AND %s
                GROUP BY DATE_FORMAT(date, '%Y-%m')
                ORDER BY label
            """, (city, s, e))
        else:
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m-%d') AS label,
                       date AS point_date,
                       ROUND(humidity, 1) AS value
                FROM weather_data
                WHERE city=%s AND date BETWEEN %s AND %s
                ORDER BY date
            """, (city, s, e))

        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        data = [{
            'label': r['label'],
            'date': r['point_date'].strftime('%Y-%m-%d') if r.get('point_date') else r['label'],
            'value': float(r['value']) if r['value'] is not None else None,
        } for r in rows]

        return jsonify({
            'status': 'success',
            'city': city,
            'start': str(s),
            'end': str(e),
            'span_days': span_days,
            'granularity': gran,
            'granularity_label': TEMP_GRANULARITY_LABELS[gran],
            'series_mode': 'single',
            'unit': '%',
            'data': data,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/air/meta', methods=['GET'])
def air_meta():
    """空气质量日级/小时级数据覆盖范围。"""
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute('SELECT date FROM air_quality_data ORDER BY date ASC LIMIT 1')
        row_min = cursor.fetchone() or {}
        cursor.execute('SELECT date FROM air_quality_data ORDER BY date DESC LIMIT 1')
        row_max = cursor.fetchone() or {}
        cursor.execute('SELECT COUNT(DISTINCT city) AS city_cnt FROM air_quality_data')
        daily = cursor.fetchone() or {}
        daily_from = row_min.get('date')
        daily_to = row_max.get('date')
        hourly_from = hourly_to = None
        has_hourly = _table_has_rows(cursor, 'air_hourly')
        if has_hourly:
            # 数据补全后 air_hourly 达千万行，全表 MIN/MAX 极慢；日级范围已足够页面初始化
            hourly_from = daily_from
            hourly_to = daily_to
        cursor.close()
        conn.close()
        return jsonify({
            'status': 'success',
            'data': {
                'date_from': str(daily_from) if daily_from else '',
                'date_to': str(daily_to) if daily_to else '',
                'city_count': daily.get('city_cnt') or 0,
                'has_hourly': has_hourly,
                'hourly_date_from': str(hourly_from) if hourly_from else '',
                'hourly_date_to': str(hourly_to) if hourly_to else '',
            },
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/air/hourly', methods=['GET'])
def air_hourly():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        if not start or not end:
            return jsonify({'status': 'error', 'message': '请提供 start 与 end（YYYY-MM-DD）'}), 400
        s, e = _parse_date_range(start, end, max_days=31)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        if not _table_has_rows(cursor, 'air_hourly'):
            cursor.close(); conn.close()
            return jsonify({'status': 'error', 'message': '小时数据未导入，请运行 import_warehouse_hourly.py'}), 404
        cursor.execute("""
            SELECT DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                   obs_time, aqi, air_quality, pm25, pm10, no2, so2, co, o3
            FROM air_hourly
            WHERE city=%s AND obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
            ORDER BY obs_time
        """, (city, s, e))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data, 'city': city, 'start': str(s), 'end': str(e)})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 8. 空气质量趋势（兼容旧接口，建议改用 /air/trend-series）
@bp.route('/air/trend', methods=['GET'])
def air_trend():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        bounds_sql, bounds_params = _optional_date_bounds(start, end)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT DATE_FORMAT(date, '%Y-%m') as month,
                   ROUND(AVG(aqi),1) as avg_aqi,
                   ROUND(AVG(pm25),1) as avg_pm25,
                   ROUND(AVG(pm10),1) as avg_pm10,
                   ROUND(AVG(no2),1) as avg_no2,
                   ROUND(AVG(so2),1) as avg_so2,
                   ROUND(AVG(co),2) as avg_co,
                   ROUND(AVG(o3),1) as avg_o3
            FROM air_quality_data WHERE city=%s{bounds_sql}
            GROUP BY DATE_FORMAT(date,'%Y-%m') ORDER BY month
        """, (city, *bounds_params))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


@bp.route('/air/trend-series', methods=['GET'])
def air_trend_series():
    """AQI 及污染物时间序列（月 / 日 / 小时自动组距）。"""
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        if not start or not end:
            return jsonify({'status': 'error', 'message': '请提供 start 与 end（YYYY-MM-DD）'}), 400

        s, e = _parse_date_range_open(start, end)
        span_days = (e - s).days + 1
        gran = _resolve_temp_granularity(span_days, request.args.get('gran', '').strip().lower())

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if gran == 'hour':
            if not _table_has_rows(cursor, 'air_hourly'):
                gran = 'day'
            else:
                cursor.execute("""
                    SELECT DATE_FORMAT(obs_time, '%Y-%m-%d %H:00') AS label,
                           obs_time,
                           ROUND(aqi, 1) AS aqi,
                           ROUND(pm25, 1) AS pm25,
                           ROUND(pm10, 1) AS pm10,
                           ROUND(no2, 1) AS no2,
                           ROUND(so2, 1) AS so2,
                           ROUND(co, 2) AS co,
                           ROUND(o3, 1) AS o3
                    FROM air_hourly
                    WHERE city=%s AND obs_time >= %s AND obs_time < DATE_ADD(%s, INTERVAL 1 DAY)
                    ORDER BY obs_time
                """, (city, s, e))
                rows = cursor.fetchall()
                cursor.close()
                conn.close()
                data = [{
                    'label': r['label'],
                    'aqi': float(r['aqi']) if r['aqi'] is not None else None,
                    'pm25': float(r['pm25']) if r['pm25'] is not None else None,
                    'pm10': float(r['pm10']) if r['pm10'] is not None else None,
                    'no2': float(r['no2']) if r['no2'] is not None else None,
                    'so2': float(r['so2']) if r['so2'] is not None else None,
                    'co': float(r['co']) if r['co'] is not None else None,
                    'o3': float(r['o3']) if r['o3'] is not None else None,
                } for r in rows]
                return jsonify({
                    'status': 'success',
                    'city': city,
                    'start': str(s),
                    'end': str(e),
                    'span_days': span_days,
                    'granularity': gran,
                    'granularity_label': TEMP_GRANULARITY_LABELS[gran],
                    'data': data,
                })

        if gran == 'month':
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m') AS label,
                       ROUND(AVG(aqi), 1) AS aqi,
                       ROUND(AVG(pm25), 1) AS pm25,
                       ROUND(AVG(pm10), 1) AS pm10,
                       ROUND(AVG(no2), 1) AS no2,
                       ROUND(AVG(so2), 1) AS so2,
                       ROUND(AVG(co), 2) AS co,
                       ROUND(AVG(o3), 1) AS o3
                FROM air_quality_data
                WHERE city=%s AND date BETWEEN %s AND %s
                GROUP BY DATE_FORMAT(date, '%Y-%m')
                ORDER BY label
            """, (city, s, e))
        else:
            cursor.execute("""
                SELECT DATE_FORMAT(date, '%Y-%m-%d') AS label,
                       ROUND(aqi, 1) AS aqi,
                       ROUND(pm25, 1) AS pm25,
                       ROUND(pm10, 1) AS pm10,
                       ROUND(no2, 1) AS no2,
                       ROUND(so2, 1) AS so2,
                       ROUND(co, 2) AS co,
                       ROUND(o3, 1) AS o3
                FROM air_quality_data
                WHERE city=%s AND date BETWEEN %s AND %s
                ORDER BY date
            """, (city, s, e))

        rows = cursor.fetchall()
        cursor.close()
        conn.close()
        data = [{
            'label': r['label'],
            'aqi': float(r['aqi']) if r['aqi'] is not None else None,
            'pm25': float(r['pm25']) if r['pm25'] is not None else None,
            'pm10': float(r['pm10']) if r['pm10'] is not None else None,
            'no2': float(r['no2']) if r['no2'] is not None else None,
            'so2': float(r['so2']) if r['so2'] is not None else None,
            'co': float(r['co']) if r['co'] is not None else None,
            'o3': float(r['o3']) if r['o3'] is not None else None,
        } for r in rows]

        return jsonify({
            'status': 'success',
            'city': city,
            'start': str(s),
            'end': str(e),
            'span_days': span_days,
            'granularity': gran,
            'granularity_label': TEMP_GRANULARITY_LABELS[gran],
            'data': data,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 9. 空气质量等级分布
@bp.route('/air/level-distribution', methods=['GET'])
def air_level_dist():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        bounds_sql, bounds_params = _optional_date_bounds(start, end)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT air_quality as level, COUNT(*) as count
            FROM air_quality_data WHERE city=%s{bounds_sql}
            GROUP BY air_quality ORDER BY count DESC
        """, (city, *bounds_params))
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 10. 污染物对比（多城市）
@bp.route('/air/pollutant-compare', methods=['GET'])
def pollutant_compare():
    try:
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        bounds_sql, bounds_params = _optional_date_bounds(start, end)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT city,
                   ROUND(AVG(aqi), 1) as avg_aqi,
                   ROUND(AVG(pm25), 1) as avg_pm25,
                   ROUND(AVG(pm10), 1) as avg_pm10,
                   ROUND(AVG(no2), 1) as avg_no2,
                   ROUND(AVG(so2), 1) as avg_so2,
                   ROUND(AVG(co), 2) as avg_co,
                   ROUND(AVG(o3), 1) as avg_o3
            FROM air_quality_data
            WHERE 1=1{bounds_sql}
            GROUP BY city ORDER BY city ASC
        """, bounds_params)
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 11. AQI城市排名
@bp.route('/air/city-rank', methods=['GET'])
def aqi_city_rank():
    try:
        start = request.args.get('start', '')
        end = request.args.get('end', '')
        bounds_sql, bounds_params = _optional_date_bounds(start, end)
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute(f"""
            SELECT city, ROUND(AVG(aqi),1) as avg_aqi,
                   MIN(aqi) as min_aqi, MAX(aqi) as max_aqi
            FROM air_quality_data
            WHERE 1=1{bounds_sql}
            GROUP BY city ORDER BY avg_aqi ASC
        """, bounds_params)
        data = cursor.fetchall()
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 12. 行业指数趋势（支持月/日粒度与日期范围）
@bp.route('/industry/trend', methods=['GET'])
def industry_trend():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '').strip()[:10]
        end = request.args.get('end', '').strip()[:10]
        gran = request.args.get('gran', 'month').strip().lower()
        if gran not in ('month', 'day'):
            gran = 'month'

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        where_parts = ['city=%s']
        params = [city]
        if start:
            where_parts.append('date >= %s')
            params.append(start)
        if end:
            where_parts.append('date <= %s')
            params.append(end)
        where_sql = ' AND '.join(where_parts)

        if gran == 'day':
            cursor.execute(
                """
                SELECT DATE_FORMAT(date, '%Y-%m-%d') AS date,
                       ROUND(agriculture_index, 1) AS agriculture,
                       ROUND(aviation_index, 1) AS aviation,
                       ROUND(disaster_risk_index, 1) AS disaster
                FROM industry_index
                WHERE """
                + where_sql
                + """
                ORDER BY date
                """,
                params,
            )
        else:
            cursor.execute(
                """
                SELECT DATE_FORMAT(date, '%Y-%m') AS month,
                       ROUND(AVG(agriculture_index), 1) AS agriculture,
                       ROUND(AVG(aviation_index), 1) AS aviation,
                       ROUND(AVG(disaster_risk_index), 1) AS disaster
                FROM industry_index
                WHERE """
                + where_sql
                + """
                GROUP BY DATE_FORMAT(date, '%Y-%m')
                ORDER BY month
                """,
                params,
            )

        data = cursor.fetchall()
        cursor.execute(
            f"SELECT MIN(date) AS date_from, MAX(date) AS date_to, COUNT(*) AS total "
            f"FROM industry_index WHERE city=%s",
            (city,),
        )
        meta = cursor.fetchone()
        cursor.close()
        conn.close()

        if meta.get('date_from'):
            meta['date_from'] = str(meta['date_from'])
        if meta.get('date_to'):
            meta['date_to'] = str(meta['date_to'])

        return jsonify({
            'status': 'success',
            'granularity': gran,
            'city': city,
            'start': start,
            'end': end,
            'meta': meta,
            'data': data,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 13. 行业指数城市对比（雷达图，可选日期范围）
@bp.route('/industry/radar', methods=['GET'])
def industry_radar():
    try:
        start = request.args.get('start', '').strip()[:10]
        end = request.args.get('end', '').strip()[:10]

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        where_parts = ['1=1']
        params = []
        if start:
            where_parts.append('date >= %s')
            params.append(start)
        if end:
            where_parts.append('date <= %s')
            params.append(end)
        where_sql = ' AND '.join(where_parts)

        sparse_set = {r['city'] for r in _fetch_sparse_cities(cursor)}

        cursor.execute(
            """
            SELECT city,
                   ROUND(AVG(agriculture_index), 1) AS agriculture,
                   ROUND(AVG(aviation_index), 1) AS aviation,
                   ROUND(AVG(disaster_risk_index), 1) AS disaster,
                   COUNT(*) AS days
            FROM industry_index
            WHERE """
            + where_sql
            + """
            GROUP BY city
            ORDER BY city
            """,
            params,
        )
        data = [r for r in cursor.fetchall() if r['city'] not in sparse_set]
        cursor.close()
        conn.close()
        return jsonify({'status': 'success', 'start': start, 'end': end, 'data': data})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 14. 自定义月度城市排名
@bp.route('/custom-rank', methods=['GET'])
def custom_rank():
    try:
        month = request.args.get('month')
        metric = request.args.get('metric', 'aqi')
        limit = request.args.get('limit', 10, type=int)
        offset = request.args.get('offset', 0, type=int)

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        if not month:
            cursor.execute("SELECT DATE_FORMAT(MAX(date), '%Y-%m') AS latest_month FROM weather_data")
            row = cursor.fetchone()
            month = row['latest_month'] if row and row['latest_month'] else None
            if not month:
                cursor.execute("SELECT MAX(stat_month) AS latest_month FROM ads_city_monthly_trend")
                row = cursor.fetchone()
                month = row['latest_month'] if row and row['latest_month'] else datetime.now().strftime('%Y-%m')

        metric_map = {
            # 空气质量
            'aqi': {'table': 'air_quality_data', 'field': 'aqi', 'label': 'AQI月均值', 'unit': '', 'order': 'ASC'},
            'pm25': {'table': 'air_quality_data', 'field': 'pm25', 'label': 'PM2.5月均值', 'unit': 'μg/m³', 'order': 'ASC'},
            'pm10': {'table': 'air_quality_data', 'field': 'pm10', 'label': 'PM10月均值', 'unit': 'μg/m³', 'order': 'ASC'},
            'no2': {'table': 'air_quality_data', 'field': 'no2', 'label': 'NO₂月均值', 'unit': 'μg/m³', 'order': 'ASC'},
            'so2': {'table': 'air_quality_data', 'field': 'so2', 'label': 'SO₂月均值', 'unit': 'μg/m³', 'order': 'ASC'},
            'co': {'table': 'air_quality_data', 'field': 'co', 'label': 'CO月均值', 'unit': 'mg/m³', 'order': 'ASC', 'decimals': 2},
            'o3': {'table': 'air_quality_data', 'field': 'o3', 'label': 'O₃月均值', 'unit': 'μg/m³', 'order': 'ASC'},
            # 天气要素
            'max_temp': {'table': 'weather_data', 'field': 'max_temp', 'label': '月均最高温', 'unit': '°C', 'order': 'DESC'},
            'min_temp': {'table': 'weather_data', 'field': 'min_temp', 'label': '月均最低温', 'unit': '°C', 'order': 'ASC'},
            'avg_temp': {'table': 'weather_data', 'field': 'avg_temp', 'label': '月均气温', 'unit': '°C', 'order': 'DESC'},
            'humidity': {'table': 'weather_data', 'field': 'humidity', 'label': '月均湿度', 'unit': '%', 'order': 'DESC'},
            'precipitation': {'table': 'weather_data', 'field': 'precipitation', 'label': '月累计降雨量', 'unit': 'mm', 'order': 'DESC', 'aggregate': 'SUM'},
            'rainy_days': {'table': 'weather_data', 'field': 'is_rainy', 'label': '月降雨日数', 'unit': '天', 'order': 'DESC', 'aggregate': 'SUM'},
            'wind_speed': {
                'table': 'weather_data',
                'field': 'wind_speed_ms',
                'label': '月均风速',
                'unit': 'km/h',
                'order': 'DESC',
                'expr': 'ROUND(AVG(wind_speed_ms) * 3.6, 1)',
            },
            'pressure': {'table': 'weather_data', 'field': 'pressure_hpa', 'label': '月均气压', 'unit': 'hPa', 'order': 'DESC'},
            # 行业指数
            'agriculture_index': {'table': 'industry_index', 'field': 'agriculture_index', 'label': '农业气象指数', 'unit': '分', 'order': 'DESC'},
            'aviation_index': {'table': 'industry_index', 'field': 'aviation_index', 'label': '航空适宜指数', 'unit': '分', 'order': 'DESC'},
            'disaster_risk_index': {'table': 'industry_index', 'field': 'disaster_risk_index', 'label': '灾害风险指数', 'unit': '分', 'order': 'DESC'},
        }

        limit = max(1, min(limit, 50))
        offset = max(0, min(offset, 49))
        conf = metric_map.get(metric, metric_map['aqi'])
        aggregate = conf.get('aggregate', 'AVG')

        if metric == 'max_temp' and conf['table'] == 'weather_data':
            cursor.execute('SELECT COUNT(*) AS cnt FROM weather_data')
            if cursor.fetchone()['cnt'] == 0:
                excluded_cities = _fetch_sparse_cities(cursor)
                city_filter_sql = ''
                city_filter_params = []
                if excluded_cities:
                    placeholders = ','.join(['%s'] * len(excluded_cities))
                    city_filter_sql = f' AND city NOT IN ({placeholders})'
                    city_filter_params = [item['city'] for item in excluded_cities]
                cursor.execute(f"""
                    SELECT city, avg_max_temp AS metric_value, record_days AS record_count
                    FROM ads_city_monthly_trend
                    WHERE stat_month = %s AND avg_max_temp IS NOT NULL{city_filter_sql}
                    ORDER BY avg_max_temp DESC, city ASC
                    LIMIT %s OFFSET %s
                """, (month, *city_filter_params, limit, offset))
                data = cursor.fetchall()
                cursor.close(); conn.close()
                return jsonify({
                    'status': 'success', 'data': data, 'month': month, 'metric': metric,
                    'metric_label': '月均最高温', 'unit': '°C', 'order': 'DESC',
                    'offset': offset, 'limit': limit,
                    'excluded_cities': excluded_cities,
                    'sparse_threshold': WEATHER_SPARSE_DAY_THRESHOLD,
                    'exclusion_reason': EXCLUSION_REASON if excluded_cities else '',
                })

        excluded_cities = []
        city_filter_sql = ''
        city_filter_params = []
        if conf['table'] in SPARSE_EXCLUDE_TABLES:
            excluded_cities = _fetch_sparse_cities(cursor)
            if excluded_cities:
                placeholders = ','.join(['%s'] * len(excluded_cities))
                city_filter_sql = f' AND city NOT IN ({placeholders})'
                city_filter_params = [item['city'] for item in excluded_cities]

        decimals = conf.get('decimals', 1)
        metric_expr = conf.get('expr') or f'ROUND({aggregate}({conf["field"]}), {decimals})'
        query = f"""
            SELECT city,
                   {metric_expr} AS metric_value,
                   COUNT(*) AS record_count
            FROM {conf['table']}
            WHERE DATE_FORMAT(date, '%Y-%m') = %s{city_filter_sql}
            GROUP BY city
            HAVING metric_value IS NOT NULL
            ORDER BY metric_value {conf['order']}, city ASC
            LIMIT %s OFFSET %s
        """
        cursor.execute(query, (month, *city_filter_params, limit, offset))
        data = cursor.fetchall()
        cursor.close(); conn.close()

        return jsonify({
            'status': 'success',
            'data': data,
            'month': month,
            'metric': metric,
            'metric_label': conf['label'],
            'unit': conf['unit'],
            'order': conf['order'],
            'offset': offset,
            'limit': limit,
            'excluded_cities': excluded_cities,
            'sparse_threshold': WEATHER_SPARSE_DAY_THRESHOLD,
            'exclusion_reason': EXCLUSION_REASON if excluded_cities else '',
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 15. 数据概览统计
@bp.route('/overview', methods=['GET'])
def overview():
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute('SELECT COUNT(*) AS cnt FROM weather_data')
        mysql_weather = cursor.fetchone()['cnt']
        cursor.execute('SELECT COUNT(*) AS cnt FROM air_quality_data')
        mysql_air = cursor.fetchone()['cnt']
        cursor.execute('SELECT COUNT(DISTINCT city) AS cnt FROM weather_data')
        city_cnt = cursor.fetchone()['cnt']
        cursor.execute('SELECT MIN(date) AS min_d, MAX(date) AS max_d FROM weather_data')
        date_range = cursor.fetchone()

        ads_counts = {}
        for key, table in (
            ('train_features', 'ads_weather_train_features'),
            ('extreme_events', 'ads_extreme_events'),
            ('monthly_trend', 'ads_city_monthly_trend'),
        ):
            try:
                cursor.execute(f'SELECT COUNT(*) AS cnt FROM {table}')
                ads_counts[key] = cursor.fetchone()['cnt']
            except Exception:
                ads_counts[key] = 0

        if city_cnt == 0:
            cursor.execute('SELECT COUNT(DISTINCT city) AS cnt FROM ads_city_monthly_trend')
            city_cnt = cursor.fetchone()['cnt']
        if not date_range or not date_range['min_d']:
            cursor.execute(
                'SELECT MIN(feature_date) AS min_d, MAX(feature_date) AS max_d '
                'FROM ads_weather_train_features'
            )
            date_range = cursor.fetchone()

        min_d = date_range['min_d'] if date_range else None
        max_d = date_range['max_d'] if date_range else None
        data_years = 0
        if min_d and max_d:
            data_years = max(1, max_d.year - min_d.year + 1)

        cursor.close()
        conn.close()

        # HDFS 全量规模（Hive/Spark 分析用，见 bigdata/README.md）
        hdfs_air_hourly = 31_650_000
        hdfs_volume_gb = 4.6
        mysql_total = mysql_weather + mysql_air

        return jsonify({'status': 'success', 'data': {
            'weather_count': mysql_weather,
            'air_count': mysql_air,
            'mysql_total': mysql_total,
            'city_count': city_cnt,
            'date_from': str(min_d) if min_d else '',
            'date_to': str(max_d) if max_d else '',
            'data_years': data_years,
            'data_volume_label': f'{hdfs_air_hourly // 10000}万+',
            'hdfs_air_hourly': hdfs_air_hourly,
            'hdfs_volume_gb': hdfs_volume_gb,
            'bigdata_train_features': ads_counts.get('train_features', 0),
            'bigdata_extreme_events': ads_counts.get('extreme_events', 0),
            'bigdata_monthly_trend': ads_counts.get('monthly_trend', 0),
            'viz_source': 'mysql_subset',
            'hdfs_source': 'hive_spark_full',
        }})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500


def _distinct_months(cursor, table):
    cursor.execute(
        f"""
        SELECT DISTINCT DATE_FORMAT(date, '%Y-%m') AS month
        FROM {table}
        WHERE date IS NOT NULL
        ORDER BY month DESC
        """
    )
    return [r['month'] for r in cursor.fetchall() if r['month']]


@bp.route('/available-months', methods=['GET'])
def available_months():
    """返回各数据源可选月份（排名/筛选用，含分类维度）"""
    try:
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        weather = _distinct_months(cursor, 'weather_data')
        air = _distinct_months(cursor, 'air_quality_data')
        industry = _distinct_months(cursor, 'industry_index')
        all_months = sorted(set(weather + air + industry), reverse=True)
        if not all_months:
            cursor.execute("""
                SELECT DISTINCT stat_month AS month
                FROM ads_city_monthly_trend
                WHERE stat_month IS NOT NULL
                ORDER BY stat_month DESC
            """)
            all_months = [r['month'] for r in cursor.fetchall() if r['month']]
            weather = list(all_months)
        cursor.close()
        conn.close()
        return jsonify({
            'status': 'success',
            'data': all_months,
            'by_source': {
                'weather': weather,
                'air': air,
                'industry': industry,
            },
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 15. 预警中心（历史 MySQL 多源融合；未来预测占位）
@bp.route('/warnings', methods=['GET'])
def get_warnings():
    try:
        mode = request.args.get('mode', 'history')
        if mode == 'forecast':
            from services.fed_stgnn_service import build_forecast_warnings, get_meta, service_ok

            if not service_ok():
                return jsonify({
                    'status': 'error',
                    'mode': 'forecast',
                    'message': 'Fed_STGNN 预测文件未就绪，请先运行 ml/run_fed_stgnn.py',
                }), 503

            city = request.args.get('city', '').strip()
            warning_type = request.args.get('type', '').strip()
            level = request.args.get('level', '').strip()
            start = request.args.get('start', '').strip()
            end = request.args.get('end', '').strip()
            page = max(int(request.args.get('page', 1)), 1)
            page_size = min(max(int(request.args.get('page_size', 15)), 1), 50)
            raw_limit = request.args.get('limit')
            limit = min(max(int(raw_limit), 1), 500) if raw_limit is not None else None

            result = build_forecast_warnings(
                city=city, warning_type=warning_type, level=level,
                start=start, end=end, page=page, page_size=page_size, limit=limit,
            )
            meta = get_meta()
            type_options = [{'value': k, 'label': v['label']} for k, v in TYPE_META.items()]
            level_options = [{'value': k, 'label': v['label']} for k, v in LEVEL_META.items()]

            return jsonify({
                'status': 'success',
                'mode': 'forecast',
                'data': result['items'],
                'stats': result['stats'],
                'total': result['total'],
                'pagination': result['pagination'],
                'pred_date_range': result['pred_date_range'],
                'model': 'Fed_STGNN',
                'tech_note': '预测预警：Fed_STGNN 气象/空气 h1 预测 → warning_rules 规则引擎',
                'fed_stgnn_meta': meta,
                'type_options': type_options,
                'level_options': level_options,
            })

        city = request.args.get('city', '').strip()
        warning_type = request.args.get('type', '').strip()
        level = request.args.get('level', '').strip()
        start = request.args.get('start', '').strip()
        end = request.args.get('end', '').strip()
        page = max(int(request.args.get('page', 1)), 1)
        page_size = min(max(int(request.args.get('page_size', 15)), 1), 50)
        # 大屏等场景可传 limit 直取前 N 条（不分页）
        raw_limit = request.args.get('limit')
        use_pagination = raw_limit is None
        limit = min(max(int(raw_limit), 1), 500) if raw_limit is not None else page_size

        conn = get_db()
        cursor = conn.cursor(dictionary=True)

        cursor.execute('SELECT COUNT(*) AS cnt FROM ads_extreme_events')
        spark_event_cnt = int(cursor.fetchone()['cnt'] or 0)

        weather_sql = """
            SELECT w.city, w.date, w.day_weather, w.night_weather,
                   w.max_temp, w.min_temp, w.humidity, w.precipitation,
                   w.wind_direction, w.wind_speed_ms, w.wind_level,
                   w2.max_temp AS prev_max_temp, w2.min_temp AS prev_min_temp
            FROM weather_data w
            LEFT JOIN weather_data w2
              ON w.city = w2.city AND w2.date = DATE_SUB(w.date, INTERVAL 1 DAY)
            WHERE (
                w.max_temp >= 35 OR w.min_temp <= -8 OR w.precipitation >= 10
                OR w.day_weather REGEXP '暴雨|大雨|雷|冰雹|大雾|霾|沙尘|浮尘|尘|龙卷|寒潮|大风|阵雨|雨'
                OR w.night_weather REGEXP '暴雨|大雨|雷|冰雹|大雾|霾|沙尘|浮尘|尘|龙卷|寒潮|大风|阵雨|雨'
                OR w.wind_speed_ms >= 10.8
                OR w.wind_level REGEXP '[6-9]|10|11|12'
                OR (w.humidity >= 80 AND w.day_weather IN ('阴','多云','雾','霾'))
                OR (w.humidity <= 45 AND w.wind_speed_ms >= 6 AND w.day_weather IN ('晴','多云'))
            )
        """
        params = []
        if city:
            weather_sql += ' AND w.city = %s'
            params.append(city)
        if start:
            weather_sql += ' AND w.date >= %s'
            params.append(start)
        if end:
            weather_sql += ' AND w.date <= %s'
            params.append(end)
        weather_sql += ' ORDER BY w.date DESC LIMIT 3000'
        cursor.execute(weather_sql, params)
        weather_rows = cursor.fetchall()

        air_sql = """
            SELECT city, date, aqi, air_quality, pm25, pm10, o3
            FROM air_quality_data
            WHERE aqi >= 100
        """
        air_params = []
        if city:
            air_sql += ' AND city = %s'
            air_params.append(city)
        if start:
            air_sql += ' AND date >= %s'
            air_params.append(start)
        if end:
            air_sql += ' AND date <= %s'
            air_params.append(end)
        air_sql += ' ORDER BY date DESC LIMIT 1500'
        cursor.execute(air_sql, air_params)
        air_rows = cursor.fetchall()
        cursor.close()
        conn.close()

        items = []
        for row in weather_rows:
            items.extend(classify_weather_row(row))
        for row in air_rows:
            items.extend(classify_air_row(row))

        items = sort_warnings(items)
        stats_all = build_warning_stats(items)
        items = filter_warnings(items, city, warning_type, level, start, end)
        total = len(items)
        offset = 0

        if use_pagination:
            total_pages = max(1, (total + page_size - 1) // page_size)
            if total > 0:
                page = min(page, total_pages)
            else:
                page = 1
            offset = (page - 1) * page_size
            page_items = items[offset:offset + page_size]
        else:
            page_items = items[:limit]
            page = 1
            page_size = limit
            total_pages = 1

        for i, row in enumerate(page_items):
            row['id'] = offset + i
            row['date'] = str(row['date'])[:10]

        type_options = [{'value': k, 'label': v['label']} for k, v in TYPE_META.items()]
        level_options = [{'value': k, 'label': v['label']} for k, v in LEVEL_META.items()]

        return jsonify({
            'status': 'success',
            'mode': 'history',
            'data': page_items,
            'stats': stats_all,
            'total': total,
            'total_returned': len(page_items),
            'pagination': {
                'page': page,
                'page_size': page_size,
                'total': total,
                'total_pages': total_pages,
            },
            'source': 'mysql',
            'spark_pipeline': True,
            'spark_event_count': spark_event_cnt,
            'tech_note': '历史预警基于 MySQL 实况与 Spark 极端事件检测融合分析',
            'type_options': type_options,
            'level_options': level_options,
        })
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 15b. 预警类型与等级元数据
@bp.route('/warnings/meta', methods=['GET'])
def get_warnings_meta():
    return jsonify({
        'status': 'success',
        'types': [{'value': k, **v} for k, v in TYPE_META.items()],
        'levels': [{'value': k, **v} for k, v in LEVEL_META.items()],
        'spark_pipeline': True,
    })

# 16. 历史查询 - 天气
@bp.route('/query/weather', methods=['GET'])
def query_weather():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '2021-01-01')
        end = request.args.get('end', '2026-12-31')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT date, day_weather, night_weather,
                   max_temp, min_temp,
                   ROUND(COALESCE(avg_temp, (max_temp+min_temp)/2),1) as avg_temp,
                   humidity, precipitation, is_rainy,
                   wind_direction, wind_level, obs_hours, station_count
            FROM weather_data
            WHERE city=%s AND date BETWEEN %s AND %s
            ORDER BY date
        """, (city, start, end))
        data = cursor.fetchall()
        for row in data:
            row['date'] = str(row['date'])
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data, 'total': len(data)})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 17. 历史查询 - 空气质量
@bp.route('/query/air', methods=['GET'])
def query_air():
    try:
        city = request.args.get('city', '上海')
        start = request.args.get('start', '2021-01-01')
        end = request.args.get('end', '2026-12-31')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT date, aqi, air_quality, pm25, pm10, no2, so2, co, o3
            FROM air_quality_data
            WHERE city=%s AND date BETWEEN %s AND %s
            ORDER BY date
        """, (city, start, end))
        data = cursor.fetchall()
        for row in data:
            row['date'] = str(row['date'])
        cursor.close(); conn.close()
        return jsonify({'status': 'success', 'data': data, 'total': len(data)})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

# 18. 城市详情（用于地图点击）
@bp.route('/city/detail', methods=['GET'])
def city_detail():
    try:
        city = request.args.get('city', '上海')
        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        # 最新天气
        cursor.execute("""
            SELECT w.city, w.date, w.day_weather, w.night_weather,
                   w.max_temp, w.min_temp,
                   ROUND(COALESCE(w.avg_temp, (w.max_temp + w.min_temp) / 2), 1) AS avg_temp,
                   w.humidity, w.precipitation, w.is_rainy,
                   w.wind_direction, w.wind_speed_ms, w.wind_level, w.pressure_hpa,
                   w.obs_hours, w.station_count,
                   a.aqi, a.air_quality, a.pm25, a.pm10, a.no2, a.so2, a.co, a.o3,
                   a.valid_hours
            FROM weather_data w
            LEFT JOIN air_quality_data a ON w.city = a.city AND w.date = a.date
            WHERE w.city = %s
            ORDER BY w.date DESC
            LIMIT 1
        """, (city,))
        latest = cursor.fetchone()
        if latest:
            latest['date'] = str(latest['date'])
        cursor.close()
        conn.close()
        return jsonify({'status': 'success', 'data': {'latest': latest}})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500
