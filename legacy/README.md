# Legacy 归档

本目录存放 **Hadoop 期末大作业** 时期的代码与文档，仅供查阅参考，**不是**当前素质拓展特色项目的主开发路径。

## 目录

| 路径 | 内容 |
|------|------|
| `hadoop/` | HDFS 上传、Hive 数仓 SQL、PySpark 作业、双 VM 部署脚本 |
| `docs/` | 旧版「江海一鉴」开发文档与操作说明书 |

## 说明

- 原 `bigdata/` 模块已整体迁入 `legacy/hadoop/`
- 分析结果 CSV 仍保留在 `data/hive_export/` 与 `data/spark_export/`，供 `import_bigdata_exports.py` 导入 MySQL
- 新项目方向：时空图神经网络 + 联邦学习，详见根目录 [README.md](../README.md)
