# -*- coding: utf-8 -*-
"""
增量气象 / 空气质量更新脚本

默认 --auto：从 MySQL 或 merged CSV 的末次日期次日续爬到今日。
当前项目已知截止：气象 2025-08-24，空气 2026-06-06。

用法：
    python scripts/update_latest.py --auto --weather   # 气象：约 2025-08-25 起
    python scripts/update_latest.py --auto --air       # 空气：约 2026-06-07 起
    python scripts/update_latest.py --auto --all       # 两者都更新
    python scripts/update_latest.py --since 2025-08-25 --weather
    python scripts/update_latest.py --days 30 --weather
    python scripts/update_latest.py --rollback
"""
import sys
import io
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import argparse
import logging
import random
import re
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path

import mysql.connector
import pandas as pd
import requests
from bs4 import BeautifulSoup
from mysql.connector import Error

from config import (
    AIR_DATA_LAST_DATE,
    AIR_QUALITY_BASE_URL,
    BACKUP_DIR,
    CITIES,
    DATA_DIR,
    DB_CONFIG,
    HEADERS,
    LOG_DIR,
    MERGED_AIR_QUALITY_CSV,
    MERGED_WEATHER_CSV,
    OUTPUT_ENCODING,
    TEMP_NEW_AIR_DATA_CSV,
    TEMP_NEW_DATA_CSV,
    WEATHER_BASE_URL,
    WEATHER_DATA_LAST_DATE,
)
from utils.field_mapper import (
    AIR_COLUMNS,
    WEATHER_COLUMNS,
    enrich_weather_row,
    normalize_air_df,
    normalize_date,
    normalize_weather_df,
    parse_air_table_row,
    parse_weather_table_row,
)
from utils.incremental_helpers import resolve_date_range

BASE_URL = WEATHER_BASE_URL
AIR_BASE_URL = AIR_QUALITY_BASE_URL
MERGED_CSV = MERGED_WEATHER_CSV
MERGED_AIR_CSV = MERGED_AIR_QUALITY_CSV

_log_file = os.path.join(LOG_DIR, 'update_latest.log')
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(_log_file, encoding='utf-8'),
        logging.StreamHandler(),
    ],
)
logger = logging.getLogger(__name__)


# ==================== 工具函数 ====================

def get_random_delay():
    """随机延迟，避免被检测"""
    return random.uniform(1, 3)


def fetch_page(url, retries=3):
    """获取页面内容，带重试机制"""
    session = requests.Session()
    session.headers.update(HEADERS)
    
    for attempt in range(retries):
        try:
            response = session.get(url, timeout=15)
            response.encoding = 'utf-8'
            if response.status_code == 200:
                return response.text
            else:
                logger.warning("状态码: %d, URL: %s" % (response.status_code, url))
        except requests.RequestException as e:
            logger.error("请求失败 (尝试 %d/%d): %s" % (attempt + 1, retries, e))
            if attempt < retries - 1:
                time.sleep(get_random_delay())
    return None


def parse_weather_data(html, city_name):
    """解析天气后报 weather-table 四列数据。"""
    if not html:
        return []
    try:
        soup = BeautifulSoup(html, 'lxml')
        data_list = []
        table = soup.find('table', {'class': 'weather-table'})
        if not table:
            logger.warning("%s: 未找到 weather-table" % city_name)
            return []
        tbody = table.find('tbody')
        if not tbody:
            return []
        for row in tbody.find_all('tr'):
            cols = [c.text.strip() for c in row.find_all('td')]
            item = parse_weather_table_row(cols, city_name)
            if item and item.get('date'):
                data_list.append(item)
        return data_list
    except Exception as e:
        logger.error("解析HTML失败: %s" % e)
        return []


def convert_date(date_str):
    return normalize_date(date_str)


