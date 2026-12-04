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
├── frontend/          # React 前端（保單管理、理賠分析、資金建議）
├── backend/           # FastAPI 後端
│   └── services/      # 比對、保單驗證、PDF 解析、資金規劃、資料來源
├── data/              # 模擬資料（模擬銀行 Open Finance API）
├── docs/              # 資料格式說明、簡報、Demo 腳本
└── README.md
```

## 資料與串接
保單輸入有三種方式：從銀行帶入（目前為 `data/mock_policies.json`）、手動輸入、上傳 PDF。
三者都會經過同一套驗證，格式見 [docs/data-contract.md](docs/data-contract.md)。
銀行端串接時，只需實作 `backend/services/data_source.py` 的 `ApiDataSource`。

## 團隊協作與部署
- 隊友新增功能：見 [CONTRIBUTING.md](CONTRIBUTING.md)（後端 `backend/features/`、前端 `frontend/src/features/`，放進去就自動載入）
- 讓評審用網址開啟：見 [docs/deploy.md](docs/deploy.md)

## 環境變數
見 `.env.example`。未設定 `BEDROCK_MODEL_ID` 時，理賠比對使用規則備援，PDF 解析無法使用。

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
1. 我的保單：從銀行帶入王小明名下 4 張保單（也可手動新增或上傳 PDF）
2. 事故與花費：輸入發生了什麼事，並從銀行帶入刷卡紀錄，逐筆核對、修改、取消勾選或手動新增
3. 理賠分析：跨保單找出 6 項可申請理賠，預估 NT$ 72,600，並說明門診與藥妝為何不能申請
4. 一鍵產生理賠申請書草稿（會帶入使用者描述的事故經過）
5. 資金建議：比較各保單借款利率與解約損失，給出最適組合

## 團隊協作與部署
- 隊友新增功能：見 [CONTRIBUTING.md](CONTRIBUTING.md)（後端 `backend/features/`、前端 `frontend/src/features/`，放進去就自動載入）
- 讓評審用網址開啟：見 [docs/deploy.md](docs/deploy.md)

## 環境變數
見 `.env.example`。未設定 `BEDROCK_MODEL_ID` 時，理賠比對使用規則備援，PDF 解析無法使用。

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
1. 從銀行帶入王小明名下 4 張保單（也可手動新增或上傳 PDF）
2. 授權銀行交易紀錄，系統跨保單比對
3. 找出 6 項可申請理賠，預估 NT$ 72,600，並說明門診與藥妝為何不能申請
4. 一鍵產生理賠申請書草稿
5. 需要資金時，系統比較各保單借款利率與解約損失，給出最適組合

## 開發時程
- Day 1: 專案建設 + 資料模擬
- Day 2: 核心邏輯實作
- Day 3: 整合測試 + Demo 製作
