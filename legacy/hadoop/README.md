# 大数据模块

> **双 VM 架构**：Hive VM 跑 Hive SQL，Spark VM 跑 Spark 任务。

## 目录结构

```
bigdata/
├── data/                   # 本地生成（git 忽略）
│   ├── raw/
│   ├── warehouse/
│   ├── hdfs_bundle/
│   └── hdfs_bundle_parts/
├── hdfs/                   # HDFS 上传与校验
├── hive/                   # Hive DDL + 分析 SQL
├── spark/                  # PySpark 作业
├── scripts/
│   ├── prepare_hdfs_bundle.py
│   ├── split_bundle_for_web.py
│   ├── split_bundle_for_web.ps1
│   └── pack_vm_scripts.ps1
├── run_hive_vm.sh          # Hive VM 一键流水线
├── run_hive_only.sh        # 跳过 HDFS 上传，只跑 Hive
├── run_disaster_fix.sh     # 重建灾害规律 ADS 并导出
├── run_spark_vm.sh         # Spark VM 一键流水线
├── run_spark_only.sh       # 跳过 HDFS 上传，只跑 Spark
├── setup_spark_vm.sh       # Spark VM 环境初始化
├── config.hive_vm.env.example
├── config.spark_vm.env.example
└── docs/                # platform_env.txt；操作说明见 docs/操作说明书.md
```

## 本地准备

```powershell
python bigdata/scripts/prepare_hdfs_bundle.py --no-raw
powershell -File bigdata/scripts/split_bundle_for_web.ps1
powershell -File bigdata/scripts/pack_vm_scripts.ps1
```

## VM 执行

| 虚拟机 | 命令 |
|--------|------|
| Hive VM | `bash bigdata/run_hive_vm.sh` |
| Spark VM | `bash bigdata/run_spark_vm.sh` |

详细步骤见 [docs/操作说明书.md](../docs/操作说明书.md) 第 7～9 节。

## 数据规模

| 指标 | 数值 |
|------|------|
| 空气小时级 | 约 3165 万条 |
| 加工层体积 | 约 4.6 GB |
| 任务书要求 | 已满足 |
