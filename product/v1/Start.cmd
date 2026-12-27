@echo off
setlocal
cd /d "%~dp0"
set "COSTPILOT_ALLOW_LIVE=0"
set "DEEPSEEK_API_KEY="
set "PYLAUNCHER_ALLOW_INSTALL="
set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
python -I -S -B -c "import sys;sys.exit(sys.version_info[:2] < (3,11))" >nul 2>&1
if not errorlevel 1 goto python_ok
py -3 -I -S -B -c "import sys;sys.exit(sys.version_info[:2] < (3,11))" >nul 2>&1
if not errorlevel 1 goto py_ok
echo CostPilot AI requires Python 3.11 or newer. See README.txt.
pause
exit /b 1
:python_ok
python -I -S -B -X utf8 start.py %1
goto done
:py_ok
py -3 -I -S -B -X utf8 start.py %1
:done
if not errorlevel 1 exit /b 0
echo CostPilot AI could not start. See README.txt.
pause
exit /b 1
