@echo off
setlocal
cd /d "%~dp0"
title ReelStudio Ultimate
python -I -u studio.py
if errorlevel 1 pause
endlocal
