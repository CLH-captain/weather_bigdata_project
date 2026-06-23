-- ==============================================================================
-- 步骤 00：创建 Hive 数据仓库数据库
-- 功能：在 HDFS 上创建 weather_dw 数据库，作为本项目所有 Hive 表的存储空间
-- 执行方式：hive -hiveconf hdfs_user=你的用户名 -f bigdata/hive/00_create_database.sql
-- 说明：
--   - IF NOT EXISTS：幂等操作，重复执行不会报错
--   - LOCATION 指定 HDFS 物理路径，所有表数据将存储在该目录下
--   - ${hiveconf:hdfs_user} 为命令行传入的 HDFS 用户变量
--   - 执行后自动切换到 weather_dw 库
-- ==============================================================================
CREATE DATABASE IF NOT EXISTS weather_dw
COMMENT '气象大数据仓库'
LOCATION '/user/${hiveconf:hdfs_user}/weather/hive/warehouse';

USE weather_dw;
