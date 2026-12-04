# 隊友協作指南

## 加入專案
1. 專案是私有儲存庫，請隊長到 GitHub → Settings → Collaborators 把你加進來。
2. 下載並啟動，步驟見 [README.md](README.md)。

## 工作流程
- **不要直接推到 `main`**。每個功能開一個分支，完成後開 Pull Request，由另一位隊友看過再合併。
- 分支命名：`feat/功能名稱`，例如 `feat/coverage-gap`。
- 一個 PR 只做一件事，並在說明中寫「做了什麼」和「怎麼測試」。
- 絕對不要提交密鑰（AWS Key、API Key）。`.env` 已被 `.gitignore` 排除。

```bash
git checkout -b feat/你的功能
# 修改程式…
git add 你改的檔案
git commit -m "feat: 簡述你做了什麼"
git push -u origin feat/你的功能
```

## 新增功能的地方
主流程（保單 → 理賠分析 → 資金建議）盡量不要動，新功能放在擴充區，不容易跟別人衝突。

### 後端
1. 複製 `backend/features/_template.py`，改名為 `你的功能.py`（檔名不能以 `_` 開頭）。
2. 修改裡面的 `router`，重啟後端即可。
3. 端點位於 `/api/features/你的功能/...`，可在 http://localhost:8000/docs 測試。
4. 可直接使用共用程式：保單驗證 `services.policy_schema`、理賠比對 `services.matcher`、LLM `services.llm`、資料來源 `services.data_source`。

載入失敗的功能只會被記錄到後端日誌並略過，不會讓整個網站掛掉。

### 前端
1. 複製 `frontend/src/features/_template/` 資料夾，改成 `你的功能`（不能以 `_` 開頭）。
2. 修改 `index.jsx` 最後的 `id`、`title`、`component`。`id` 不可與其他功能重複。
3. 儲存後頁面上方會自動出現新的分頁。元件會收到 `apiUrl`、`policies`（使用者已加入的保單）、`customer`。

前後端功能請用相同名稱，方便對照，範本中的前端呼叫的就是 `/api/features/example/ping`。

## 功能點子（可自由認領）
- 保障缺口檢查：依年齡、職業與現有保單，指出缺少哪些保障
- 重複投保偵測：找出多張保單中保障重疊、可能浪費保費的項目
- 理賠進度追蹤與提醒（例如理賠申請期限倒數）
- 把模擬資料換成真實的銀行 API（實作 `backend/services/data_source.py` 的 `ApiDataSource`，格式見 `docs/data-contract.md`）

## 程式風格
- 後端：Python 3.10+，型別標註，核心邏輯放 `services/`，不要寫在 `main.py`。
- 前端：React 函式元件、Tailwind。
- 金額計算一律由程式處理，不要讓 LLM 算錢。使用者輸入與 PDF、交易描述都視為不可信資料，進入 LLM 或 HTML 前要驗證或跳脫。
