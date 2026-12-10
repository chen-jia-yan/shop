@echo off
chcp 65001 >nul
setlocal
rem 免脚本版：不运行任何 PowerShell 脚本，只复制一个说明文件、设置一个用户环境变量。不需要管理员。

set "CH=%COPILOT_HOME%"
if "%CH%"=="" set "CH=%USERPROFILE%\.copilot"

if exist "%CH%\copilot-instructions.md" (
  findstr /C:"token-optimizer:start" "%CH%\copilot-instructions.md" >nul 2>&1 && (
    echo 检测到已经安装了完整版，不需要再装免脚本版。
    echo 如果完整版被公司拦截、想改用免脚本版，请先运行：
    echo   "%CH%\token-optimizer\cto.cmd" uninstall
    goto :end
  )
)

if not exist "%CH%\instructions" mkdir "%CH%\instructions" || goto :fail
copy /Y "%~dp0token-optimizer.instructions.md" "%CH%\instructions\token-optimizer.instructions.md" >nul || goto :fail
setx COPILOT_BACKGROUND_COMPACTION_THRESHOLD 0.625 >nul || goto :fail

echo 免脚本版安装完成：
echo   省 token 说明 : %CH%\instructions\token-optimizer.instructions.md
echo   提前压缩对话   : COPILOT_BACKGROUND_COMPACTION_THRESHOLD=0.625（用户环境变量）
echo 请关闭并重新打开终端，再启动 copilot。
echo 卸载：运行同一文件夹里的 uninstall-lite.cmd
goto :end

:fail
echo 安装失败，请把上面的错误信息发给我。

:end
endlocal
pause
