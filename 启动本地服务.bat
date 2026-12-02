@echo off
chcp 65001 >nul
title 抖音视频下载 - 本地服务

echo ============================================
echo   抖音视频下载工具 - 本地启动
echo ============================================
echo.

cd /d "%~dp0"

echo [*] 正在启动本地服务，请稍候...
echo [*] 启动后请在浏览器打开：http://127.0.0.1:8001
echo [*] 按 Ctrl+C 可停止服务
echo.

uv run python -m uvicorn main:app --host 127.0.0.1 --port 8001 --reload

pause
