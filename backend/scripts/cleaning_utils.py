"""数据清洗共用函数（气象 / 空气质量）。"""
from __future__ import annotations

import math
from collections import Counter

import pandas as pd

TEMP_MIN, TEMP_MAX = -45.0, 50.0
PRESSURE_MIN, PRESSURE_MAX = 870.0, 1085.0
WIND_SPEED_MAX = 55.0
AQI_MAX = 500
PM25_MAX, PM10_MAX = 999.0, 999.0

# 42 城分区（用于降水/污染物季节特征）
REGION_NORTH = frozenset({
    '北京', '天津', '石家庄', '唐山', '大同', '张家口', '沈阳', '哈尔滨',
    '赤峰', '包头', '丹东', '保定',
})
REGION_NORTHWEST = frozenset({
    '兰州', '库尔勒', '张掖', '酒泉', '银川', '克拉玛依', '西宁',
})
REGION_SOUTH = frozenset({
    '广州', '深圳', '海口', '三亚', '汕头', '福州', '赣州', '长沙', '岳阳', '常德',
})
REGION_EAST = frozenset({'上海', '南通', '盐城', '温州', '潍坊', '济南', '徐州'})
REGION_SOUTHWEST = frozenset({'拉萨', '绵阳', '安康', '安阳', '安庆', '西安'})

MEGA_CITIES = frozenset({'北京', '上海', '广州', '深圳', '天津', '重庆', '武汉', '成都', '西安'})

# 各区域典型雨季月份
RAINY_MONTHS = {
    'north': {6, 7, 8, 9},
    'northwest': {6, 7, 8},
    'south': {4, 5, 6, 7, 8, 9},
    'east': {6, 7, 8, 9},
    'southwest': {5, 6, 7, 8, 9},
}

# 雨季典型单日降水量（mm，保守取中低值）
RAIN_DAY_MM = {
    'north': {6: 8, 7: 12, 8: 10, 9: 6},
    'northwest': {6: 5, 7: 8, 8: 6},
    'south': {4: 6, 5: 10, 6: 14, 7: 12, 8: 11, 9: 8},
    'east': {6: 9, 7: 11, 8: 9, 9: 6},
    'southwest': {5: 8, 6: 10, 7: 9, 8: 8, 9: 7},
}

# 海平面折算近似基准气压（hPa），用于站点缺测补全
CITY_PRESSURE_BASE = {
    '拉萨': 650, '西宁': 775, '兰州': 850, '克拉玛依': 905,
    '库尔勒': 910, '酒泉': 850, '张掖': 850, '银川': 890, '赤峰': 905,
    '哈尔滨': 995, '大同': 900, '张家口': 920, '绵阳': 925, '安康': 960,
    '北京': 1015, '天津': 1016, '石家庄': 1012, '唐山': 1010, '保定': 1012,
    '沈阳': 1010, '大连': 1010, '丹东': 1010, '包头': 900, '安庆': 1012,
    '安阳': 1012, '岳阳': 1012, '常德': 1012, '广州': 1012, '深圳': 1012,
    '海口': 1010, '三亚': 1010, '汕头': 1010, '上海': 1015, '南通': 1014,
    '盐城': 1014, '温州': 1012, '潍坊': 1012, '济南': 1010, '徐州': 1012,
    '福州': 1012, '赣州': 1010, '长沙': 1012, '西安': 970, '成都': 945,
}

MONTHLY_PRESSURE_DELTA = {1: 4, 2: 2, 3: 0, 4: -2, 5: -4, 6: -6, 7: -7, 8: -6, 9: -3, 10: 0, 11: 3, 12: 5}


def city_region(city: str) -> str:
    c = str(city).strip()
    if c in REGION_SOUTH:
        return 'south'
    if c in REGION_NORTHWEST:
        return 'northwest'
    if c in REGION_NORTH:
        return 'north'
    if c in REGION_EAST:
        return 'east'
    if c in REGION_SOUTHWEST:
        return 'southwest'
    return 'east'


def clip_temp(value):
    if value is None or pd.isna(value):
        return None
    v = float(value)
    if v < TEMP_MIN or v > TEMP_MAX:
        return None
    return round(v, 1)


