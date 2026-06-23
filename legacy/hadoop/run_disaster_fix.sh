#!/usr/bin/env bash
# 仅重建 DWD 灾害字段 + 灾害规律 ADS + 导出该表（Hive VM，HDFS 已有时）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$SCRIPT_DIR"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
fi

HDFS_USER="${HDFS_USER:?请在 config.env 中设置 HDFS_USER}"
EXPORT_DIR="${BIGDATA_DIR}/data/export"
DB="${HIVE_DB:-weather_dw}"

run_hive() {
  echo ""
  echo "==> HIVE: $(basename "$1")"
  hive --hiveconf hdfs_user="$HDFS_USER" -f "$1"
}

echo "========== 重建 DWD + 灾害规律 ADS =========="
run_hive "$BIGDATA_DIR/hive/01_create_ods.sql"
run_hive "$BIGDATA_DIR/hive/03_analysis_disaster_pattern.sql"

mkdir -p "$EXPORT_DIR"
outfile="$EXPORT_DIR/ads_disaster_pattern.csv"
echo ""
echo "==> 导出 ${DB}.ads_disaster_pattern -> ${outfile}"
hive --hiveconf hive.cli.print.header=true -e \
  "SELECT * FROM ${DB}.ads_disaster_pattern" \
  | sed 's/\t/,/g' > "$outfile"
wc -l "$outfile"
ls -lh "$outfile"
