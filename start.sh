#!/bin/bash
# TOEIC 萬字學習系統 - 啟動腳本
# 執行方式：bash start.sh

cd "$(dirname "$0")"

echo "======================================"
echo "  TOEIC 英文萬字學習系統 v3.0"
echo "  Flask API + SQLite + HTML 儀表板"
echo "======================================"
echo ""
echo "📦 後端 API：http://localhost:5050"
echo "🖥️  前端介面：http://localhost:5050"
echo ""
echo "按 Ctrl+C 停止伺服器"
echo ""

python3 app.py
