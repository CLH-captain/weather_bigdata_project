# -*- coding: utf-8 -*-
"""
Spark 作业共享工具模块（兼容 Python 2.7 + Spark 2.1）

提供两个核心函数：
  1. load_config()：从环境变量或 config.env 文件加载 HDFS/Spark 配置
  2. build_spark_session()：创建 PySpark SparkSession 实例

配置来源优先级：环境变量 > config.env 文件 > 代码默认值
"""

import os


def _bigdata_dir():
    """返回 bigdata 项目根目录（spark_utils.py 的上级目录的上级目录）"""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_config():
    """
    加载 HDFS / Spark 配置
    
    优先级：环境变量 > config.env 文件 > 代码默认值
    
    配置项说明：
        hdfs_user    - HDFS 用户名，用于拼接 HDFS 路径
        hdfs_base    - HDFS 基础路径，所有数据文件存放于此
        hive_db      - Hive 数据库名，Spark SQL 使用
        spark_master - Spark master 地址（local[*] / yarn / spark://...）
    
    返回：
        dict: 包含上述四个键的配置字典
    """
    bigdata_dir = _bigdata_dir()
    # 从环境变量读取配置，无则使用默认值
    cfg = {
        'hdfs_user': os.getenv('HDFS_USER', 'your_username'),
        'hdfs_base': os.getenv('HDFS_BASE', '/user/your_username/weather'),
        'hive_db': os.getenv('HIVE_DB', 'weather_dw'),
        'spark_master': os.getenv('SPARK_MASTER', 'local[*]'),
    }
    # 尝试从 config.env 文件覆盖配置（环境变量优先级更高）
    env_file = os.path.join(bigdata_dir, 'config.env')
    if os.path.isfile(env_file):
        with open(env_file, 'r') as f:
            for line in f:
                line = line.strip()
                # 跳过空行、注释行、无等号行
                if not line or line.startswith('#') or '=' not in line:
                    continue
                key, value = line.split('=', 1)
                key = key.strip().lower()
                value = value.strip()
                if key == 'hdfs_user':
                    cfg['hdfs_user'] = value
                elif key == 'hdfs_base':
                    cfg['hdfs_base'] = value
                elif key == 'hive_db':
                    cfg['hive_db'] = value
                elif key == 'spark_master':
                    cfg['spark_master'] = value
    # 如果 hdfs_base 还是模板占位符，用用户名替换
    if '${' in cfg['hdfs_base'] and cfg['hdfs_user'] not in ('your_username', ''):
        cfg['hdfs_base'] = '/user/{}/weather'.format(cfg['hdfs_user'])
    return cfg


def build_spark_session(app_name):
    """
    创建 PySpark SparkSession 实例
    
    参数：
        app_name (str): Spark 应用名称，会显示在 YARN UI / Spark UI 中
    
    返回：
        tuple: (SparkSession 实例, 配置字典)
    
    关键配置：
        - shuffle.partitions = 8：控制 Shuffle 分区数，适配中小集群
        - YARN 模式下自动启用 Hive 支持（enableHiveSupport）
        - 环境变量 ENABLE_HIVE_SUPPORT=1 可强制启用在 local 模式下也启用 Hive
    """
    from pyspark.sql import SparkSession

    cfg = load_config()
    builder = (
        SparkSession.builder
        .appName(app_name)
        .master(cfg['spark_master'])
        .config('spark.sql.shuffle.partitions', '8')   # Shuffle 分区数，控制并行度
    )
    # YARN 模式或手动开启时启用 Hive 支持（可直接读写 Hive 表）
    if cfg['spark_master'].startswith('yarn') or os.getenv('ENABLE_HIVE_SUPPORT') == '1':
        builder = builder.enableHiveSupport()
    return builder.getOrCreate(), cfg
