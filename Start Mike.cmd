@echo off
setlocal
rem Copyright (c) 2026 Sayan. All Rights Reserved.
title Mike
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo [X] Python environment .venv not found in %cd%.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m mike desktop %*
if errorlevel 1 (
  echo.
  pause
  exit /b 1
)
exit /b 0