def load_existing_data():
    """加载现有的 merged_weather_data.csv（兼容旧中文日期与 8 列格式）"""
    if not os.path.exists(MERGED_CSV):
        logger.warning("merged_weather_data.csv 不存在，将创建新文件")
        return pd.DataFrame(columns=WEATHER_COLUMNS)

    df = pd.read_csv(MERGED_CSV, encoding=OUTPUT_ENCODING)
    if 'avg_temp' not in df.columns:
        df = normalize_weather_df(df)
    else:
        df['date'] = df['date'].apply(normalize_date)
        df = df.dropna(subset=['date'])

    valid_dates = df['date'].dropna()
    date_min = valid_dates.min() if len(valid_dates) > 0 else 'N/A'
    date_max = valid_dates.max() if len(valid_dates) > 0 else 'N/A'

    logger.info("已加载现有数据: %d 条, 日期范围: %s ~ %s" % (len(df), date_min, date_max))
    return df


def get_crawler_months(start_date, end_date):
    """获取需要爬取的月份列表"""
    months = []
    current = start_date.replace(day=1)
    while current <= end_date:
        months.append(current.strftime('%Y%m'))
        if current.month == 12:
            current = current.replace(year=current.year + 1, month=1)
        else:
            current = current.replace(month=current.month + 1)
    return list(set(months))


def crawl_city_weather(city_code, city_name, start_date, end_date):
    """爬取单个城市的天气数据"""
    all_data = []
    months = get_crawler_months(start_date, end_date)
    
    logger.info("开始爬取 %s (%s) - 需要爬取 %d 个月" % (city_name, city_code, len(months)))
    
    for year_month in months:
        url = "%s%s/month/%s.html" % (BASE_URL, city_code, year_month)
        logger.info("  爬取: %s - %s" % (city_name, year_month))
        
        html = fetch_page(url)
        if html:
            data = parse_weather_data(html, city_name)
            # 过滤日期范围
            for d in data:
                date_iso = d.get('date')
                if not date_iso:
                    continue
                date_obj = pd.to_datetime(date_iso, errors='coerce')
                if date_obj and start_date <= date_obj <= end_date:
                    all_data.append(d)
            if data:
                dates = [d['date'] for d in data if d.get('date')]
                if dates:
                    logger.info("    获取 %d 条, 实际日期范围: %s ~ %s" % (len(data), min(dates), max(dates)))
        
        time.sleep(get_random_delay())
    
    logger.info("  %s: 共获取 %d 条记录" % (city_name, len(all_data)))
    return all_data


def parse_air_quality_data(html, city_name):
    """解析天气后报 AQI 历史表。"""
    if not html:
        return []
    try:
        soup = BeautifulSoup(html, 'lxml')
        data_list = []
        table = soup.find('table', {'class': 'b'}) or soup.find('table')
        if not table:
            logger.warning("%s: 未找到空气质量数据表格" % city_name)
            return []
        for row in table.find_all('tr')[1:]:
            cols = row.find_all('td')
            if len(cols) < 9:
                continue
            item = parse_air_table_row([c.text.strip() for c in cols], city_name)
            if item and item.get('date'):
                data_list.append(item)
        return data_list
    except Exception as e:
        logger.error("解析空气质量 HTML 失败: %s" % e)
        return []


def crawl_city_air(city_code, city_name, start_date, end_date):
    """爬取单个城市空气质量数据。"""
    all_data = []
    months = get_crawler_months(start_date, end_date)
    logger.info("开始爬取 %s 空气质量 - %d 个月" % (city_name, len(months)))
    for year_month in months:
        url = "%s%s-%s.html" % (AIR_BASE_URL, city_code, year_month)
        logger.info("  爬取: %s - %s" % (city_name, year_month))
        html = fetch_page(url)
        if html:
            data = parse_air_quality_data(html, city_name)
            for d in data:
                date_iso = d.get('date')
                if not date_iso:
                    continue
                date_obj = pd.to_datetime(date_iso, errors='coerce')
                if date_obj and start_date <= date_obj <= end_date:
                    all_data.append(d)
        time.sleep(get_random_delay())
    logger.info("  %s 空气: 共获取 %d 条" % (city_name, len(all_data)))
    return all_data


