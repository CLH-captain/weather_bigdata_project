#!/usr/bin/env bash
# HDFS 已上传时：只跑 Hive 分析 + 导出（跳过 upload）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$SCRIPT_DIR"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
fi

HDFS_USER="${HDFS_USER:?请在 config.env 中设置 HDFS_USER}"

run_hive() {
  local sql_file="$1"
  echo ""
  echo "==> HIVE: $(basename "$sql_file")"
  hive --hiveconf hdfs_user="$HDFS_USER" -f "$sql_file"
}

echo "========== Hive 分析（跳过 HDFS 上传）=========="
run_hive "$BIGDATA_DIR/hive/00_create_database.sql"
run_hive "$BIGDATA_DIR/hive/01_create_ods.sql"
run_hive "$BIGDATA_DIR/hive/02_analysis_monthly_trend.sql"
run_hive "$BIGDATA_DIR/hive/03_analysis_disaster_pattern.sql"
run_hive "$BIGDATA_DIR/hive/04_analysis_weather_aqi_join.sql"

echo ""
echo "========== 导出 =========="
bash "$BIGDATA_DIR/hive/export_results.sh"

echo ""
hive -e "USE ${HIVE_DB:-weather_dw}; SHOW TABLES;"
