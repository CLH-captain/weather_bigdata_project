#!/usr/bin/env bash
# HDFS 已上传时：只跑 Spark 任务 + 导出
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$SCRIPT_DIR"

if [[ -f "$BIGDATA_DIR/env.spark_vm.sh" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/env.spark_vm.sh"
fi
if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
fi

echo "========== Spark 任务（跳过 HDFS 上传）=========="
spark-submit "$BIGDATA_DIR/spark/job01_extreme_weather.py"
spark-submit "$BIGDATA_DIR/spark/job02_feature_engineering.py"
bash "$BIGDATA_DIR/spark/export_spark_results.sh"
echo "========== 完成 =========="
