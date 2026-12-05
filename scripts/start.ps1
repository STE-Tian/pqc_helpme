$ErrorActionPreference='Stop'
Set-Location (Split-Path $PSScriptRoot)
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build
docker compose ps
Write-Host '网页 http://127.0.0.1:8080；若未设置密码，运行 docker compose exec api cat /data/dashboard.secret，在本机读取初始密码。用户名任意。'
