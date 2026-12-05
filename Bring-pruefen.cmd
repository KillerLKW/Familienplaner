@echo off
powershell.exe -NoProfile -File "%~dp0Pi-einrichten.ps1" -BringCheck %*
pause
