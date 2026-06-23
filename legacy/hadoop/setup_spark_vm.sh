#!/usr/bin/env bash
# Spark VM 从零初始化（空机器执行一次）
# 前提：~/spark_vm_scripts.tar 已上传；分卷在 ~/bundle_parts/（若不 SKIP 上传）
set -euo pipefail

echo "========== Spark VM 初始化 =========="

mkdir -p ~/hadoop_project ~/bundle_parts

if [[ -f ~/spark_vm_scripts.tar ]]; then
  echo "==> 解压脚本包 ..."
  tar xf ~/spark_vm_scripts.tar -C ~/hadoop_project
else
  echo "ERROR: 未找到 ~/spark_vm_scripts.tar，请先上传到家目录"
  exit 1
fi

BIGDATA=~/hadoop_project/bigdata
chmod +x "$BIGDATA/run_spark_vm.sh" "$BIGDATA/hdfs/"*.sh "$BIGDATA/spark/export_spark_results.sh" 2>/dev/null || true
chmod +x "$BIGDATA/env.spark_vm.sh" 2>/dev/null || true

# shellcheck disable=SC1091
source "$BIGDATA/env.spark_vm.sh"

echo "==> 检查环境 ..."
whoami
hdfs version 2>/dev/null | head -1 || echo "WARN: hdfs 不可用"
spark-submit --version 2>&1 | head -3 || { echo "ERROR: spark-submit 不可用"; exit 1; }

if [[ "${SKIP_DATA_EXTRACT:-0}" != "1" ]]; then
  cd ~/bundle_parts
  if ls hdfs_bundle.tar.part* 1>/dev/null 2>&1; then
    echo "==> 合并分卷 ..."
    cat hdfs_bundle.tar.part* > hdfs_bundle.tar
    ls -lh hdfs_bundle.tar
    echo "==> 解压数据 ..."
    mkdir -p ~/hadoop_project/bigdata/data
    tar xf hdfs_bundle.tar -C ~/hadoop_project/bigdata/data/
    ls ~/hadoop_project/bigdata/data/hdfs_bundle/dwd/air/daily/ | head
  else
    echo "WARN: ~/bundle_parts 无分卷，跳过数据解压（需已有 HDFS 数据或稍后上传）"
  fi
else
  echo "==> 跳过数据解压（SKIP_DATA_EXTRACT=1）"
fi

cd ~/hadoop_project
cp -f bigdata/config.spark_vm.env.example bigdata/config.env
sed -i "s/HDFS_USER=.*/HDFS_USER=$(whoami)/" bigdata/config.env
sed -i "s|HDFS_BASE=.*|HDFS_BASE=/user/$(whoami)/weather|" bigdata/config.env
cat bigdata/config.env

echo ""
echo "========== 初始化完成 =========="
echo "下一步: cd ~/hadoop_project && source bigdata/env.spark_vm.sh && bash bigdata/run_spark_vm.sh"
