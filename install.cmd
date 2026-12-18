@echo off
REM Instalador do metarepo para Windows. Não usa PowerShell. Pode rodar de novo quando quiser.
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  where py >nul 2>nul
  if errorlevel 1 (
    echo [metarepo] Python 3.11+ nao encontrado no PATH.
    exit /b 1
  )
  py -3 "%~dp0tools\run.py" setup %*
  goto fim
)
python "%~dp0tools\run.py" setup %*

:fim
echo.
pause
