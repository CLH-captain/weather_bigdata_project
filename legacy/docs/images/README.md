# 开发文档插图清单

将图片放入本目录，文件名与 `开发文档说明书.md` 中占位一致即可自动显示。

| 编号 | 文件名 | 建议内容 | 优先级 |
|------|--------|----------|--------|
| 01 | `01-system-architecture.png` | 系统五层架构图（数据源→HDFS→Hive/Spark→MySQL→Web） | ★★★ |
| 02 | `02-project-directory.png` | IDE 或资源管理器中的项目目录截图 | ★★ |
| 03 | `03-data-warehouse-layers.png` | 数据仓库分层示意图（ODS/DWD/ADS） | ★★★ |
| 04 | `04-dual-vm-topology.png` | 双虚拟机总流程图（可直接导出 `操作说明书.md` 第 2 节 Mermaid） | ★★★ |
| 05 | `05-local-env-check.png` | `check_env.ps1` 运行成功截图 | ★★ |
| 06 | `06-mysql-tables.png` | MySQL 中 `hadoop_project` 库表列表 | ★★ |
| 07 | `07-hdfs-du.png` | `hdfs dfs -du -h` 数据量截图 | ★★★ |
| 08 | `08-hive-show-tables.png` | `hive -e "SHOW TABLES"` 结果 | ★★★ |
| 09 | `09-hive-monthly-trend.png` | 月度气温趋势 SQL 查询结果（前 10 行） | ★★★ |
| 10 | `10-hive-disaster-pattern.png` | 灾害规律分析查询结果 | ★★★ |
| 11 | `11-hive-weather-aqi.png` | 天气-空气关联分析结果 | ★★★ |
| 12 | `12-spark-extreme-events.png` | Spark Job01 控制台输出（count + show） | ★★★ |
| 13 | `13-spark-train-features.png` | Spark Job02 控制台输出 | ★★★ |
| 14 | `14-dashboard.png` | 数据大屏全页截图 | ★★★ |
| 15 | `15-weather-analysis.png` | 气象要素分析页 | ★★ |
| 16 | `16-air-quality.png` | 空气质量分析页 | ★★ |
| 17 | `17-prediction.png` | 天气预报/预测页 | ★★ |
| 18 | `18-realtime-map.png` | 实时气象地图页 | ★★ |
| 19 | `19-query-page.png` | 历史数据查询页 | ★★ |
| 20 | `20-warnings.png` | 预警中心页 | ★ |
| 21 | `21-ai-chat.png` | AI 智能问答页 | ★ |
| 22 | `22-hdfs-directory-tree.png` | HDFS 目录树 `hdfs dfs -ls -R` 截图 | ★★ |
| 23 | `23-data-cleaning-flow.png` | 数据清洗流程图（可手绘或 PPT） | ★★ |
| 24 | `24-crawler-sample.png` | 爬虫运行或 CSV 样例（可选模块） | ★ |
| 25 | `25-model-training.png` | `retrain_model.py` 训练指标输出 | ★★ |
| 26 | `26-api-health.png` | 浏览器访问 `/api/health` 返回 JSON | ★ |

**制作建议：**

- 格式：PNG 或 JPG，宽度 ≥ 1200px，文字清晰可读
- 终端截图：深色/浅色背景均可，确保命令与输出完整
- 页面截图：浏览器全屏或主要图表区域，可打码敏感信息
- 架构图：推荐 draw.io、ProcessOn、Visio 或 PPT 导出
