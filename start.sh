#!/bin/bash

# 漏賠雷達 - 快速啟動腳本

echo "🚀 啟動保險智能助手..."

# 檢查 Python
if ! command -v python3 &> /dev/null; then
    echo "❌ 未安裝 Python 3"
    exit 1
fi

# 檢查 Node.js
if ! command -v node &> /dev/null; then
    echo "❌ 未安裝 Node.js"
    exit 1
fi

# 後端設定
echo "📦 安裝後端依賴..."
cd backend
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate
pip install -q -r requirements.txt

# 啟動後端
echo "🔧 啟動後端 API..."
uvicorn main:app --reload --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

cd ..

# 前端設定
echo "📦 安裝前端依賴..."
cd frontend
if [ ! -d "node_modules" ]; then
    npm install
fi

# 啟動前端
echo "🎨 啟動前端..."
npm run dev &
FRONTEND_PID=$!

cd ..

echo ""
echo "✅ 系統啟動完成！"
echo "📊 後端 API: http://localhost:8000"
echo "🌐 前端介面: http://localhost:3000"
echo ""
echo "按 Ctrl+C 停止所有服務"

# 捕捉中斷信號
trap "kill $BACKEND_PID $FRONTEND_PID; exit" INT

# 保持腳本運行
wait
