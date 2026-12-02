@echo off
chcp 65001 >nul
title 创建桌面快捷方式

echo 正在创建桌面快捷方式并配置高清图标...

cd /d "%~dp0"

:: 优先使用 uv 运行 Python 脚本生成快捷方式并刷新缓存
where uv >nul 2>nul
if %errorlevel% equ 0 (
    uv run python create_shortcut.py
) else (
    if exist ".venv\Scripts\python.exe" (
        .venv\Scripts\python.exe create_shortcut.py
    ) else (
        python create_shortcut.py
    )
)

echo.
pause
