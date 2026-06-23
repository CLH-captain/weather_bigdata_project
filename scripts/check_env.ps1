# 本地环境健康检查
$ErrorActionPreference = "Continue"
$Root = Split-Path $PSScriptRoot -Parent

Write-Host ""
Write-Host "=== Project ==="
Write-Host $Root

function Test-PythonEnv {
    param([string]$Name, [string]$PythonExe, [string[]]$Imports)
    Write-Host ""
    Write-Host "=== $Name ==="
    if (-not (Test-Path $PythonExe)) {
        Write-Host "FAIL: not found $PythonExe"
        return $false
    }
    $importStr = ($Imports -join ",")
    & $PythonExe -c "import $importStr; print('OK:', '$importStr')"
    return ($LASTEXITCODE -eq 0)
}

$ok = $true
$rootVenv = Join-Path $Root ".venv\Scripts\python.exe"

if (Test-Path $rootVenv) {
    $ok = (Test-PythonEnv "unified .venv" $rootVenv @("flask","pymysql","sklearn","requests","bs4","pandas")) -and $ok
} else {
    Write-Host ""
    Write-Host "=== unified .venv ==="
    Write-Host "FAIL: not found — run scripts/setup_venv.ps1 first"
    $ok = $false
}

Write-Host ""
Write-Host "=== Data (warehouse) ==="
$overlap = Join-Path $Root "data\warehouse\clean\overlap\manifest.json"
if (Test-Path $overlap) {
    Write-Host "OK: clean/overlap manifest exists"
} else {
    Write-Host "WARN: run clean_overlap_data.py or copy warehouse data first"
}

Write-Host ""
Write-Host "=== Backend .env ==="
$envFile = Join-Path $Root "backend\.env"
if (Test-Path $envFile) {
    Write-Host "OK: backend/.env"
} else {
    Write-Host "WARN: copy backend/.env.example to backend/.env"
}

Write-Host ""
if ($ok) { Write-Host "RESULT: local env OK" } else { Write-Host "RESULT: check failures above" }
