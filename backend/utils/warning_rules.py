# -*- coding: utf-8 -*-
"""历史气象预警规则：基于 MySQL 实况字段的多源分级判定。"""
import re
from datetime import date, datetime

LEVEL_META = {
    'red': {'label': '红色', 'color': '#ef4444', 'priority': 4},
    'orange': {'label': '橙色', 'color': '#f97316', 'priority': 3},
    'yellow': {'label': '黄色', 'color': '#eab308', 'priority': 2},
    'blue': {'label': '蓝色', 'color': '#06b6d4', 'priority': 1},
}

TYPE_META = {
    'heat': {'label': '高温', 'icon': '🔥', 'category': 'temperature'},
    'cold': {'label': '低温', 'icon': '❄️', 'category': 'temperature'},
    'cold_wave': {'label': '寒潮', 'icon': '🥶', 'category': 'temperature'},
    'storm': {'label': '暴雨', 'icon': '🌊', 'category': 'precipitation'},
    'rain': {'label': '强降雨', 'icon': '🌧️', 'category': 'precipitation'},
    'convection': {'label': '强对流', 'icon': '⛈️', 'category': 'convection'},
    'wind': {'label': '大风', 'icon': '💨', 'category': 'wind'},
    'fog': {'label': '雾霾', 'icon': '🌫️', 'category': 'visibility'},
    'sand': {'label': '沙尘', 'icon': '🏜️', 'category': 'visibility'},
    'pollution': {'label': '空气污染', 'icon': '😷', 'category': 'air'},
}

LEVEL_CSS = {
    'red': 'warn-red',
    'orange': 'warn-orange',
    'yellow': 'warn-yellow',
    'blue': 'warn-blue',
}


def _num(val, default=None):
    if val is None:
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _int(val, default=None):
    if val is None:
        return default
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _weather_text(row):
    parts = [row.get('day_weather') or '', row.get('night_weather') or '']
    return ''.join(parts)


def _parse_wind_level(wind_level):
    if not wind_level:
        return 0
    nums = re.findall(r'\d+', str(wind_level))
    return max(int(n) for n in nums) if nums else 0


def _effective_wind_ms(row):
    ms = _num(row.get('wind_speed_ms'), 0) or 0
    lv = _parse_wind_level(row.get('wind_level'))
    if lv >= 12:
        return max(ms, 32.7)
    if lv >= 10:
        return max(ms, 24.5)
    if lv >= 8:
        return max(ms, 17.2)
    if lv >= 6:
        return max(ms, 10.8)
    return ms


def _fmt_date(val):
    if val is None:
        return ''
    if isinstance(val, (date, datetime)):
        return val.isoformat()[:10]
    return str(val)[:10]


def _day_weather_is(row, *names):
    day = (row.get('day_weather') or '').strip()
    return day in names


def _build_warning(city, dt, warning_type, level, title, message, detail, metrics=None, source='mysql_weather'):
    meta = TYPE_META[warning_type]
    lvl = LEVEL_META[level]
    d = _fmt_date(dt)
    return {
        'city': city,
        'date': d,
        'warning_type': warning_type,
        'warning_type_label': meta['label'],
        'warning_category': meta['category'],
        'icon': meta['icon'],
        'level': level,
        'level_label': lvl['label'],
        'level_color': lvl['color'],
        'level_priority': lvl['priority'],
        'level_css': LEVEL_CSS[level],
        'title': title,
        'message': message,
        'detail': detail,
        'metrics': metrics or {},
        'source': source,
        'source_tag': 'MySQL·历史实况',
        'uid': f'{city}|{d}|{warning_type}|{level}',
    }


