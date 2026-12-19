#!/bin/sh
# 黑桃组 · 救援机构 AI 工作台 · macOS / Linux 启动脚本
cd "$(dirname "$0")" || exit 1

echo "============================================================"
echo "  黑桃组 - 救援机构 AI 工作台"
echo "============================================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[错误] 未找到 python3"
  exit 1
fi

if [ ! -f "data/workbench.db" ]; then
  echo "[1/2] 首次运行，正在构建种子数据库..."
  python3 scripts/build_seed.py
  echo
fi

echo "[2/2] 正在启动服务，浏览器会自动打开"
echo "      停止服务：Ctrl+C"
echo

python3 app/server.py
