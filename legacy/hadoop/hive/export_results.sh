#!/usr/bin/env bash
# 从 Hive ADS 表导出到 bigdata/data/export/（仅 Hive VM 使用）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$(dirname "$SCRIPT_DIR")"
EXPORT_DIR="$BIGDATA_DIR/data/export"
DB="${HIVE_DB:-weather_dw}"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
fi

mkdir -p "$EXPORT_DIR"

export_table() {
  local table="$1"
  local outfile="$EXPORT_DIR/${table}.csv"
  echo "==> 导出 ${DB}.${table} -> ${outfile}"
  hive --hiveconf hive.cli.print.header=true -e \
    "SELECT * FROM ${DB}.${table}" \
    | sed 's/\t/,/g' > "$outfile"
  wc -l "$outfile"
}

export_table ads_city_monthly_trend
export_table ads_disaster_pattern
export_table ads_weather_aqi_corr

echo ""
echo "导出目录: $EXPORT_DIR"
ls -lh "$EXPORT_DIR"