def classify_weather_row(row):
    """单条 weather_data 记录 → 0~N 条预警。"""
    city = row.get('city') or ''
    dt = row.get('date')
    wx = _weather_text(row)
    max_t = _num(row.get('max_temp'))
    min_t = _num(row.get('min_temp'))
    precip = _num(row.get('precipitation'), 0) or 0
    humidity = _num(row.get('humidity'))
    wind_dir = row.get('wind_direction') or ''
    wind_ms = _effective_wind_ms(row)
    prev_max = _num(row.get('prev_max_temp'))

    out = []
    metrics_base = {
        'max_temp': max_t,
        'min_temp': min_t,
        'precipitation': precip,
        'humidity': humidity,
        'wind_speed_ms': round(wind_ms, 1) if wind_ms else None,
        'wind_direction': wind_dir,
        'day_weather': row.get('day_weather'),
    }

    # ── 高温 ──
    if max_t is not None:
        if max_t >= 40:
            out.append(_build_warning(
                city, dt, 'heat', 'red', '极端高温预警',
                f'最高温 {max_t}°C，达极端高温标准',
                f'{city} 当日最高温 {max_t}°C，最低 {min_t}°C，天气「{row.get("day_weather") or "-"}」。建议减少户外作业，注意防暑降温。',
                metrics_base,
            ))
        elif max_t >= 38:
            out.append(_build_warning(
                city, dt, 'heat', 'orange', '高温橙色预警',
                f'最高温 {max_t}°C，体感炎热',
                f'气温持续偏高，湿度 {humidity or "-"}%，请注意补水与防晒。',
                metrics_base,
            ))
        elif max_t >= 35:
            out.append(_build_warning(
                city, dt, 'heat', 'yellow', '高温黄色预警',
                f'最高温 {max_t}°C',
                f'出现阶段性高温天气，建议避开午后高温时段出行。',
                metrics_base,
            ))

    # ── 低温 ──
    if min_t is not None:
        if min_t <= -20:
            out.append(_build_warning(
                city, dt, 'cold', 'red', '极端低温预警',
                f'最低温 {min_t}°C，严寒冰冻',
                f'极端低温天气，注意防寒保暖与道路结冰风险。',
                metrics_base,
            ))
        elif min_t <= -15:
            out.append(_build_warning(
                city, dt, 'cold', 'orange', '低温橙色预警',
                f'最低温 {min_t}°C',
                f'气温显著偏低，户外长时间停留需加强防护。',
                metrics_base,
            ))
        elif min_t <= -8:
            out.append(_build_warning(
                city, dt, 'cold', 'yellow', '低温黄色预警',
                f'最低温 {min_t}°C',
                f'早晚气温较低，注意添衣保暖。',
                metrics_base,
            ))

    # ── 寒潮（24h 降温 + 低温/关键字）──
    if min_t is not None and prev_max is not None:
        drop = prev_max - min_t
        if '寒潮' in wx or drop >= 8:
            if drop >= 12 or min_t <= -10:
                lvl = 'red'
            elif drop >= 10 or min_t <= -5:
                lvl = 'orange'
            else:
                lvl = 'yellow'
            out.append(_build_warning(
                city, dt, 'cold_wave', lvl, '寒潮预警',
                f'24h 降温 {round(drop, 1)}°C，最低 {min_t}°C',
                f'较前日最高温 {prev_max}°C 骤降 {round(drop, 1)}°C，请关注剧烈降温影响。',
                {**metrics_base, 'temp_drop_24h': round(drop, 1)},
            ))

    # ── 暴雨 / 强降雨 ──
    if '特大暴雨' in wx or '大暴雨' in wx or precip >= 100:
        precip_part = f'降水 {precip}mm · ' if precip else ''
        out.append(_build_warning(
            city, dt, 'storm', 'red', '暴雨红色预警',
            f'{precip_part}{row.get("day_weather") or "强降水"}',
            f'出现特大/大暴雨过程，需防范城市内涝与地质灾害。',
            metrics_base,
        ))
    elif '暴雨' in wx or precip >= 50:
        out.append(_build_warning(
            city, dt, 'storm', 'orange', '暴雨橙色预警',
            f'降水 {precip}mm · {row.get("day_weather") or "暴雨"}',
            f'短时强降水风险较高，出行注意积水路段。',
            metrics_base,
        ))
    elif '大雨' in wx or precip >= 25:
        out.append(_build_warning(
            city, dt, 'rain', 'yellow', '强降雨黄色预警',
            f'降水 {precip}mm',
            f'中到大雨天气，道路湿滑，请注意交通安全。',
            metrics_base,
        ))
    elif precip >= 10 or ('雨' in wx and precip >= 5):
        out.append(_build_warning(
            city, dt, 'rain', 'blue', '降雨蓝色预警',
            f'降水 {precip}mm · {row.get("day_weather") or "有雨"}',
            f'有明显降雨，建议携带雨具。',
            metrics_base,
        ))

    # ── 强对流（放宽：阵雨、短时强降水亦纳入）──
    if '龙卷' in wx or '冰雹' in wx:
        out.append(_build_warning(
            city, dt, 'convection', 'red', '强对流红色预警',
            f'{row.get("day_weather") or "强对流"}',
            f'可能出现冰雹/龙卷等极端对流天气，请立即避险。',
            metrics_base,
        ))
    elif '雷' in wx or '雷雨' in wx:
        lvl = 'orange' if ('暴雨' in wx or precip >= 15) else 'yellow'
        out.append(_build_warning(
            city, dt, 'convection', lvl, '雷雨预警',
            f'{row.get("day_weather") or "雷雨"} · 降水 {precip}mm',
            f'对流活动明显，注意防雷击与短时强降水。',
            metrics_base,
        ))
    elif '阵雨' in wx and precip >= 1:
        out.append(_build_warning(
            city, dt, 'convection', 'yellow', '阵雨预警',
            f'{row.get("day_weather") or "阵雨"} · 降水 {precip}mm',
            f'局地阵雨，出行携带雨具，注意突发降水。',
            metrics_base,
        ))
    elif precip >= 12 and max_t is not None and max_t >= 26:
        out.append(_build_warning(
            city, dt, 'convection', 'yellow', '短时强降水预警',
            f'降水 {precip}mm · 最高 {max_t}°C',
            f'高温背景下出现短时强降水，注意积水与对流风险。',
            metrics_base,
        ))
    elif '阵雨' in wx:
        out.append(_build_warning(
            city, dt, 'convection', 'blue', '对流性降水提示',
            f'{row.get("day_weather") or "阵雨"}',
            f'局地存在对流性降水，关注天气变化。',
            metrics_base,
        ))

    # ── 大风 ──
    if wind_ms >= 24.5 or _parse_wind_level(row.get('wind_level')) >= 10:
        out.append(_build_warning(
            city, dt, 'wind', 'red', '大风红色预警',
            f'风速约 {round(wind_ms, 1)} m/s · {row.get("wind_level") or ""}',
            f'风力达 10 级及以上，停止户外高空作业。',
            metrics_base,
        ))
    elif wind_ms >= 17.2 or _parse_wind_level(row.get('wind_level')) >= 8:
        out.append(_build_warning(
            city, dt, 'wind', 'orange', '大风橙色预警',
            f'风速约 {round(wind_ms, 1)} m/s',
            f'大风天气，加固临时设施，谨慎驾驶。',
            metrics_base,
        ))
    elif wind_ms >= 10.8 or _parse_wind_level(row.get('wind_level')) >= 6 or '大风' in wx:
        out.append(_build_warning(
            city, dt, 'wind', 'yellow', '大风黄色预警',
            f'风速约 {round(wind_ms, 1)} m/s · {wind_dir}',
            f'风力较大，户外广告牌、树木倒伏风险增加。',
            metrics_base,
        ))

    # ── 雾霾 / 沙尘（放宽：高湿阴天、干风晴日亦纳入）──
    if '沙尘' in wx or '扬沙' in wx or '浮尘' in wx:
        out.append(_build_warning(
            city, dt, 'sand', 'orange' if '强' in wx else 'yellow', '沙尘预警',
            f'{row.get("day_weather") or "沙尘"}',
            f'能见度下降，敏感人群减少外出，关闭门窗。',
            metrics_base,
        ))
    elif humidity is not None and humidity <= 45 and wind_ms >= 6 and _day_weather_is(row, '晴', '多云'):
        out.append(_build_warning(
            city, dt, 'sand', 'blue', '干风扬尘提示',
            f'湿度 {humidity}% · 风速 {round(wind_ms, 1)}m/s · {row.get("day_weather") or "晴"}',
            f'干燥大风天气，西北及华北部分城市可能出现扬尘，注意防护。',
            metrics_base,
        ))
    elif '霾' in wx or '大雾' in wx:
        lvl = 'orange' if ('重度' in wx or '严重' in wx or '大雾' in wx) else 'yellow'
        out.append(_build_warning(
            city, dt, 'fog', lvl, '雾霾预警',
            f'{row.get("day_weather") or "霾"}',
            f'大气扩散条件较差，建议佩戴口罩出行。',
            metrics_base,
        ))
    elif '雾' in wx:
        out.append(_build_warning(
            city, dt, 'fog', 'yellow', '大雾预警',
            f'{row.get("day_weather") or "雾"}',
            f'能见度降低，驾车减速慢行，开启雾灯。',
            metrics_base,
        ))
    elif humidity is not None and humidity >= 88 and _day_weather_is(row, '阴', '多云', '雾', '霾'):
        out.append(_build_warning(
            city, dt, 'fog', 'yellow', '高湿低能见度预警',
            f'湿度 {humidity}% · {row.get("day_weather") or "阴"}',
            f'高湿阴天，能见度与扩散条件偏差，敏感人群减少户外活动。',
            metrics_base,
        ))
    elif humidity is not None and humidity >= 80 and _day_weather_is(row, '阴', '雾', '霾'):
        out.append(_build_warning(
            city, dt, 'fog', 'blue', '轻雾潮湿提示',
            f'湿度 {humidity}% · {row.get("day_weather") or "阴"}',
            f'空气湿度偏高，早晚可能出现轻雾或潮湿感。',
            metrics_base,
        ))

    return out


