#!/usr/bin/env bash
# Hive VM：HDFS 上传 → Hive 建表分析 → 导出 ADS 表
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$SCRIPT_DIR"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
fi

HDFS_USER="${HDFS_USER:?请在 config.env 中设置 HDFS_USER}"

if ! command -v hive >/dev/null 2>&1; then
  echo "ERROR: 当前 VM 无 hive 命令，请在 Hive 虚拟机执行此脚本"
  exit 1
fi

run_hive() {
  local sql_file="$1"
  echo ""
  echo "==> HIVE: $(basename "$sql_file")"
  hive --hiveconf hdfs_user="$HDFS_USER" -f "$sql_file"
}

echo "========== Step 1: HDFS 上传 =========="
bash "$BIGDATA_DIR/hdfs/upload.sh"
bash "$BIGDATA_DIR/hdfs/verify.sh"

echo ""
echo "========== Step 2: Hive 分析 =========="
run_hive "$BIGDATA_DIR/hive/00_create_database.sql"
run_hive "$BIGDATA_DIR/hive/01_create_ods.sql"
run_hive "$BIGDATA_DIR/hive/02_analysis_monthly_trend.sql"
run_hive "$BIGDATA_DIR/hive/03_analysis_disaster_pattern.sql"
run_hive "$BIGDATA_DIR/hive/04_analysis_weather_aqi_join.sql"

echo ""
echo "========== Step 3: 导出 Hive 结果 =========="
bash "$BIGDATA_DIR/hive/export_results.sh"

echo ""
echo "========== Hive VM 流水线完成 =========="
hive -e "USE ${HIVE_DB:-weather_dw}; SHOW TABLES;"
