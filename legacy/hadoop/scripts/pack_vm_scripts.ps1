# 打包 Hive VM / Spark VM 脚本（不含数据，约几十 KB）
# 在项目根目录执行:
#   powershell -ExecutionPolicy Bypass -File bigdata/scripts/pack_vm_scripts.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent

$HiveTar = Join-Path $Root "hive_vm_scripts.tar"
$SparkTar = Join-Path $Root "spark_vm_scripts.tar"

if (Test-Path $HiveTar) { Remove-Item $HiveTar -Force }
if (Test-Path $SparkTar) { Remove-Item $SparkTar -Force }

Write-Host "==> 打包 Hive VM 脚本 ..."
tar -cf $HiveTar `
  -C $Root `
  bigdata/hdfs `
  bigdata/hive `
  bigdata/run_hive_vm.sh `
  bigdata/run_hive_only.sh `
  bigdata/run_disaster_fix.sh `
  bigdata/config.hive_vm.env.example `
  bigdata/config.example.env

Write-Host "==> 打包 Spark VM 脚本 ..."
tar -cf $SparkTar `
  -C $Root `
  bigdata/hdfs `
  bigdata/spark `
  bigdata/run_spark_vm.sh `
  bigdata/run_spark_only.sh `
  bigdata/setup_spark_vm.sh `
  bigdata/env.spark_vm.sh `
  bigdata/config.spark_vm.env.example `
  bigdata/config.example.env

$hiveKb = [math]::Round((Get-Item $HiveTar).Length / 1KB, 1)
$sparkKb = [math]::Round((Get-Item $SparkTar).Length / 1KB, 1)

Write-Host ""
Write-Host "完成:"
Write-Host "  $HiveTar  ($hiveKb KB)  -> 上传到 Hive VM"
Write-Host "  $SparkTar ($sparkKb KB) -> 上传到 Spark VM"
Write-Host ""
Write-Host "数据包仍用: python bigdata/scripts/prepare_hdfs_bundle.py"
Write-Host "分卷上传:   powershell -File bigdata/scripts/split_bundle_for_web.ps1"
