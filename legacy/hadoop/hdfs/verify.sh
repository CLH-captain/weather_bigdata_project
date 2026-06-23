#!/usr/bin/env bash
# 检查 HDFS 数据完整性
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$(dirname "$SCRIPT_DIR")"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
else
  echo "ERROR: 缺少 bigdata/config.env"
  exit 1
fi

HDFS_BASE="${HDFS_BASE:-/user/${HDFS_USER}/weather}"

echo "==> HDFS 路径: $HDFS_BASE"
echo ""
echo "==> 目录大小:"
hdfs dfs -du -h "$HDFS_BASE" || { echo "FAIL: 路径不存在"; exit 1; }

echo ""
echo "==> 抽样文件:"
hdfs dfs -ls -R "$HDFS_BASE" 2>/dev/null | head -25 || true

sample_csv() {
  local subdir="$1"
  local label="$2"
  local sample
  sample="$(hdfs dfs -ls "$HDFS_BASE/$subdir" 2>/dev/null | awk '/\.csv$/ {print $8; exit}')"
  echo ""
  echo "==> 抽样 $label (前 2 行):"
  if [[ -n "$sample" ]]; then
    hdfs dfs -cat "$sample" 2>/dev/null | head -2 || true
  else
    echo "WARN: $subdir 下无 CSV 文件"
  fi
}

sample_csv "dwd/weather/daily_city" "dwd/weather/daily_city"
sample_csv "dwd/air/daily" "dwd/air/daily"

echo ""
echo "VERIFY OK"
