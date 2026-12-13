@echo off
rem Run cto.ps1 with -ExecutionPolicy Bypass (no need to change the execution policy)
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0cto.ps1" %*
