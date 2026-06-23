# 将 hdfs_bundle 分卷压缩，便于普开网页端上传（每卷约 500MB）
# 用法（项目根目录 PowerShell）:
#   powershell -ExecutionPolicy Bypass -File bigdata/scripts/split_bundle_for_web.ps1

$Root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$Bundle = Join-Path $Root "bigdata\data\hdfs_bundle"
$OutDir = Join-Path $Root "bigdata\data\hdfs_bundle_parts"

if (-not (Test-Path $Bundle)) {
    Write-Error "未找到 $Bundle，请先运行 prepare_hdfs_bundle.py"
    exit 1
}

if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
New-Item -ItemType Directory -Path $OutDir | Out-Null

$Archive = Join-Path $OutDir "hdfs_bundle.7z"
Write-Host "压缩分卷中（需安装 7-Zip，体积约 4.6GB -> 若干 500MB 分卷）..."
Write-Host "输出目录: $OutDir"

$7z = @(
    "${env:ProgramFiles}\7-Zip\7z.exe",
    "${env:ProgramFiles(x86)}\7-Zip\7z.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if ($7z) {
    Push-Location (Split-Path $Bundle -Parent)
    & $7z a -t7z -v500m $Archive "hdfs_bundle"
    Pop-Location
} else {
    Write-Host "未检测到 7-Zip，改用 Python 分卷脚本 ..."
    $py = Join-Path $Root ".venv\Scripts\python.exe"
    if (-not (Test-Path $py)) { $py = "python" }
    & $py (Join-Path $Root "bigdata\scripts\split_bundle_for_web.py")
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "完成。请将 $OutDir 下的所有分卷文件通过普开网页「文件上传」传到 master 的 ~/ 目录。"
Write-Host "VM 上解压见 docs/操作说明书.md 第 6 节。"
