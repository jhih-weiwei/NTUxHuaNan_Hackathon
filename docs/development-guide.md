# 開發指南

## 專案架構

```
insurance-assistant/
├── backend/                # 後端 API
│   ├── main.py            # FastAPI 主程式
│   ├── requirements.txt   # Python 依賴
│   └── services/          # 業務邏輯（待擴充）
├── frontend/              # 前端 React
│   ├── src/
│   │   ├── App.jsx       # 主應用程式
│   │   ├── main.jsx      # 入口
│   │   └── index.css     # 樣式
│   ├── package.json
│   └── vite.config.js
├── data/                  # 模擬資料
│   ├── mock_policies.json     # 客戶名下多張保單（模擬銀行 API）
│   └── mock_transactions.json
└── docs/                  # 文件
    ├── pitch-outline.md
    └── demo-script.md
```

---

## 本地開發步驟

### 1. 後端啟動

```bash
cd backend
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

**測試 API**：
```bash
curl http://localhost:8000/
curl http://localhost:8000/api/health
```

---

### 2. 前端啟動

```bash
cd frontend
npm install
npm run dev
```

開啟瀏覽器：http://localhost:3000

---

## 功能開發路線圖

### Phase 1：MVP（12/1-12/2）✅
- [x] 專案架構建立
- [x] 保單上傳介面
- [x] 模擬資料生成
- [x] 基礎 API 端點
- [x] 前端基礎頁面

### Phase 2：核心功能（12/2-12/3）
- [ ] 整合 PDF 解析（PyPDF2 或 LLM）
- [ ] 實作理賠比對邏輯
- [ ] 優化理賠建議算法
- [ ] 完善財務建議決策樹
- [ ] 生成理賠申請書 PDF

### Phase 3：整合與優化（12/3-12/4）
- [ ] 前後端完整串接
- [ ] UI/UX 優化
- [ ] 錯誤處理與 Loading 狀態
- [ ] Demo 資料準備
- [ ] 錄製 Demo 影片
- [ ] 製作 Pitch 簡報

---

## 技術實作重點

### 1. 保單 PDF 解析

**方案 A：PyPDF2 + 規則提取**
```python
import PyPDF2

def extract_policy_info(pdf_path):
    with open(pdf_path, 'rb') as file:
        reader = PyPDF2.PdfReader(file)
        text = ""
        for page in reader.pages:
            text += page.extract_text()
    
    # 使用正則表達式提取關鍵資訊
    policy_number = re.search(r'保單號碼[：:]([A-Z0-9-]+)', text)
    # ... 更多提取邏輯
```

**方案 B：LLM 直接解析（推薦）**
```python
import openai

def parse_policy_with_llm(pdf_text):
    prompt = f"""
    請從以下保單內容中提取：
    1. 保單號碼
    2. 保單類型
    3. 保障項目
    4. 理賠上限
    5. 解約金
    
    保單內容：
    {pdf_text}
    
    請以 JSON 格式回傳。
    """
    response = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}]
    )
    return json.loads(response.choices[0].message.content)
```

---

### 2. 交易比對算法

```python
def match_transactions_to_claims(transactions, policy):
    recommendations = []
    
    for txn in transactions:
        # 關鍵字比對
        if is_medical_expense(txn):
            # 根據保單類型判斷
            if policy.type == "實支實付":
                estimated = calculate_claim_amount(txn, policy)
                recommendations.append({
                    "transaction": txn,
                    "estimated_amount": estimated,
                    "confidence": calculate_confidence(txn)
                })
    
    return recommendations

def is_medical_expense(txn):
    keywords = ["醫院", "診所", "藥局", "health", "clinic"]
    return any(k in txn.merchant.lower() for k in keywords)
```

---

### 3. 理賠文件生成

**使用 ReportLab 生成 PDF**：
```python
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4

def generate_claim_form(recommendation, user_info):
    pdf = canvas.Canvas("claim_form.pdf", pagesize=A4)
    
    # 標題
    pdf.setFont("Helvetica-Bold", 16)
    pdf.drawString(100, 800, "保險理賠申請書")
    
    # 申請人資訊
    pdf.setFont("Helvetica", 12)
    pdf.drawString(100, 750, f"姓名：{user_info['name']}")
    pdf.drawString(100, 730, f"保單號碼：{recommendation['policy_number']}")
    
    # 理賠項目
    pdf.drawString(100, 700, f"理賠類型：{recommendation['claim_type']}")
    pdf.drawString(100, 680, f"預估金額：NT$ {recommendation['estimated_amount']}")
    
    pdf.save()
```

---

## AWS 資源使用建議

### 推薦服務：
1. **AWS Bedrock**（免費額度）
   - Claude 3 模型用於保單解析
   - 比 OpenAI 便宜

2. **AWS Lambda + API Gateway**
   - 部署後端 API
   - 無伺服器，節省成本

3. **S3 + CloudFront**
   - 託管前端靜態網站
   - 快速部署

### 快速部署命令：
```bash
# 後端打包
cd backend
pip install -r requirements.txt -t ./package
cd package
zip -r ../deployment.zip .
cd ..
zip -g deployment.zip main.py

# 上傳到 Lambda
aws lambda update-function-code \
  --function-name insurance-assistant-api \
  --zip-file fileb://deployment.zip
```

---

## 測試資料

### 測試保單資訊
- 客戶：王小明，4 張保單（實支實付醫療險、住院日額終身醫療險、傷害險、終身儲蓄險）
- 詳見 data/mock_policies.json 與 docs/data-contract.md

### 測試交易紀錄
1. 台大醫院 - NT$ 3,200
2. 新光醫院 - NT$ 8,500
3. 長庚醫院 - NT$ 15,600

### 預期結果
- 偵測到 6 項可申請（跨 3 張保單），另 2 筆判定不符（門診、藥妝）
- 預估總理賠：NT$ 72,600
  - 住院 2 天：實支實付 6,000 + 住院日額 4,000
  - 手術：實支實付 32,000 + 手術津貼 15,000
  - 急診（騎車跌倒）：醫療險與意外險依比例分攤，合計 15,600

---

## 常見問題

### Q: 沒有 OpenAI API Key 怎麼辦？
A: 可以使用 AWS Bedrock（黑客松提供額度）或純規則提取

### Q: 前端連不到後端？
A: 檢查 CORS 設定，確保後端有開啟 `allow_origins=["*"]`

### Q: PDF 解析失敗？
A: 先用純文字檔案測試，確保邏輯正確

---

## 聯絡方式
如有問題，請聯絡團隊成員或在 GitHub 開 Issue。