def load_existing_air_data():
    if not os.path.exists(MERGED_AIR_CSV):
        logger.warning("merged_air_quality_data.csv 不存在，将创建新文件")
        return pd.DataFrame(columns=AIR_COLUMNS)
    df = pd.read_csv(MERGED_AIR_CSV, encoding=OUTPUT_ENCODING)
    if 'valid_hours' not in df.columns:
        df = normalize_air_df(df)
    else:
        df['date'] = df['date'].apply(normalize_date)
        df = df.dropna(subset=['date'])
    valid_dates = df['date'].dropna()
    logger.info(
        "已加载现有空气数据: %d 条, 日期范围: %s ~ %s"
        % (len(df), valid_dates.min() if len(valid_dates) else 'N/A', valid_dates.max() if len(valid_dates) else 'N/A')
    )
    return df


def interpolate_missing_dates(df, city_name, start_date, end_date):
    """插值填充缺失的日期"""
    city_df = df[df['city'] == city_name].copy()
    if len(city_df) == 0:
        return []

    city_df['date_obj'] = pd.to_datetime(city_df['date'], errors='coerce')
    city_df = city_df.dropna(subset=['date_obj'])
    city_df = city_df.sort_values('date_obj')
    
    # 创建完整日期范围
    full_range = pd.date_range(start=start_date, end=end_date, freq='D')
    existing_dates = set(city_df['date_obj'].dt.date)
    missing_dates = [d for d in full_range if d.date() not in existing_dates]
    
    if not missing_dates:
        logger.info("  %s: 没有缺失日期" % city_name)
        return []
    
    logger.info("  %s: 发现 %d 个缺失日期，开始插值..." % (city_name, len(missing_dates)))
    
    # 将数据转换为字典，方便查找
    data_dict = {}
    for _, row in city_df.iterrows():
        data_dict[row['date_obj'].date()] = {
            'max_temp': row['max_temp'],
            'min_temp': row['min_temp'],
            'day_weather': row['day_weather'],
        }
    
    interpolated = []
    for missing_date in missing_dates:
        # 找到前后最近的有效数据
        before_data = None
        after_data = None
        
        for d, data in sorted(data_dict.items()):
            if d < missing_date.date():
                before_data = (d, data)
            elif d > missing_date.date():
                after_data = (d, data)
                break
        
        # 线性插值
        if before_data and after_data:
            days_between = (after_data[0] - before_data[0]).days
            days_before = (missing_date.date() - before_data[0]).days
            weight = days_before / days_between if days_between > 0 else 0.5
            
            try:
                max_temp = before_data[1]['max_temp'] + (after_data[1]['max_temp'] - before_data[1]['max_temp']) * weight
                min_temp = before_data[1]['min_temp'] + (after_data[1]['min_temp'] - before_data[1]['min_temp']) * weight
                
                interpolated.append(enrich_weather_row({
                    'city': city_name,
                    'date': missing_date.strftime('%Y-%m-%d'),
                    'day_weather': before_data[1]['day_weather'],
                    'night_weather': before_data[1].get('night_weather') or before_data[1]['day_weather'],
                    'max_temp': round(max_temp, 1),
                    'min_temp': round(min_temp, 1),
                    'wind_direction': before_data[1].get('wind_direction', ''),
                    'wind_level': before_data[1].get('wind_level', ''),
                }))
            except:
                pass
        elif before_data:
            # 只有前面的数据
            interpolated.append(enrich_weather_row({
                'city': city_name,
                'date': missing_date.strftime('%Y-%m-%d'),
                'day_weather': before_data[1]['day_weather'],
                'night_weather': before_data[1].get('night_weather') or before_data[1]['day_weather'],
                'max_temp': before_data[1]['max_temp'],
                'min_temp': before_data[1]['min_temp'],
                'wind_direction': before_data[1].get('wind_direction', ''),
                'wind_level': before_data[1].get('wind_level', ''),
            }))
    
    logger.info("  %s: 插值完成，生成 %d 条记录" % (city_name, len(interpolated)))
    return interpolated


