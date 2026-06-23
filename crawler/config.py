import json
import os

CRAWLER_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CRAWLER_DIR)
DATA_DIR = os.path.join(CRAWLER_DIR, 'data_output')
LOG_DIR = os.path.join(CRAWLER_DIR, 'logs')
BACKUP_DIR = os.path.join(CRAWLER_DIR, 'backup')

os.makedirs(DATA_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(BACKUP_DIR, exist_ok=True)

with open(os.path.join(CRAWLER_DIR, 'config.json'), encoding='utf-8') as f:
    _cfg = json.load(f)

CITIES = _cfg['cities']
SPIDER_SETTINGS = _cfg['spider_config']
VALIDATION = _cfg['data_validation']
OUTPUT_ENCODING = _cfg['output']['encoding']

WEATHER_BASE_URL = _cfg['spider_config']['base_url'] + _cfg['spider_config']['weather_path']
AIR_QUALITY_BASE_URL = _cfg['spider_config']['base_url'] + _cfg['spider_config']['air_quality_path']
HEADERS = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}

MERGED_WEATHER_CSV = os.path.join(DATA_DIR, _cfg['output']['weather_merged_file'])
MERGED_AIR_QUALITY_CSV = os.path.join(DATA_DIR, _cfg['output']['air_quality_merged_file'])
TEMP_NEW_DATA_CSV = os.path.join(DATA_DIR, 'temp_new_data.csv')
TEMP_NEW_AIR_DATA_CSV = os.path.join(DATA_DIR, 'temp_new_air_data.csv')

# 已知数据截止日（末次日期的次日为续爬起点，供 --auto 无法读库时使用）
WEATHER_DATA_LAST_DATE = '2025-08-24'
AIR_DATA_LAST_DATE = '2026-06-06'

# 复用 backend 数据库配置（importlib 避免 backend 污染 sys.path 导致 utils 冲突）
def _load_db_config():
    backend_cfg = os.path.join(PROJECT_ROOT, 'backend', 'config.py')
    if os.path.isfile(backend_cfg):
        import importlib.util
        spec = importlib.util.spec_from_file_location('backend_config', backend_cfg)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.DB_CONFIG
    return {
        'host': os.getenv('MYSQL_HOST', 'localhost'),
        'user': os.getenv('MYSQL_USER', 'root'),
        'password': os.getenv('MYSQL_PASSWORD', ''),
        'database': os.getenv('MYSQL_DATABASE', 'hadoop_project'),
        'port': int(os.getenv('MYSQL_PORT', '3306')),
        'charset': 'utf8mb4',
    }


DB_CONFIG = _load_db_config()
