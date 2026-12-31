@echo off
chcp 65001 >nul
cd /d "%~dp0"
if "%~1"=="" (
  python scripts\analyze.py examples\demo.txt
) else (
  python scripts\analyze.py "%~1"
)
pause
