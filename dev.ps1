<#
.SYNOPSIS
  Local development runner for PureDairy (Milk Products B2B & B2C Application).
#>
param(
  [int]$Port = 8001
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Created .env from .env.example" -ForegroundColor Yellow
}

if (-not (Test-Path ".venv")) {
  Write-Host "Creating Python virtual environment (.venv)..." -ForegroundColor Cyan
  python -m venv .venv
}

& ".\.venv\Scripts\Activate.ps1"
pip install -r requirements.txt

Write-Host "Running test suite..." -ForegroundColor Cyan
pytest -v

Write-Host "Starting FastAPI server on http://localhost:$Port ..." -ForegroundColor Green
uvicorn main:app --reload --port $Port
