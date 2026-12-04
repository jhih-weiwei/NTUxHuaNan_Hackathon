# 保險智能助手 - 漏賠雷達 + 保單財務顧問

## 專案簡介
針對 2026 臺大 × 華南金融科技黑客松 - 賽道三：Open Finance × AI

### 核心功能
1. **漏賠雷達**：分析銀行交易紀錄，自動偵測可申請理賠的醫療支出
2. **保單財務建議**：需要資金時，分析保單借款 vs 解約的最佳方案

## 技術棧
- **前端**：React + Vite + Tailwind CSS
- **後端**：FastAPI (Python)
- **AI**：OpenAI GPT-4 / Anthropic Claude
- **資料處理**：Pandas, PyPDF2

## 專案結構
```
insurance-assistant/
├── frontend/          # React 前端
├── backend/           # FastAPI 後端
├── data/              # 模擬資料
├── docs/              # 文件與簡報
└── README.md
```

## 快速開始

### 後端啟動
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

### 前端啟動
```bash
cd frontend
npm install
npm run dev
```

## Demo 情境
1. 用戶上傳保單 PDF
2. 系統解析保單內容（實支實付、住院日額等）
3. 用戶授權查看銀行交易紀錄
4. AI 偵測醫療支出：「台大醫院 3,200元」
5. 系統推薦：「可申請實支實付理賠，預估理賠 2,880元」
6. 自動生成理賠申請文件清單

## 開發時程
- Day 1: 專案建設 + 資料模擬
- Day 2: 核心邏輯實作
- Day 3: 整合測試 + Demo 製作
