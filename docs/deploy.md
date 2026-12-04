# 部署：讓評審用網址開啟

整個網站是**一個服務**：Dockerfile 會先建置前端，再由 FastAPI 一起提供網頁與 API。
所以只需要部署一次，得到一個網址。

## 先確認需不需要
黑客松要繳交的是 Demo 影片、GitHub 網址、簡報 PDF，不一定需要線上網站。
若要提供，建議當作「加分的備用方案」，影片仍是主要成果。

## 方案 A：Render（建議，獨立於 AWS 競賽環境）
1. 註冊 https://render.com，用 GitHub 登入，並授權它讀取私有儲存庫 `NTUxHuaNan_Hackathon`。
2. New → **Web Service** → 選這個儲存庫、分支 `main`。
3. Language 選 **Docker**（會自動使用根目錄的 `Dockerfile`）。
4. Instance Type 選 Free。
5. 設定環境變數（見下方），按 Create。第一次建置約數分鐘。
6. 完成後會得到 `https://xxxx.onrender.com`，把它放進簡報與繳交資料。

注意：
- 免費方案閒置約 15 分鐘會休眠，下次開啟要等約 1 分鐘喚醒。**評審前自己先開一次網址暖機**。
- 之後每次 `main` 有新的 commit，Render 會自動重新部署（可在設定中調整）。

## 環境變數與 AI 功能
| 變數 | 說明 |
|---|---|
| `BEDROCK_MODEL_ID` | 有設定才會用 AI；沒設定則用規則比對，PDF 上傳無法使用 |
| `AWS_REGION` | Bedrock 區域 |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | AWS 憑證，**只填在 Render 的環境變數，不可寫進程式碼或提交** |

提醒：
- **黑客松的 AWS 環境在 12/4 21:00 關閉**，憑證與 Bedrock 額度之後就失效。之後網站會自動退回規則比對，PDF 上傳不能用，其餘功能正常。
- 網站沒有登入機制。若放入 AWS 憑證，任何知道網址的人都能觸發 Bedrock 呼叫並消耗額度。評審階段結束後請刪除這些環境變數，或停止服務。
- 不放 AWS 憑證也能完整展示「從銀行帶入」「手動新增」「規則比對」「申請書草稿」「借款或解約建議」。

## 方案 B：本機展示
在自己的電腦跑起來，錄影或現場展示，步驟見 README。最穩，不依賴網路。

## 本機測試 Docker 映像（選用）
```bash
docker build -t loudou .
docker run -p 8000:8000 loudou
# 開啟 http://localhost:8000
```
