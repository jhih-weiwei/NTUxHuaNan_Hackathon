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

## 競賽規範（請先讀）
主辦單位的信件規定：
- AWS 提供的服務**不得開放外部公開存取**。
- 開發與測試**只能用模擬資料**，不得使用或上傳個人資料、交易資料、健康資料。
- 需控制 AI 模型呼叫頻率，只啟用專案需要的模型。

因此：
- **公開網站上不要放任何 AWS 憑證或 Bedrock 金鑰。** 網站沒有登入機制，放了等於讓所有知道網址的人都能呼叫 Bedrock，違反上述規定。
- 公開網站只用「規則比對」模式展示（不設定 `BEDROCK_MODEL_ID`）。這時 PDF 上傳無法使用，其餘功能正常。
- 需要展示 AI 比對與 PDF 解析時，請在**本機**執行並錄成影片，憑證只放在自己電腦的環境變數。
- PDF 上傳只能測試自己製作的**假保單**，不要上傳真實保單。

## 環境變數
| 變數 | 說明 |
|---|---|
| `BEDROCK_MODEL_ID` | 有設定才會用 AI；沒設定則用規則比對，PDF 上傳無法使用。**僅限本機使用** |
| `AWS_REGION` | Bedrock 區域 |
| `AWS_BEARER_TOKEN_BEDROCK` 或 `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | 憑證。**僅限本機環境變數，不可寫進程式碼、不可提交、不可設在公開網站** |

AWS 環境於 12/4 21:00 關閉，憑證之後即失效。

## 方案 B：本機展示
在自己的電腦跑起來，錄影或現場展示，步驟見 README。最穩，不依賴網路。

## 本機測試 Docker 映像（選用）
```bash
docker build -t loudou .
docker run -p 8000:8000 loudou
# 開啟 http://localhost:8000
```
