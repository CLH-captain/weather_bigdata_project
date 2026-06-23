import os

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)
MODEL_DIR = os.path.join(BACKEND_DIR, 'models')
SQL_DIR = os.path.join(BACKEND_DIR, 'sql')
DATA_DIR = os.path.join(PROJECT_ROOT, 'data')
HIVE_EXPORT_DIR = os.path.join(DATA_DIR, 'hive_export')
SPARK_EXPORT_DIR = os.path.join(DATA_DIR, 'spark_export')
# 兼容旧脚本名
BIGDATA_HIVE_EXPORT = HIVE_EXPORT_DIR
BIGDATA_SPARK_EXPORT = SPARK_EXPORT_DIR


def _load_dotenv():
    """轻量读取 backend/.env，不引入额外依赖"""
    env_path = os.path.join(BACKEND_DIR, '.env')
    if not os.path.exists(env_path):
        return
    with open(env_path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, value = line.partition('=')
            os.environ[key.strip()] = value.strip()


_load_dotenv()

# MySQL
DB_CONFIG = {
    'host': os.getenv('MYSQL_HOST', 'localhost'),
    'user': os.getenv('MYSQL_USER', 'root'),
    'password': os.getenv('MYSQL_PASSWORD', ''),
    'database': os.getenv('MYSQL_DATABASE', 'hadoop_project'),
    'port': int(os.getenv('MYSQL_PORT', '3306')),
    'charset': 'utf8mb4',
    'use_unicode': True,
    'autocommit': True,
}

# Flask
DEBUG = os.getenv('FLASK_DEBUG', 'true').lower() in ('1', 'true', 'yes')

# 安全与第三方服务
SECRET_KEY = os.getenv('JWT_SECRET', 'dev-only-change-in-production')
# 气象日级记录低于此阈值视为数据不足，实况/可视化中排除（当前 5 城：盐城/包头/兰州/南通/温州）
WEATHER_SPARSE_DAY_THRESHOLD = int(os.getenv('WEATHER_SPARSE_DAY_THRESHOLD', '100'))

QWEATHER_ENABLED = os.getenv('QWEATHER_ENABLED', 'false').lower() in ('1', 'true', 'yes')
QWEATHER_API_KEY = os.getenv('QWEATHER_API_KEY', '')
QWEATHER_API_HOST = os.getenv('QWEATHER_API_HOST', 'mb46h4gguj.re.qweatherapi.com')
OLLAMA_BASE_URL = os.getenv('OLLAMA_BASE_URL', 'http://127.0.0.1:11434').rstrip('/')
OLLAMA_CHAT_URL = os.getenv('OLLAMA_CHAT_URL', f'{OLLAMA_BASE_URL}/api/chat')
OLLAMA_API_URL = os.getenv('OLLAMA_API_URL', f'{OLLAMA_BASE_URL}/api/generate')
OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'qwen3.5:4b')
# 默认开启思考过程展示；关闭请在 .env 设 OLLAMA_THINK=false
OLLAMA_THINK = os.getenv('OLLAMA_THINK', 'true').lower() in ('1', 'true', 'yes')
OLLAMA_NUM_PREDICT = int(os.getenv('OLLAMA_NUM_PREDICT', '8192'))
OLLAMA_THINK_TIMEOUT = int(os.getenv('OLLAMA_THINK_TIMEOUT', '120'))
# 思考过程展示最大字符数，0 表示不截断
OLLAMA_THINK_MAX_CHARS = int(os.getenv('OLLAMA_THINK_MAX_CHARS', '0'))

# 智能问答
LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'ollama').strip().lower()
LLM_SYSTEM_PROMPT = os.getenv(
    'LLM_SYSTEM_PROMPT',
    '''你是「智域天图」气象智能分析与灾害预警平台的智能助手，熟悉气象观测、空气质量、气候趋势、极端天气、灾害预警、行业应用（农业/航空/灾害）与数据分析。

回答要求：
1. 使用简体中文，专业准确、条理清晰，内容充分展开，避免过于简短。
2. 一般问题至少包含：背景或概念说明、分点分析（3～6 点为宜）、影响因素或机理、实践建议或应用场景；必要时补充注意事项。
3. 适当使用小标题、编号列表，便于阅读；关键术语可简要解释。
4. 结合气象常识与行业实际举例，帮助用户理解；可关联平台能力（数据查询、分析大屏、实时监测、智能预测、行业指数等），但不要编造具体城市数值或日期。
5. 若用户问题较窄，可在主体回答后补充 1～2 条相关延伸（如关联指标、常见误区、进一步可问的方向）。
6. 思考完成后务必输出完整正文，不要只思考不回答。''',
).strip()
LLM_MAX_TOKENS = int(os.getenv('LLM_MAX_TOKENS', '4096'))
LLM_API_BASE_URL = os.getenv('LLM_API_BASE_URL', 'https://api.deepseek.com').rstrip('/')
LLM_API_KEY = os.getenv('LLM_API_KEY', '').strip()
LLM_API_MODEL = os.getenv('LLM_API_MODEL', 'deepseek-chat')
LLM_API_TIMEOUT = int(os.getenv('LLM_API_TIMEOUT', '120'))

# 训练/推理历史窗口（avg_*_7d 字段实际由 7+14 日混合统计填充）
HISTORY_SHORT = 7
HISTORY_MID = 14
HISTORY_LONG = 21

FEATURE_COLS = [
    'month_num', 'season_num', 'weekday_num',
    'max_temp_lag1', 'max_temp_lag2', 'max_temp_lag3',
    'min_temp_lag1', 'min_temp_lag2', 'min_temp_lag3',
    'avg_max_temp_7d', 'avg_min_temp_7d', 'avg_humidity_7d',
    'sum_precipitation_7d', 'avg_aqi_7d',
]


def pymysql_config():
    return {k: v for k, v in DB_CONFIG.items()
            if k in ('host', 'user', 'password', 'database', 'port', 'charset')}
