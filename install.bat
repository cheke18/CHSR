@echo off
rem CHSR - Audio Control: instalador / installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1" %*
echo.
pause
