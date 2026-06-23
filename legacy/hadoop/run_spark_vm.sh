#!/usr/bin/env bash
# Spark VM：HDFS 上传（可选）→ Spark 任务 → 导出结果
# 若与 Hive VM 共用同一 HDFS 且数据已上传，设置 SKIP_HDFS_UPLOAD=1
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

if ! command -v spark-submit >/dev/null 2>&1; then
  echo "ERROR: 当前 VM 无 spark-submit，请在 Spark 虚拟机执行此脚本"
  exit 1
fi

if [[ "${SKIP_HDFS_UPLOAD:-0}" != "1" ]]; then
  echo "========== Step 1: HDFS 上传 =========="
  bash "$BIGDATA_DIR/hdfs/upload.sh"
  bash "$BIGDATA_DIR/hdfs/verify.sh"
else
  echo "========== Step 1: 跳过 HDFS 上传（SKIP_HDFS_UPLOAD=1）=========="
  bash "$BIGDATA_DIR/hdfs/verify.sh"
fi

echo ""
echo "========== Step 2: Spark 任务 =========="
spark-submit "$BIGDATA_DIR/spark/job01_extreme_weather.py"
spark-submit "$BIGDATA_DIR/spark/job02_feature_engineering.py"

echo ""
echo "========== Step 3: 导出 Spark 结果 =========="
bash "$BIGDATA_DIR/spark/export_spark_results.sh"

echo ""
echo "========== Spark VM 流水线完成 =========="
echo "Spark 输出: ${HDFS_BASE:-/user/${HDFS_USER:-$USER}/weather}/spark/output/"
