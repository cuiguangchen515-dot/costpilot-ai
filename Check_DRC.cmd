@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
python -I -B -X utf8 desktop_bus6.py --drc
if errorlevel 1 echo BLOCKED
pause
