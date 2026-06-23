"""MySQL 表结构升级（与 clean/overlap CSV 字段对齐）。"""


def ensure_columns(conn, table: str, columns: list[tuple[str, str]]) -> None:
    cur = conn.cursor()
    cur.execute(f'SHOW COLUMNS FROM {table}')
    existing = {row[0] for row in cur.fetchall()}
    for col, defn in columns:
        if col not in existing:
            cur.execute(f'ALTER TABLE {table} ADD COLUMN {col} {defn}')
    conn.commit()
    cur.close()


def ensure_weather_daily_schema(conn) -> None:
    ensure_columns(conn, 'weather_data', [
        ('avg_temp', 'FLOAT NULL AFTER min_temp'),
        ('is_rainy', 'TINYINT NULL AFTER precipitation'),
        ('obs_hours', 'INT NULL AFTER pressure_hpa'),
        ('station_count', 'INT NULL AFTER obs_hours'),
        ('wind_speed_ms', 'FLOAT NULL AFTER wind_direction'),
        ('pressure_hpa', 'FLOAT NULL AFTER wind_level'),
    ])


def ensure_air_daily_schema(conn) -> None:
    ensure_columns(conn, 'air_quality_data', [
        ('valid_hours', 'INT NULL AFTER o3'),
    ])


def ensure_weather_hourly_schema(conn) -> None:
    ensure_columns(conn, 'weather_hourly', [
        ('pressure_hpa', 'FLOAT NULL AFTER dew_point_c'),
    ])


def ensure_air_hourly_schema(conn) -> None:
    ensure_columns(conn, 'air_hourly', [
        ('air_quality', 'VARCHAR(10) NULL AFTER aqi'),
        ('no2', 'FLOAT NULL AFTER pm10'),
        ('so2', 'FLOAT NULL AFTER no2'),
        ('co', 'FLOAT NULL AFTER so2'),
        ('o3', 'FLOAT NULL AFTER co'),
    ])