# ==================== 数据库操作 ====================

def connect_db():
    """连接数据库"""
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        logger.error("数据库连接失败: %s" % e)
        import traceback
        logger.error("详细错误: %s" % traceback.format_exc())
        return None


def sync_to_mysql(new_data_df):
    """同步新数据到 MySQL weather_data（完整字段）"""
    if len(new_data_df) == 0:
        logger.info("没有新数据需要同步到MySQL")
        return

    df = normalize_weather_df(new_data_df) if 'avg_temp' not in new_data_df.columns else new_data_df.copy()
    df['date'] = df['date'].apply(normalize_date)
    df = df.dropna(subset=['city', 'date'])

    conn = connect_db()
    if not conn:
        return

    cursor = conn.cursor(buffered=True)
    success = 0
    fail = 0

    sql = """
    INSERT INTO weather_data
    (city, date, day_weather, night_weather, max_temp, min_temp, avg_temp, humidity,
     precipitation, is_rainy, wind_direction, wind_speed_ms, wind_level, pressure_hpa,
     obs_hours, station_count)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
        day_weather=VALUES(day_weather), night_weather=VALUES(night_weather),
        max_temp=VALUES(max_temp), min_temp=VALUES(min_temp), avg_temp=VALUES(avg_temp),
        humidity=VALUES(humidity), precipitation=VALUES(precipitation), is_rainy=VALUES(is_rainy),
        wind_direction=VALUES(wind_direction), wind_speed_ms=VALUES(wind_speed_ms),
        wind_level=VALUES(wind_level), pressure_hpa=VALUES(pressure_hpa),
        obs_hours=VALUES(obs_hours), station_count=VALUES(station_count)
    """

    for _, row in df.iterrows():
        try:
            cursor.execute(sql, tuple(r[c] for c in WEATHER_COLUMNS))
            success += 1
        except Exception as e:
            fail += 1
            if fail <= 3:
                logger.debug("插入失败: %s" % e)

    conn.commit()
    cursor.close()
    conn.close()

    logger.info("MySQL同步完成: 成功 %d 条, 失败 %d 条" % (success, fail))


def sync_air_to_mysql(new_data_df):
    """同步新数据到 MySQL air_quality_data。"""
    if len(new_data_df) == 0:
        logger.info("没有新空气数据需要同步到 MySQL")
        return

    df = normalize_air_df(new_data_df) if 'valid_hours' not in new_data_df.columns else new_data_df.copy()
    df['date'] = df['date'].apply(normalize_date)
    df = df.dropna(subset=['city', 'date'])

    conn = connect_db()
    if not conn:
        return

    cursor = conn.cursor(buffered=True)
    success = fail = 0
    sql = """
    INSERT INTO air_quality_data
    (city, date, aqi, air_quality, pm25, pm10, no2, so2, co, o3, valid_hours)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    ON DUPLICATE KEY UPDATE
        aqi=VALUES(aqi), air_quality=VALUES(air_quality),
        pm25=VALUES(pm25), pm10=VALUES(pm10), no2=VALUES(no2), so2=VALUES(so2),
        co=VALUES(co), o3=VALUES(o3), valid_hours=VALUES(valid_hours)
    """
    for _, row in df.iterrows():
        try:
            cursor.execute(sql, tuple(row[c] for c in AIR_COLUMNS))
            success += 1
        except Exception as e:
            fail += 1
            if fail <= 3:
                logger.debug("空气插入失败: %s" % e)
    conn.commit()
    cursor.close()
    conn.close()
    logger.info("MySQL 空气同步完成: 成功 %d 条, 失败 %d 条" % (success, fail))


