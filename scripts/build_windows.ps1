$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $Python)) {
    throw "Missing virtual environment. Run: python -m venv .venv"
}

Push-Location $ProjectRoot
try {
    & $Python -m pytest --basetemp ".codex_tmp\pytest-package-gate"
    if ($LASTEXITCODE -ne 0) { throw "Tests failed; package was not built." }
    & $Python -m PyInstaller --noconfirm --clean "digital_darkroom.spec"
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
    Write-Host "Built: $ProjectRoot\dist\DigitalDarkroom\DigitalDarkroom.exe"
}
finally {
    Pop-Location
}
