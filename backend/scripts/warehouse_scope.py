"""warehouse 城市范围：气象与空气质量均有数据的城市（交集）。"""
from functools import lru_cache
from pathlib import Path

import pandas as pd

from config import PROJECT_ROOT

WAREHOUSE = Path(PROJECT_ROOT) / 'data' / 'warehouse'
WEATHER_DAILY_DIR = WAREHOUSE / 'dwd' / 'weather' / 'daily_city'
AIR_DAILY_DIR = WAREHOUSE / 'dwd' / 'air' / 'daily'


def _cities_from_csv_dir(directory: Path, column: str = 'city') -> set[str]:
    cities: set[str] = set()
    for fp in sorted(directory.glob('*.csv')):
        df = pd.read_csv(fp, usecols=[column], encoding='utf-8-sig')
        cities.update(str(c).strip() for c in df[column].dropna().unique() if str(c).strip())
    return cities


@lru_cache(maxsize=1)
def load_weather_cities() -> frozenset[str]:
    if not WEATHER_DAILY_DIR.exists():
        return frozenset()
    return frozenset(_cities_from_csv_dir(WEATHER_DAILY_DIR, 'city'))


@lru_cache(maxsize=1)
def load_air_cities() -> frozenset[str]:
    if not AIR_DAILY_DIR.exists():
        return frozenset()
    return frozenset(_cities_from_csv_dir(AIR_DAILY_DIR, 'city'))


@lru_cache(maxsize=1)
def load_overlap_cities() -> frozenset[str]:
    """气象 daily_city 与空气 daily 均出现过的城市。"""
    return frozenset(load_weather_cities() & load_air_cities())


def city_in_scope(city: str, scope: frozenset[str]) -> bool:
    return str(city).strip() in scope
