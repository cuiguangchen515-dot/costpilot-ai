@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
where py >nul 2>&1
if errorlevel 1 goto fallback
py -3 -I -B -X utf8 start.py
goto done
:fallback
python -I -B -X utf8 start.py
:done
pause
