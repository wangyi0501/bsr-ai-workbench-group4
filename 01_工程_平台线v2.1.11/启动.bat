@echo off
chcp 65001 >nul
title 黑桃组 - 救援机构 AI 工作台
cd /d "%~dp0"

echo ============================================================
echo   黑桃组 - 救援机构 AI 工作台
echo   Python + SQLite ｜ 本机数据 ｜ 局域网可访问
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 python，请先安装 Python 3.10 或更高版本。
  echo        安装时请勾选 "Add Python to PATH"。
  pause
  exit /b 1
)

if not exist "data\workbench.db" (
  echo [1/2] 首次运行，正在构建种子数据库…
  python scripts\build_seed.py
  if errorlevel 1 (
    echo [错误] 建库失败，请把上面的报错发到群里。
    pause
    exit /b 1
  )
  echo.
)

echo [2/2] 正在启动服务，浏览器稍后自动打开
echo       统一入口：http://192.168.50.191:8766（队员用这条；启动后以窗口打印的「队员打开」为准）
echo       停止服务：在本窗口按 Ctrl+C
echo       端口若被占用会自动顺延，请以窗口里打印的地址为准
echo.

python app\server.py

echo.
echo 服务已停止。
pause
