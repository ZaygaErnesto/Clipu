# ClipU Web Studio - jalankan backend (FastAPI) + frontend (Vite) sekaligus.
# Pemakaian:  .\run_dev.ps1
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot

Write-Host "Menjalankan ClipU Web Studio..." -ForegroundColor Cyan

$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$altVenvPython = Join-Path $root "venv\Scripts\python.exe"
if (Test-Path $venvPython) {
  $pyExe = $venvPython
  Write-Host "  Python env  : .venv ($pyExe)" -ForegroundColor DarkCyan
} elseif (Test-Path $altVenvPython) {
  $pyExe = $altVenvPython
  Write-Host "  Python env  : venv ($pyExe)" -ForegroundColor DarkCyan
} else {
  $pyExe = "python"
  Write-Host "  Python env  : global PATH" -ForegroundColor DarkYellow
}

Start-Process -FilePath $pyExe `
  -ArgumentList "-m", "uvicorn", "backend.main:app", "--reload", "--reload-dir", "backend", "--reload-dir", "clipu", "--port", "8000" `
  -WorkingDirectory $root

Start-Process -FilePath "npm.cmd" `
  -ArgumentList "run", "dev" `
  -WorkingDirectory (Join-Path $root "frontend")

Write-Host ""
Write-Host "  Backend API : http://127.0.0.1:8000/docs" -ForegroundColor Green
Write-Host "  Web Studio  : http://localhost:5173" -ForegroundColor Green
Write-Host ""
Write-Host "Tutup kedua jendela terminal untuk menghentikan." -ForegroundColor DarkGray
