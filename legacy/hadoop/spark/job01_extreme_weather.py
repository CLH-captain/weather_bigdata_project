# -*- coding: utf-8 -*-
"""
Spark Job 1：极端天气事件检测

功能：基于城市日级气象数据，使用 P95 分位数阈值 + 7 天滚动窗口，
      检测极端高温和极端降水事件。

计算流程：
  1. 读取 HDFS 上城市日级气象 CSV 数据
  2. 按城市计算 P95 最高温度阈值（percentile_approx 近似分位数）
  3. 按城市 + 日期排序，计算 7 天滚动平均最高/最低温
  4. 标记极端高温（当日最高温 >= P95 阈值）
  5. 标记极端灾害（当日降水量 >= 25mm）
  6. 筛选并输出标记为极端的记录到 HDFS

关键设计：
  - percentile_approx(column, 0.95)：使用近似算法，内存效率高，适合大数据量
  - 7 天滚动窗口：Window.rowsBetween(-6, 0) 取当前行及前 6 天
  - broadcast join：P95 阈值表很小，广播到各 Executor 避免 Shuffle

输出字段：
  city, date, day_weather, max_temp, min_temp,
  rolling_7d_avg_max, rolling_7d_avg_min, p95_max_temp,
  is_extreme_heat, is_extreme_disaster

执行方式：
  spark-submit bigdata/spark/job01_extreme_weather.py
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
    spark, cfg = build_spark_session('extreme_weather_detection')

    # 拼接 HDFS 输入路径（daily_city 目录下所有 CSV 文件）
    hdfs_csv = '{}/dwd/weather/daily_city/*.csv'.format(cfg['hdfs_base'])

    # ── 2. 读取并清洗数据 ──
    df = (
        spark.read.option('header', True).option('inferSchema', True).csv(hdfs_csv)
        .withColumn('dt', F.to_date('date'))                        # 转换日期格式
        .filter(F.col('dt').isNotNull() & (F.col('city') != ''))    # 过滤空值记录
        .withColumn(
            'is_disaster',
            F.when(F.col('total_precip_1h') >= 25, 1).otherwise(0)  # 降水量 >= 25mm 标记为灾害
        )
    )
    df.cache()  # 缓存到内存，后续多次使用

    # ── 3. 按城市计算 P95 高温阈值 ──
    # 使用 percentile_approx 近似分位数（比 exact percentile 效率高，适合大规模数据）
    thresholds = (
        df.groupBy('city')
        .agg(F.expr('percentile_approx(max_temp, 0.95)').alias('p95_max_temp'))
    )

    # ── 4. 定义窗口函数：按城市分组、按日期排序、取前 7 天（含当天） ──
    w = Window.partitionBy('city').orderBy('dt').rowsBetween(-6, 0)

    # ── 5. 特征增强：滚动平均 + 阈值判断 ──
    enriched = (
        df
        # 7 天滚动平均最高/最低温度
        .withColumn('rolling_7d_avg_max', F.round(F.avg('max_temp').over(w), 2))
        .withColumn('rolling_7d_avg_min', F.round(F.avg('min_temp').over(w), 2))
        # broadcast join 将小表（P95 阈值）广播到各节点，避免 Shuffle
        .join(F.broadcast(thresholds), on='city', how='left')
        # 标记极端高温：当日最高温 >= 该城市的 P95 阈值
        .withColumn(
            'is_extreme_heat',
            F.when(F.col('max_temp') >= F.col('p95_max_temp'), 1).otherwise(0),
        )
        # 标记极端灾害：降水量 >= 25mm（复用前面 is_disaster 标记）
        .withColumn(
            'is_extreme_disaster',
            F.when(F.col('is_disaster') == 1, 1).otherwise(0),
        )
    )

    # ── 6. 筛选极端事件并输出 ──
    result = (
        enriched.filter((F.col('is_extreme_heat') == 1) | (F.col('is_extreme_disaster') == 1))
        .select(
            'city', 'date',
            F.lit('').alias('day_weather'),      # 占位列，保持输出结构一致
            'max_temp', 'min_temp',
            'rolling_7d_avg_max', 'rolling_7d_avg_min',
            'p95_max_temp',
            'is_extreme_heat', 'is_extreme_disaster',
        )
        .orderBy(F.col('max_temp').desc())       # 按最高温降序，极端高温排前面
    )

    # ── 7. 写回 HDFS ──
    output = '{}/spark/output/extreme_events'.format(cfg['hdfs_base'])
    result.write.mode('overwrite').option('header', True).csv(output)
    print('extreme_events written: {}'.format(output))
    print('count: {}'.format(result.count()))
    result.show(10, truncate=False)  # 打印前 10 条预览

    spark.stop()


if __name__ == '__main__':
    main()
