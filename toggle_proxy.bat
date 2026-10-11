@echo off
chcp 65001 >nul
cd /d "%~dp0"

set "regkey=HKCU\Software\Microsoft\Windows\CurrentVersion\Internet Settings"

echo ==========================================
echo   Mitmproxy 小程序启动器
echo ==========================================
echo.

:: 1. 切换系统代理到 8080
reg add "%regkey%" /v ProxyServer /t REG_SZ /d "127.0.0.1:8080" /f >nul
reg add "%regkey%" /v ProxyEnable /t REG_DWORD /d 1 /f >nul
echo [✓] 系统代理已切换为 127.0.0.1:8080

:: 2. 在新窗口中启动 mitmdump（可以看到日志）
echo [⏳] 正在启动 mitmdump ...
start "Mitmproxy" uv run mitmdump -s main.py --listen-port 8080 --mode upstream:http://127.0.0.1:7897

:: 等待几秒让进程初始化
timeout /t 2 /nobreak >nul

:: 3. 提示用户操作
echo.
echo [提示] mitmdump 已在新窗口（标题为 "Mitmproxy"）运行。
echo        请查看该窗口的日志，确认启动成功。
echo.
echo [操作] 当你要停止时，请回到本窗口，按任意键即可关闭 mitmdump 并恢复代理。
echo.
pause >nul

:: 4. 关闭 mitmdump（杀掉所有 mitmdump.exe）
taskkill /f /im mitmdump.exe >nul 2>&1
echo [✓] Mitmdump 已停止

:: 5. 恢复代理到 7897
reg add "%regkey%" /v ProxyServer /t REG_SZ /d "127.0.0.1:7897" /f >nul
reg add "%regkey%" /v ProxyEnable /t REG_DWORD /d 1 /f >nul
echo [✓] 系统代理已恢复为 127.0.0.1:7897

echo.
echo 操作完成，按任意键退出...
pause >nul
exit /b