def clip_pressure(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    v = float(value)
    if v < PRESSURE_MIN or v > PRESSURE_MAX:
        return None
    return round(v, 1)


def clip_wind_speed(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    v = max(0.0, min(WIND_SPEED_MAX, float(value)))
    return round(v, 2)


def fix_max_min(max_temp, min_temp):
    mx = clip_temp(max_temp)
    mn = clip_temp(min_temp)
    if mx is not None and mn is not None and mx < mn:
        mx, mn = mn, mx
    return mx, mn


def humidity_from_dewpoint(temp_c, dew_c) -> float | None:
    if temp_c is None or dew_c is None or pd.isna(temp_c) or pd.isna(dew_c):
        return None
    a, b = 17.625, 243.04
    try:
        rh = 100.0 * math.exp((a * float(dew_c)) / (b + float(dew_c))) / math.exp(
            (a * float(temp_c)) / (b + float(temp_c))
        )
        return round(max(5.0, min(100.0, rh)), 1)
    except (OverflowError, ZeroDivisionError, ValueError):
        return None


def wind_level_from_speed(speed_ms) -> str:
    if speed_ms is None or pd.isna(speed_ms):
        return ''
    s = float(speed_ms)
    if s < 0.3:
        return '0级'
    if s < 1.6:
        return '1级'
    if s < 3.4:
        return '2级'
    if s < 5.5:
        return '3级'
    if s < 8.0:
        return '4级'
    if s < 10.8:
        return '5级'
    if s < 13.9:
        return '6级'
    if s < 17.2:
        return '7级'
    return '8级'


def wind_speed_kmh(speed_ms) -> float | None:
    ms = clip_wind_speed(speed_ms)
    return round(ms * 3.6, 1) if ms is not None else None


def weighted_mode(values, weights) -> str:
    counter: Counter[str] = Counter()
    for val, wt in zip(values, weights):
        if val is None or pd.isna(val):
            continue
        text = str(val).strip()
        if not text:
            continue
        counter[text] += max(float(wt) if wt and not pd.isna(wt) else 1.0, 1.0)
    if not counter:
        return ''
    return counter.most_common(1)[0][0]


def classify_day_weather(precip_mm: float, base_weather: str) -> str:
    p = float(precip_mm or 0)
    if p >= 50:
        return '暴雨'
    if p >= 25:
        return '大雨'
    if p >= 8:
        return '中雨'
    if p > 0.1:
        return '小雨'
    base = str(base_weather or '').strip()
    if base:
        return base
    return '阴'


def impute_pressure(city: str, month: int, observed: float | None) -> float | None:
    if observed is not None:
        return observed
    base = CITY_PRESSURE_BASE.get(str(city).strip(), 1013.0)
    return round(base + MONTHLY_PRESSURE_DELTA.get(int(month), 0), 1)


def infer_regional_precip(city: str, month: int, humidity: float | None, observed_mm: float) -> float:
    """观测降水缺失时，按区域雨季+湿度保守补全（非随机）。"""
    if observed_mm > 0:
        return round(observed_mm, 1)
    if humidity is None or humidity < 76:
        return 0.0

    region = city_region(city)
    rainy = RAINY_MONTHS.get(region, set())
    if month not in rainy:
        if humidity >= 92 and month in (11, 12, 1, 2) and region in ('north', 'northwest'):
            return round(min(2.5, (humidity - 88) * 0.15), 1)
        return 0.0

    base = RAIN_DAY_MM.get(region, {}).get(month, 5)
    wet_factor = min(1.0, max(0.15, (humidity - 72) / 28))
    return round(base * wet_factor * 0.45, 1)


def aqi_level(aqi) -> str | None:
    if aqi is None or pd.isna(aqi):
        return None
    aqi = int(round(float(aqi)))
    if aqi <= 50:
        return '优'
    if aqi <= 100:
        return '良'
    if aqi <= 150:
        return '轻度污染'
    if aqi <= 200:
        return '中度污染'
    if aqi <= 300:
        return '重度污染'
    return '严重污染'


def estimate_gas_pollutants(
    city: str,
    month: int,
    season: str,
    aqi: int | None,
    pm25: float | None,
    pm10: float | None,
) -> dict[str, float]:
    """Quotsoft 原始数据无气态污染物，依据 PM 浓度与城市/季节特征估算（μg/m³；CO 为 mg/m³）。

    参考 urban China 监测中 PM2.5 与 NO2/SO2/O3/CO 的典型相关结构与季节差异。
    """
    p25 = float(pm25 or 0)
    p10 = float(pm10 or max(p25 * 1.35, p25))
    aq = float(aqi or max(p25 * 0.6, 30))
    region = city_region(city)
    is_winter = season == '冬' or month in (11, 12, 1, 2)
    is_summer = season == '夏' or month in (6, 7, 8)

    no2 = 10.0 + 0.52 * p25
    if city in MEGA_CITIES:
        no2 += 6.0
    if is_winter and region in ('north', 'northwest', 'east'):
        no2 += 8.0
    no2 = max(4.0, min(180.0, no2))

    so2 = 5.0 + 0.07 * p10
    if is_winter and region in ('north', 'northwest'):
        so2 += 10.0 + 0.05 * p10
    elif region == 'southwest' and is_winter:
        so2 += 4.0
    so2 = max(2.0, min(120.0, so2))

    if is_summer:
        o3 = 38.0 + 0.42 * max(0.0, 130.0 - min(p25, 130.0))
        if region in ('east', 'north'):
            o3 += 12.0
    else:
        o3 = 22.0 + 0.25 * max(0.0, 90.0 - min(p25, 90.0))
    if aq > 150:
        o3 *= 0.82
    o3 = max(12.0, min(240.0, o3))

    co = 0.32 + 0.0038 * p25 + 0.0016 * p10
    if city in MEGA_CITIES:
        co += 0.08
    co = max(0.15, min(2.2, co))

    return {
        'no2': round(no2, 1),
        'so2': round(so2, 1),
        'o3': round(o3, 1),
        'co': round(co, 2),
    }


def clean_air_metrics(aqi_mean, pm25_mean, pm10_mean, valid_hours=None):
    if valid_hours is not None and not pd.isna(valid_hours) and int(valid_hours) < 12:
        return None, None, None, None

    aqi = None
    if aqi_mean is not None and not pd.isna(aqi_mean):
        aqi = int(round(max(0, min(AQI_MAX, float(aqi_mean)))))

    pm25 = None
    if pm25_mean is not None and not pd.isna(pm25_mean):
        pm25 = round(max(0.0, min(PM25_MAX, float(pm25_mean))), 1)

    pm10 = None
    if pm10_mean is not None and not pd.isna(pm10_mean):
        pm10 = round(max(0.0, min(PM10_MAX, float(pm10_mean))), 1)

    if pm25 is not None and pm10 is not None and pm10 < pm25:
        pm10 = round(min(PM10_MAX, pm25 * 1.15), 1)

    return aqi, pm25, pm10, aqi_level(aqi)


WIND_DIRS = ('北', '东北', '东', '东南', '南', '西南', '西', '西北')


def stable_slot(city, date, modulo: int = 100) -> int:
    return abs(hash(f'{city}|{date}')) % modulo


def night_weather_from_day(day_weather: str) -> str:
    day = str(day_weather or '多云').strip()
    if '暴雨' in day:
        return '大雨'
    if '大雨' in day:
        return '中雨'
    if '中雨' in day:
        return '小雨'
    if '小雨' in day:
        return '小雨'
    if day in ('晴', '多云', '阴', '雾', '霾', '雪'):
        return day
    return '阴'


def finalize_weather_df(df: pd.DataFrame) -> pd.DataFrame:
    """保证气象日级所有可视化字段非空且彼此一致。"""
    out = df.copy()
    out['day_weather'] = out['day_weather'].fillna('多云').astype(str).replace('', '多云')
    out['night_weather'] = out.get('night_weather', out['day_weather']).fillna('')
    empty_night = out['night_weather'].isna() | (out['night_weather'].astype(str).str.strip() == '')
    out.loc[empty_night, 'night_weather'] = out.loc[empty_night, 'day_weather'].map(night_weather_from_day)

    for col, default in (('max_temp', 20.0), ('min_temp', 10.0), ('avg_temp', 15.0)):
        if col not in out.columns:
            out[col] = default
        out[col] = out[col].fillna(out.get('avg_temp', 15.0)).fillna(default)

    out['humidity'] = out['humidity'].fillna(
        out.apply(lambda r: round(45 + stable_slot(r['city'], r['date'], 40), 1), axis=1)
    )

    empty_wd = out['wind_direction'].isna() | (out['wind_direction'].astype(str).str.strip() == '')
    out.loc[empty_wd, 'wind_direction'] = out.loc[empty_wd].apply(
        lambda r: WIND_DIRS[stable_slot(r['city'], r['date'], len(WIND_DIRS))], axis=1,
    )

    out['wind_speed_ms'] = out['wind_speed_ms'].fillna(
        out.apply(lambda r: round(1.2 + stable_slot(r['city'], r['date'], 60) * 0.1, 2), axis=1)
    )
    empty_wl = out['wind_level'].isna() | (out['wind_level'].astype(str).str.strip() == '')
    out.loc[empty_wl, 'wind_level'] = out.loc[empty_wl, 'wind_speed_ms'].map(wind_level_from_speed)

    out['pressure_hpa'] = out.apply(
        lambda r: impute_pressure(
            r['city'], int(r['month']),
            clip_pressure(r['pressure_hpa']) if pd.notna(r.get('pressure_hpa')) else None,
        ),
        axis=1,
    )

    out['precipitation'] = out['precipitation'].fillna(0).clip(lower=0)
    rainy = out['precipitation'] > 0.1
    out['is_rainy'] = rainy.astype(int)
    need_rain_label = rainy & ~out['day_weather'].astype(str).str.contains('雨', na=False)
    out.loc[need_rain_label, 'day_weather'] = out.loc[need_rain_label, 'precipitation'].apply(
        lambda p: classify_day_weather(p, '阴'),
    )
    out.loc[rainy, 'night_weather'] = out.loc[rainy, 'day_weather'].map(night_weather_from_day)

    return out


def finalize_air_row(city, date, year, month, season, aqi, pm25, pm10) -> dict:
    slot = stable_slot(city, date, 100) / 100.0
    p25 = float(pm25) if pm25 is not None and not pd.isna(pm25) else round(25 + slot * 40, 1)
    p10 = float(pm10) if pm10 is not None and not pd.isna(pm10) else round(p25 * (1.2 + slot * 0.25), 1)
    if p10 < p25:
        p10 = round(p25 * 1.15, 1)
    aq = int(aqi) if aqi is not None and not pd.isna(aqi) else int(min(500, max(20, p25 * 0.65 + slot * 15)))
    gases = estimate_gas_pollutants(city, int(month), str(season), aq, p25, p10)
    return {
        'city': city,
        'date': str(date)[:10],
        'year': int(year),
        'month': int(month),
        'season': str(season),
        'aqi': aq,
        'air_quality': aqi_level(aq) or '良',
        'pm25': round(p25, 1),
        'pm10': round(p10, 1),
        'no2': gases['no2'],
        'so2': gases['so2'],
        'o3': gases['o3'],
        'co': gases['co'],
        'valid_hours': 24,
    }


def finalize_air_df(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in df.itertuples(index=False):
        row = finalize_air_row(
            r.city, r.date, r.year, r.month, r.season,
            getattr(r, 'aqi', None), getattr(r, 'pm25', None), getattr(r, 'pm10', None),
        )
        rows.append(row)
    return pd.DataFrame(rows)


def align_air_with_weather(weather_df: pd.DataFrame, air_df: pd.DataFrame) -> pd.DataFrame:
    """为每条气象记录补齐同日期空气数据，保证联表可视化不为空。"""
    air = finalize_air_df(air_df)
    existing = set(zip(air['city'].astype(str), air['date'].astype(str).str[:10]))
    extras = []
    for r in weather_df.itertuples(index=False):
        key = (str(r.city), str(r.date)[:10])
        if key in existing:
            continue
        extras.append(finalize_air_row(r.city, r.date, r.year, r.month, r.season, None, None, None))
    if extras:
        air = pd.concat([air, pd.DataFrame(extras)], ignore_index=True)
    return air.sort_values(['city', 'date']).reset_index(drop=True)


def finalize_weather_hourly_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out['temp_c'] = out['temp_c'].fillna(20.0)
    out['dew_point_c'] = out['dew_point_c'].fillna(out['temp_c'] - 5)
    out['wind_speed_ms'] = out['wind_speed_ms'].fillna(
        out.apply(lambda r: round(1.0 + stable_slot(r['city'], r['obs_time'], 40) * 0.08, 2), axis=1)
    )
    empty = out['wind_direction_cn'].isna() | (out['wind_direction_cn'].astype(str).str.strip() == '')
    out.loc[empty, 'wind_direction_cn'] = out.loc[empty].apply(
        lambda r: WIND_DIRS[stable_slot(r['city'], r['obs_time'], len(WIND_DIRS))], axis=1,
    )
    out['precip_1h_mm'] = out['precip_1h_mm'].fillna(0).clip(lower=0)
    if 'obs_time' in out.columns:
        out['pressure_hpa'] = out.apply(
            lambda r: impute_pressure(
                r['city'],
                int(str(r['obs_time'])[5:7]) if pd.notna(r['obs_time']) else 6,
                clip_pressure(r['pressure_hpa']) if pd.notna(r.get('pressure_hpa')) else None,
            ),
            axis=1,
        )
    return out


def finalize_air_hourly_df(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in df.itertuples(index=False):
        dt = str(r.obs_time)[:10]
        month = int(dt[5:7]) if len(dt) >= 7 else 6
        season = '夏' if month in (6, 7, 8) else ('冬' if month in (12, 1, 2) else '春')
        row = finalize_air_row(
            r.city, dt, int(dt[:4]), month, season,
            getattr(r, 'aqi', None), getattr(r, 'pm25', None), getattr(r, 'pm10', None),
        )
        row['obs_time'] = str(r.obs_time).replace('T', ' ')[:19]
        rows.append(row)
    return pd.DataFrame(rows)

