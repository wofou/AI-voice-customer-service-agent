@echo off
chcp 65001 >nul
echo ============================================
echo   AI助手智能助手 - 后端服务启动脚本
echo ============================================
echo.

:: -------- 关闭已有的后端服务 --------
echo [1/3] 检查并关闭占用端口 3001 的进程...
for /f "tokens=5" %%a in ('netstat -aon 2^>nul ^| findstr ":3001 " ^| findstr "LISTENING"') do (
    echo       发现进程 PID=%%a，正在终止...
    taskkill /F /PID %%a >nul 2>&1
)
echo       端口 3001 已释放。
echo.

:: -------- 进入后端目录 --------
echo [2/3] 进入后端目录...
cd /d %~dp0backend
if not exist ".env" (
    echo [警告] 未找到 .env 文件，请先复制 .env.example 并配置！
    pause
    exit /b 1
)
if not exist ".venv\Scripts\activate.bat" (
    echo [警告] 未找到 .venv 虚拟环境，请先运行: uv venv .venv --python 3.11
    pause
    exit /b 1
)
echo.

:: -------- 激活虚拟环境并启动 --------
echo [3/3] 激活 .venv 并启动 FastAPI 服务 (端口 3001)...
echo       访问地址: http://localhost:3001
echo       健康检查: http://localhost:3001/health
echo       按 Ctrl+C 停止服务
echo ============================================
echo.
call .venv\Scripts\activate
python -m uvicorn app.main:app --host 0.0.0.0 --port 3001 --reload --reload-dir app
