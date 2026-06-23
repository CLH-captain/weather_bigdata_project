# -*- coding: utf-8 -*-
"""
Spark Job 2：特征工程 —— 为机器学习模型准备训练数据集

功能：将气象日级数据与空气质量数据做 LEFT JOIN，使用窗口函数生成时间特征、
      滞后特征、滚动统计特征和预测目标，输出可直接用于模型训练的特征表。

特征类型说明：
  1. 时间特征：month_num（月份）、season_num（季节 1-4）、weekday_num（星期几）
  2. 滞后特征：前 1/2/3 天的最高/最低气温（lag1~lag3）
  3. 滚动统计：7 天滚动平均最高温、最低温、AQI
  4. 预测目标：下一天的最高/最低气温（lead(1)），即 T+1 日目标

数据关联：
  - 气象数据（weather） LEFT JOIN 空气质量数据（air）按 city + date
  - LEFT JOIN 保证气象数据完整性，无空气质量记录时 AQI 为 NULL

窗口定义：
  - Window w：  按城市分组、按日期排序，用于 lag/lead 位移
  - Window w7： 按城市分组、按日期排序、取前 7 天（含当天），用于滚动平均

过滤条件：
  - 丢弃 max_temp_lag3 为 NULL 的行（每个城市前 3 天无足够滞后值）
  - 丢弃 lead(1) 为 NULL 的行（每个城市最后 1 天无次日目标值）

输出字段（共 16 列）：
  city, feature_date, month_num, season_num, weekday_num,
  max_temp_lag1, max_temp_lag2, max_temp_lag3,
  min_temp_lag1, min_temp_lag2, min_temp_lag3,
  avg_max_temp_7d, avg_min_temp_7d, avg_aqi_7d,
  target_max_temp, target_min_temp

执行方式：
  spark-submit bigdata/spark/job02_feature_engineering.py
"""

import os
import sys

from pyspark.sql import functions as F
from pyspark.sql.window import Window

# 将当前目录加入 sys.path，确保能导入 spark_utils
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from spark_utils import build_spark_session


def main():
    # ── 1. 初始化 SparkSession ──
    spark, cfg = build_spark_session('weather_feature_engineering')

    # HDFS 输入路径
    weather_path = '{}/dwd/weather/daily_city/*.csv'.format(cfg['hdfs_base'])
    air_path = '{}/dwd/air/daily/*.csv'.format(cfg['hdfs_base'])

    # ── 2. 读取气象日级数据 ──
    weather = (
        spark.read.option('header', True).option('inferSchema', True).csv(weather_path)
        .withColumn('dt', F.to_date('date'))                   # 转换日期列
        .filter(F.col('dt').isNotNull() & (F.col('city') != ''))  # 清洗空值
    )

    # ── 3. 读取空气质量日级数据（仅提取关键列） ──
    air = (
        spark.read.option('header', True).option('inferSchema', True).csv(air_path)
        .select(
            'city',
            'date',
            F.col('aqi_mean').alias('aqi'),     # 重命名为简短列名
            F.col('pm25_mean').alias('pm25'),
        )
    )

    # ── 4. LEFT JOIN 合并两张表 ──
    # 以 weather 为主表，airs 不匹配的 AQI 置 NULL
    joined = weather.join(air, on=['city', 'date'], how='left')

    # ── 5. 定义窗口函数 ──
    w = Window.partitionBy('city').orderBy('dt')               # 用于 lag/lead（前/后 N 行）
    w7 = w.rowsBetween(-6, 0)                                  # 用于 7 天滚动平均

    # ── 6. 特征生成 ──
    features = (
        joined
        # ---- 时间特征 ----
        .withColumn('month_num', F.month('dt'))                # 月份（1-12）
        .withColumn(
            'weekday_num',
            F.expr("cast(date_format(dt, 'u') as int)")        # 星期几（1=周一 ~ 7=周日）
        )
        .withColumn(
            'season_num',
            F.when(F.col('month_num').isin(3, 4, 5), 1)        # 春季：3-5 月
            .when(F.col('month_num').isin(6, 7, 8), 2)         # 夏季：6-8 月
            .when(F.col('month_num').isin(9, 10, 11), 3)       # 秋季：9-11 月
            .otherwise(4),                                     # 冬季：12/1/2 月
        )
        # ---- 滞后特征：前 1/2/3 天的气温（捕捉短期趋势） ----
        .withColumn('max_temp_lag1', F.lag('max_temp', 1).over(w))
        .withColumn('max_temp_lag2', F.lag('max_temp', 2).over(w))
        .withColumn('max_temp_lag3', F.lag('max_temp', 3).over(w))
        .withColumn('min_temp_lag1', F.lag('min_temp', 1).over(w))
        .withColumn('min_temp_lag2', F.lag('min_temp', 2).over(w))
        .withColumn('min_temp_lag3', F.lag('min_temp', 3).over(w))
        # ---- 7 天滚动平均特征（捕捉中期趋势） ----
        .withColumn('avg_max_temp_7d', F.round(F.avg('max_temp').over(w7), 2))
        .withColumn('avg_min_temp_7d', F.round(F.avg('min_temp').over(w7), 2))
        .withColumn('avg_aqi_7d', F.round(F.avg('aqi').over(w7), 2))
        # ---- 预测目标：下一天（T+1）的气温 ----
        .withColumn('target_max_temp', F.lead('max_temp', 1).over(w))
        .withColumn('target_min_temp', F.lead('min_temp', 1).over(w))
        # ---- 过滤：丢弃滞后特征不足的行（每个城市前 3 天 + 最后 1 天） ----
        .filter(F.col('max_temp_lag3').isNotNull())
    )

    # ── 7. 缓存并输出到 HDFS ──
    features.cache()
    output = '{}/spark/output/train_features'.format(cfg['hdfs_base'])
    (
        features.select(
            'city',
            F.col('dt').alias('feature_date'),     # 特征日期（T 日）
            'month_num', 'season_num', 'weekday_num',
            'max_temp_lag1', 'max_temp_lag2', 'max_temp_lag3',
            'min_temp_lag1', 'min_temp_lag2', 'min_temp_lag3',
            'avg_max_temp_7d', 'avg_min_temp_7d', 'avg_aqi_7d',
            'target_max_temp', 'target_min_temp',
        )
        .write.mode('overwrite').option('header', True).csv(output)
    )
    row_count = features.count()
    print('train_features written: {}'.format(output))
    print('count: {}'.format(row_count))
    spark.stop()


if __name__ == '__main__':
    main()
