#!/usr/bin/env bash
# 从 HDFS 拉取 Spark 输出到 bigdata/data/export/
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$(dirname "$SCRIPT_DIR")"
EXPORT_DIR="$BIGDATA_DIR/data/export"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
fi

HDFS_BASE="${HDFS_BASE:-/user/${HDFS_USER:-$USER}/weather}"
mkdir -p "$EXPORT_DIR"

getmerge() {
  local hdfs_dir="$1"
  local outfile="$2"
  if hdfs dfs -test -d "$hdfs_dir" 2>/dev/null; then
    echo "==> $hdfs_dir -> $outfile"
    hdfs dfs -getmerge "$hdfs_dir" "$outfile"
    wc -l "$outfile"
  else
    echo "WARN: 目录不存在，跳过: $hdfs_dir"
  fi
}

getmerge "${HDFS_BASE}/spark/output/extreme_events" "$EXPORT_DIR/ads_extreme_events.csv"
getmerge "${HDFS_BASE}/spark/output/train_features" "$EXPORT_DIR/train_features.csv"

echo ""
echo "导出目录: $EXPORT_DIR"
ls -lh "$EXPORT_DIR" 2>/dev/null || true
