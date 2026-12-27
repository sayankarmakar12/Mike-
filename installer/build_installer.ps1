# Rebuild Mike-Setup.exe — Copyright (c) 2026 Sayan. All Rights Reserved.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

Write-Host "1/3 Building React HUD..."
Push-Location frontend
npm ci --no-audit --no-fund
npm run build
Pop-Location

Write-Host "2/3 Building Mike.exe with PyInstaller..."
.\.venv\Scripts\python.exe -m PyInstaller `
  --noconfirm --clean --onedir --windowed `
  --name Mike `
  --icon installer\mike.ico `
  --add-data "mike\static;mike\static" `
  --exclude-module torch `
  --exclude-module torchvision `
  --exclude-module torchaudio `
  --exclude-module transformers `
  --exclude-module sklearn `
  --exclude-module spacy `
  --exclude-module datasets `
  --exclude-module pandas `
  --exclude-module pyarrow `
  --exclude-module matplotlib `
  --exclude-module playwright `
  --exclude-module sympy `
  --exclude-module kokoro `
  --exclude-module misaki `
  --exclude-module thinc `
  --exclude-module blis `
  --exclude-module pytest `
  --exclude-module faster_whisper `
  --exclude-module ctranslate2 `
  --exclude-module av `
  --hidden-import uvicorn.logging `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.protocols.websockets.auto `
  --hidden-import uvicorn.lifespan.on `
  --hidden-import mike.server `
  --hidden-import pystray._win32 `
  --hidden-import PIL._tkinter_finder `
  --hidden-import edge_tts `
  --hidden-import soundfile `
  --hidden-import ddgs `
  --hidden-import uiautomation `
  installer\entry.py

Write-Host "3/3 Compiling Mike-Setup.exe with Inno Setup..."
$iscc = Get-Command iscc -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
if (-not $iscc) {
  $candidates = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe"
  )
  $iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $iscc) {
  throw "Inno Setup (ISCC.exe) not found. Install via: winget install JRSoftware.InnoSetup"
}
& $iscc installer\mike.iss
Write-Host "Done! Installer at: dist-installer\Mike-Setup.exe"
