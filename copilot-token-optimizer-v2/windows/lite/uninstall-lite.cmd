@echo off
chcp 65001 >nul
setlocal
set "CH=%COPILOT_HOME%"
if "%CH%"=="" set "CH=%USERPROFILE%\.copilot"
if exist "%CH%\instructions\token-optimizer.instructions.md" del /F /Q "%CH%\instructions\token-optimizer.instructions.md"
reg delete "HKCU\Environment" /v COPILOT_BACKGROUND_COMPACTION_THRESHOLD /f >nul 2>&1
echo 免脚本版已卸载。重新打开终端后生效。
endlocal
pause