def classify_air_row(row):
    city = row.get('city') or ''
    dt = row.get('date')
    aqi = _int(row.get('aqi'))
    pm25 = _num(row.get('pm25'))
    pm10 = _num(row.get('pm10'))
    quality = row.get('air_quality') or ''
    metrics = {
        'aqi': aqi,
        'pm25': pm25,
        'pm10': pm10,
        'air_quality': quality,
    }

    if aqi is None or aqi < 100:
        return []

    if aqi >= 300:
        lvl = 'red'
        title = '严重污染红色预警'
    elif aqi >= 200:
        lvl = 'orange'
        title = '重度污染橙色预警'
    elif aqi >= 150:
        lvl = 'orange'
        title = '中度污染橙色预警'
    elif aqi >= 100:
        lvl = 'yellow'
        title = '轻度污染黄色预警'
    else:
        return []

    return [_build_warning(
        city, dt, 'pollution', lvl, title,
        f'AQI {aqi} · {quality or "污染"} · PM2.5 {pm25 or "-"}',
        f'空气质量较差，敏感人群应减少户外活动，必要时佩戴防护口罩。',
        metrics,
        source='mysql_air',
    )]


def build_warning_stats(items):
    stats = {
        'total': len(items),
        'by_level': {k: 0 for k in LEVEL_META},
        'by_type': {k: 0 for k in TYPE_META},
    }
    for w in items:
        stats['by_level'][w['level']] = stats['by_level'].get(w['level'], 0) + 1
        stats['by_type'][w['warning_type']] = stats['by_type'].get(w['warning_type'], 0) + 1
    return stats


def sort_warnings(items):
    return sorted(
        items,
        key=lambda w: (w['level_priority'], w['date'] or '', w['city'] or ''),
        reverse=True,
    )


def filter_warnings(items, city='', warning_type='', level='', start='', end=''):
    out = items
    if city:
        out = [w for w in out if w['city'] == city]
    if warning_type:
        out = [w for w in out if w['warning_type'] == warning_type]
    if level:
        out = [w for w in out if w['level'] == level]
    if start:
        out = [w for w in out if (w['date'] or '') >= start]
    if end:
        out = [w for w in out if (w['date'] or '') <= end]
    return out
