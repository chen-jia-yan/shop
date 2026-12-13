@echo off
rem Run self-test in a temp folder (does not touch your real .copilot folder)
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0test.ps1" %*
pause
