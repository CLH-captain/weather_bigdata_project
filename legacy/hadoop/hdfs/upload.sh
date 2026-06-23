#!/usr/bin/env bash
# 将本地 hdfs_bundle 上传到 HDFS（在 VM 上执行，或 Windows 通过 scp 传 bundle 后执行）
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
BIGDATA_DIR="$(dirname "$SCRIPT_DIR")"
ROOT_DIR="$(dirname "$BIGDATA_DIR")"
BUNDLE_DIR="$BIGDATA_DIR/data/hdfs_bundle"

if [[ -f "$BIGDATA_DIR/config.env" ]]; then
  # shellcheck disable=SC1091
  source "$BIGDATA_DIR/config.env"
else
  echo "ERROR: 请先复制 bigdata/config.hive_vm.env.example 为 config.env 并填写 HDFS_USER"
  exit 1
fi

HDFS_BASE="${HDFS_BASE:-/user/${HDFS_USER}/weather}"

if [[ ! -d "$BUNDLE_DIR" ]]; then
  echo "ERROR: 未找到 $BUNDLE_DIR"
  echo "请先在 Windows 本地运行 prepare_hdfs_bundle.py"
  exit 1
fi

echo "==> 创建 HDFS 目录: $HDFS_BASE"
hdfs dfs -mkdir -p "$HDFS_BASE"

echo "==> 上传数据 ..."
hdfs dfs -put -f "$BUNDLE_DIR/"* "$HDFS_BASE/"

echo "==> 上传完成，目录概览:"
hdfs dfs -du -h "$HDFS_BASE"
hdfs dfs -ls -R "$HDFS_BASE" | head -30

echo ""
echo "下一步: bash bigdata/hdfs/verify.sh"
