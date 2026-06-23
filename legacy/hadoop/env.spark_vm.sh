#!/usr/bin/env bash
# Spark VM 环境变量（普开常见路径，按实际安装位置修改）
export JAVA_HOME="${JAVA_HOME:-/usr/java/jdk1.8.0_131}"
export HADOOP_HOME="${HADOOP_HOME:-/home/zkpk/hadoop-2.7.3}"
export SPARK_HOME="${SPARK_HOME:-/home/zkpk/spark-2.1.1-bin-hadoop2.7}"
export PATH="$JAVA_HOME/bin:$HADOOP_HOME/bin:$HADOOP_HOME/sbin:$SPARK_HOME/bin:$PATH"
