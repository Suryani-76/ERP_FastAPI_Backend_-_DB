<#
.SYNOPSIS
  Pushes each persona and the FastAPI + DB core to your 5 existing GitHub repositories:
    1. https://github.com/Suryani-76/ERP_FastAPI_Backend_-_DB
    2. https://github.com/Suryani-76/ERP_B2C
    3. https://github.com/Suryani-76/ERP_B2B
    4. https://github.com/Suryani-76/ERP_Admin
    5. https://github.com/Suryani-76/ERP_Delivery

.PREREQUISITES
  - Git installed (`git --version`)
  - Git authenticated (via `gh auth login` or Git Credential Manager / PAT)
#>

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$StagingRoot = Join-Path $env:TEMP "puredairy-erp-push"

if (Test-Path $StagingRoot) {
  Remove-Item -Recurse -Force $StagingRoot
}
New-Item -ItemType Directory -Path $StagingRoot | Out-Null

function Push-ToExistingRepo {
  param(
    [string]$RepoName,
    [string]$RemoteUrl,
    [string]$SourcePath,
    [switch]$IncludeFullBackend
  )

  $RepoDir = Join-Path $StagingRoot $RepoName
  New-Item -ItemType Directory -Path $RepoDir | Out-Null

  if ($IncludeFullBackend) {
    $Exclude = @(".venv", "__pycache__", ".pytest_cache", "milk_app.db", "test_milk_app.db", "backend", "frontend")
    Get-ChildItem -Path $SourcePath -Force | Where-Object { $Exclude -notcontains $_.Name } | ForEach-Object {
      Copy-Item -Path $_.FullName -Destination $RepoDir -Recurse -Force
    }
  } else {
    Get-ChildItem -Path $SourcePath -Force | Where-Object { $_.Name -ne "__pycache__" } | ForEach-Object {
      Copy-Item -Path $_.FullName -Destination $RepoDir -Recurse -Force
    }
  }

  Push-Location $RepoDir
  try {
    git init -b main
    git add .
    git commit -m "Initial commit: $RepoName"
    git remote add origin $RemoteUrl
    git push -u origin main --force
    Write-Host "Pushed to $RemoteUrl" -ForegroundColor Green
  } finally {
    Pop-Location
  }
}

Push-ToExistingRepo -RepoName "ERP_FastAPI_Backend_-_DB" `
  -RemoteUrl "https://github.com/Suryani-76/ERP_FastAPI_Backend_-_DB.git" `
  -SourcePath $Root `
  -IncludeFullBackend

Push-ToExistingRepo -RepoName "ERP_B2C" `
  -RemoteUrl "https://github.com/Suryani-76/ERP_B2C.git" `
  -SourcePath (Join-Path $Root "b2c")

Push-ToExistingRepo -RepoName "ERP_B2B" `
  -RemoteUrl "https://github.com/Suryani-76/ERP_B2B.git" `
  -SourcePath (Join-Path $Root "b2b")

Push-ToExistingRepo -RepoName "ERP_Admin" `
  -RemoteUrl "https://github.com/Suryani-76/ERP_Admin.git" `
  -SourcePath (Join-Path $Root "admin")

Push-ToExistingRepo -RepoName "ERP_Delivery" `
  -RemoteUrl "https://github.com/Suryani-76/ERP_Delivery.git" `
  -SourcePath (Join-Path $Root "delivery_partner")

Write-Host "`nAll 5 repositories pushed successfully!" -ForegroundColor Cyan