def regenerate_derived_data():
    """增量更新后重算行业指数（仅补缺失行）"""
    project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    script = os.path.join(project_root, 'backend', 'scripts', 'seed_derived_data.py')
    if not os.path.exists(script):
        logger.warning("未找到 seed_derived_data.py，跳过行业指数补算")
        return
    import subprocess
    try:
        subprocess.run([sys.executable, script], check=False, cwd=os.path.dirname(script))
        logger.info("行业指数补算完成")
    except Exception as e:
        logger.warning("行业指数补算失败: %s" % e)


# ==================== 主流程 ====================

def run_weather_update(start_date, end_date, use_interpolation=True):
    """运行气象增量更新"""
    print("\n" + "=" * 60)
    print("* 增量气象数据更新 *")
    print("=" * 60)
    logger.info(
        "更新范围: %s ~ %s"
        % (start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'))
    )

    if start_date.date() > end_date.date():
        print("\n气象数据已是最新，无需更新。")
        return 0

    # 1. 加载现有数据
    existing_df = load_existing_data()

    if os.path.exists(MERGED_CSV):
        backup_name = datetime.now().strftime('merged_weather_data_%Y%m%d_%H%M%S.csv')
        shutil.copy2(MERGED_CSV, os.path.join(BACKUP_DIR, backup_name))
        logger.info('已备份到 backup/%s' % backup_name)

    # 2. 爬取新数据
    all_new_data = []
    for city_code, city_name in CITIES.items():
        logger.info("="*40)
        city_data = crawl_city_weather(city_code, city_name, start_date, end_date)
        
        city_existing = set(existing_df[existing_df['city'] == city_name]['date'].dropna())

        new_records = []
        skipped_dup = 0
        updated_old = 0
        existing_city_df = existing_df[existing_df['city'] == city_name].copy()
        existing_dict = {
            str(row['date']): row.to_dict()
            for _, row in existing_city_df.iterrows()
            if pd.notna(row['date'])
        }
        merge_keys = [
            'city', 'date', 'day_weather', 'night_weather', 'max_temp', 'min_temp',
            'wind_direction', 'wind_level',
        ]
        for record in city_data:
            date_str = record.get('date')
            if not date_str:
                continue
            if date_str not in city_existing:
                new_records.append(record)
                city_existing.add(date_str)
            elif date_str in existing_dict:
                old_record = existing_dict[date_str]
                merged_raw = {}
                for key in merge_keys:
                    old_val = str(old_record.get(key, '') or '').strip()
                    new_val = str(record.get(key, '') or '').strip()
                    if key in ('max_temp', 'min_temp'):
                        merged_raw[key] = old_val if old_val and old_val not in ('nan', 'None') else new_val
                    elif key == 'wind_level':
                        merged_raw[key] = new_val if new_val and new_val not in ('nan', 'None') else old_val
                    else:
                        merged_raw[key] = new_val if new_val and new_val not in ('nan', 'None') else old_val
                new_records.append(enrich_weather_row(merged_raw))
                updated_old += 1
            else:
                skipped_dup += 1

        if updated_old > 0:
            logger.info("  %s: 更新 %d 条旧记录的缺失字段（风力/风向）" % (city_name, updated_old))
        if skipped_dup > 0:
            logger.info("  %s: 跳过 %d 条重复日期（无需更新）" % (city_name, skipped_dup))

        all_new_data.extend(new_records)
        logger.info("  %s: 新增 %d 条记录" % (city_name, len(new_records)))
        
        # 插值填充
        if use_interpolation and len(new_records) > 0:
            # 创建临时DataFrame用于插值
            temp_df = existing_df.copy()
            temp_df = temp_df[temp_df['city'] != city_name]
            
            new_df = pd.DataFrame(new_records)
            temp_df = pd.concat([temp_df, new_df], ignore_index=True)
            
            interpolated = interpolate_missing_dates(temp_df, city_name, start_date, end_date)
            all_new_data.extend(interpolated)
        
        time.sleep(random.uniform(0.5, 1.5))
    
    # 3. 保存到CSV
    if all_new_data:
        new_df = pd.DataFrame(all_new_data)
        if 'avg_temp' not in new_df.columns:
            new_df = normalize_weather_df(new_df)
        else:
            new_df['date'] = new_df['date'].apply(normalize_date)
        new_df = new_df.drop_duplicates(subset=['city', 'date'])

        new_df.to_csv(TEMP_NEW_DATA_CSV, index=False, encoding=OUTPUT_ENCODING)

        if os.path.exists(MERGED_CSV):
            main_df = pd.read_csv(MERGED_CSV, encoding=OUTPUT_ENCODING)
            if 'avg_temp' not in main_df.columns:
                main_df = normalize_weather_df(main_df)
            mask = ~((main_df['city'].isin(new_df['city'])) & (main_df['date'].isin(new_df['date'])))
            main_df = main_df[mask]
            combined_df = pd.concat([main_df, new_df], ignore_index=True)
        else:
            combined_df = new_df

        combined_df = combined_df.sort_values(['city', 'date'])
        combined_df.to_csv(MERGED_CSV, index=False, encoding=OUTPUT_ENCODING)
        logger.info("CSV更新完成: 新增 %d 条记录" % len(new_df))
        
        # 4. 同步到MySQL
        print("\n同步到MySQL数据库...")
        sync_to_mysql(new_df)

        print("\n" + "=" * 60)
        print("✅ 气象更新完成!")
        print("=" * 60)
        print("新增记录数: %d" % len(new_df))
        print("CSV文件: %s" % MERGED_CSV)
        print("=" * 60)

        return len(new_df)

    print("\n没有发现新气象数据，数据已是最新!")
    return 0


def run_air_update(start_date, end_date):
    """运行空气质量增量更新"""
    print("\n" + "=" * 60)
    print("* 增量空气质量数据更新 *")
    print("=" * 60)
    logger.info(
        "更新范围: %s ~ %s"
        % (start_date.strftime('%Y-%m-%d'), end_date.strftime('%Y-%m-%d'))
    )

    if start_date.date() > end_date.date():
        print("\n空气质量数据已是最新，无需更新。")
        return 0

    existing_df = load_existing_air_data()

    if os.path.exists(MERGED_AIR_CSV):
        backup_name = datetime.now().strftime('merged_air_quality_data_%Y%m%d_%H%M%S.csv')
        shutil.copy2(MERGED_AIR_CSV, os.path.join(BACKUP_DIR, backup_name))
        logger.info('空气 CSV 已备份到 backup/%s' % backup_name)

    all_new_data = []
    for city_code, city_name in CITIES.items():
        logger.info("=" * 40)
        city_data = crawl_city_air(city_code, city_name, start_date, end_date)
        city_existing = set(existing_df[existing_df['city'] == city_name]['date'].dropna())
        new_records = [r for r in city_data if r.get('date') and r['date'] not in city_existing]
        all_new_data.extend(new_records)
        logger.info("  %s: 新增 %d 条空气记录" % (city_name, len(new_records)))
        time.sleep(random.uniform(0.5, 1.5))

    if not all_new_data:
        print("\n没有发现新空气数据，数据已是最新!")
        return 0

    new_df = normalize_air_df(pd.DataFrame(all_new_data))
    new_df = new_df.drop_duplicates(subset=['city', 'date'])
    new_df.to_csv(TEMP_NEW_AIR_DATA_CSV, index=False, encoding=OUTPUT_ENCODING)

    if os.path.exists(MERGED_AIR_CSV):
        main_df = pd.read_csv(MERGED_AIR_CSV, encoding=OUTPUT_ENCODING)
        if 'valid_hours' not in main_df.columns:
            main_df = normalize_air_df(main_df)
        mask = ~((main_df['city'].isin(new_df['city'])) & (main_df['date'].isin(new_df['date'])))
        combined_df = pd.concat([main_df[mask], new_df], ignore_index=True)
    else:
        combined_df = new_df

    combined_df = combined_df.sort_values(['city', 'date'])
    combined_df.to_csv(MERGED_AIR_CSV, index=False, encoding=OUTPUT_ENCODING)
    logger.info("空气 CSV 更新完成: 新增 %d 条" % len(new_df))

    print("\n同步空气数据到 MySQL...")
    sync_air_to_mysql(new_df)

    print("\n" + "=" * 60)
    print("✅ 空气质量更新完成!")
    print("=" * 60)
    print("新增记录数: %d" % len(new_df))
    print("CSV 文件: %s" % MERGED_AIR_CSV)
    print("=" * 60)
    return len(new_df)


def _day_after(date_str: str) -> str:
    d = pd.to_datetime(date_str) + timedelta(days=1)
    return d.strftime('%Y-%m-%d')


def rollback(what='weather'):
    """回滚到 backup/ 目录中最新备份"""
    pattern = 'merged_weather_data_*.csv' if what == 'weather' else 'merged_air_quality_data_*.csv'
    target = MERGED_CSV if what == 'weather' else MERGED_AIR_CSV
    backups = sorted(Path(BACKUP_DIR).glob(pattern))
    if not backups:
        logger.error('找不到 %s 备份文件，请先运行一次增量更新' % what)
        return

    latest = backups[-1]
    shutil.copy2(latest, target)
    logger.info('已回滚 %s 到: %s' % (what, latest.name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='增量气象/空气质量更新')
    parser.add_argument('--auto', action='store_true', help='从 MySQL/CSV 末次日期次日续爬（推荐）')
    parser.add_argument('--since', type=str, help='指定起始日期 YYYY-MM-DD')
    parser.add_argument('--until', type=str, help='指定结束日期 YYYY-MM-DD（默认今天）')
    parser.add_argument('--weather-until', type=str, help='气象结束日期（覆盖 --until）')
    parser.add_argument('--air-until', type=str, help='空气结束日期（覆盖 --until）')
    parser.add_argument('--days', type=int, default=None, help='爬取最近 N 天（未指定 --auto/--since 时默认 30）')
    parser.add_argument('--weather', action='store_true', help='仅更新气象')
    parser.add_argument('--air', action='store_true', help='仅更新空气质量')
    parser.add_argument('--all', action='store_true', help='气象 + 空气质量')
    parser.add_argument('--no-interpolate', action='store_true', help='气象：禁用插值填充')
    parser.add_argument('--rollback', choices=['weather', 'air'], help='回滚 CSV 备份')
    args = parser.parse_args()

    if args.rollback:
        rollback(args.rollback)
        sys.exit(0)

    do_weather = args.weather or args.all
    do_air = args.air or args.all
    if not do_weather and not do_air:
        do_weather = True

    use_auto = args.auto or (args.since is None and args.days is None)

    weather_count = 0
    if do_weather:
        start, end, reason = resolve_date_range(
            since=args.since,
            until=args.weather_until or args.until,
            days=args.days,
            auto=use_auto,
            csv_path=MERGED_CSV,
            mysql_table='weather_data',
            fallback_since=_day_after(WEATHER_DATA_LAST_DATE),
        )
        print('气象：%s' % reason)
        weather_count = run_weather_update(start, end, use_interpolation=not args.no_interpolate)

    if do_air:
        start, end, reason = resolve_date_range(
            since=args.since,
            until=args.air_until or args.until,
            days=args.days,
            auto=use_auto,
            csv_path=MERGED_AIR_CSV,
            mysql_table='air_quality_data',
            fallback_since=_day_after(AIR_DATA_LAST_DATE),
        )
        print('空气：%s' % reason)
        run_air_update(start, end)

    if weather_count > 0:
        print("\n重新生成派生数据（行业指数）...")
        regenerate_derived_data()
        print("\n提示: 建议运行 backend 数据流水线更新预测模型")
        print("  python backend/scripts/rebuild_features.py")
        print("  python backend/scripts/retrain_model.py")
        print("  python backend/scripts/generate_forecasts.py")
