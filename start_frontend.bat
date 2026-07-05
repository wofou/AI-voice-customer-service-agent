@echo off
chcp 65001 >nul
echo ============================================
echo   AI助手智能助手 - 前端服务启动脚本
echo ============================================
echo.

:: -------- 关闭已有的前端服务 --------
echo [1/3] 检查并关闭占用端口 5173 的进程...
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":5173 " ^| findstr "LISTENING"') do (
    echo       发现进程 PID=%%a，正在终止...
    taskkill /F /PID %%a >nul 2>&1
)
echo       端口 5173 已释放。
echo.

:: -------- 进入前端目录 --------
echo [2/3] 进入前端目录...
cd /d %~dp0frontend
if not exist node_modules (
    echo [提示] 未检测到 node_modules，正在安装依赖...
    call npm install
    echo.
)

:: -------- 启动前端服务 --------
echo [3/3] 启动 Vite 开发服务器 (端口 5173)...
echo       访问地址: http://localhost:5173
echo       按 Ctrl+C 停止服务
echo ============================================
echo.
call npm run dev
