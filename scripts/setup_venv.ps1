# 在项目根目录创建统一 .venv
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$VenvDir = Join-Path $Root ".venv"

Write-Host "Project root: $Root"

if (Test-Path $VenvDir) {
    Write-Host "SKIP: .venv already exists (delete it first to recreate)"
} else {
    Write-Host "Creating .venv ..."
    python -m venv $VenvDir
}

$Pip = Join-Path $VenvDir "Scripts\pip.exe"
$Py = Join-Path $VenvDir "Scripts\python.exe"

Write-Host "Installing requirements (Tsinghua mirror) ..."
& $Pip install -i https://pypi.tuna.tsinghua.edu.cn/simple `
    -r (Join-Path $Root "requirements.txt")

Write-Host "Verify imports ..."
& $Py -c "import flask, pymysql, sklearn, requests, bs4, pandas; print('unified venv OK')"

Write-Host "Interpreter path:"
Write-Host $Py
