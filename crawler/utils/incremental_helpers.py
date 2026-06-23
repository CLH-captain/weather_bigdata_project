# -*- coding: utf-8 -*-
"""增量更新：从 MySQL / merged CSV 推断起始日期。"""
from __future__ import annotations

import os
from datetime import datetime, timedelta

import pandas as pd

from config import DB_CONFIG, OUTPUT_ENCODING
from utils.field_mapper import normalize_date


def connect_db():
    try:
        import mysql.connector
        from mysql.connector import Error

        return mysql.connector.connect(**DB_CONFIG)
    except Exception:
        return None


def get_max_date_from_mysql(table: str) -> datetime | None:
    """table: weather_data | air_quality_data"""
    conn = connect_db()
    if not conn:
        return None
    try:
        cur = conn.cursor()
        cur.execute(f'SELECT MAX(`date`) FROM `{table}`')
        row = cur.fetchone()
        cur.close()
        conn.close()
        if not row or row[0] is None:
            return None
        return pd.to_datetime(row[0]).to_pydatetime()
    except Exception:
        try:
            conn.close()
        except Exception:
            pass
        return None


def get_max_date_from_csv(csv_path: str) -> datetime | None:
    if not csv_path or not os.path.exists(csv_path):
        return None
    try:
        df = pd.read_csv(csv_path, encoding=OUTPUT_ENCODING, usecols=['date'])
        df['date'] = df['date'].apply(normalize_date)
        df = df.dropna(subset=['date'])
        if df.empty:
            return None
        return pd.to_datetime(df['date'].max()).to_pydatetime()
    except Exception:
        return None


def resolve_date_range(
    *,
    since: str | None,
    until: str | None,
    days: int | None,
    auto: bool,
    csv_path: str,
    mysql_table: str,
    fallback_since: str | None = None,
) -> tuple[datetime, datetime, str]:
    """返回 (start_date, end_date, 说明文本)。"""
    end_date = (
        pd.to_datetime(until).to_pydatetime()
        if until
        else datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    )

    if since:
        start_date = pd.to_datetime(since).to_pydatetime()
        reason = f'指定 {since} ~ {end_date.date()}'
        return start_date, end_date, reason

    if auto:
        db_max = get_max_date_from_mysql(mysql_table)
        csv_max = get_max_date_from_csv(csv_path)
        candidates = [d for d in (db_max, csv_max) if d is not None]
        if candidates:
            last = max(candidates)
            start_date = last + timedelta(days=1)
            src = 'MySQL' if db_max == last else 'CSV'
            if db_max and csv_max and db_max.date() != csv_max.date():
                src = f'MySQL({db_max.date()})与CSV({csv_max.date()})取较晚'
            reason = f'自动续爬：{last.date()}（{src}）→ {start_date.date()} ~ {end_date.date()}'
            return start_date, end_date, reason
        if fallback_since:
            start_date = pd.to_datetime(fallback_since).to_pydatetime()
            reason = f'默认 {fallback_since} ~ {end_date.date()}'
            return start_date, end_date, reason

    use_days = days if days is not None else 30
    start_date = end_date - timedelta(days=use_days)
    reason = f'最近 {use_days} 天，至 {end_date.date()}'
    return start_date, end_date, reason
