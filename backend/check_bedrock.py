"""檢查 Bedrock 設定是否可用（只會呼叫模型一次，回覆極短）。

用法（在 backend 資料夾，先設好環境變數）：
    python check_bedrock.py
"""
import os

from services.llm import get_llm

llm = get_llm()
if llm is None:
    raise SystemExit("尚未設定 BEDROCK_MODEL_ID")

print(f"模型：{llm.model_id}　區域：{llm.region}")
print("憑證：", "AWS_BEARER_TOKEN_BEDROCK" if os.getenv("AWS_BEARER_TOKEN_BEDROCK")
      else ("環境變數金鑰" if os.getenv("AWS_ACCESS_KEY_ID") else "未偵測到環境變數（將使用 aws configure 的設定）"))
try:
    reply = llm.complete("你是測試助手。", "請只回覆：OK", max_tokens=20)
    print("成功，模型回覆：", reply.strip()[:50])
except Exception as e:  # 只顯示錯誤類型與訊息，不輸出任何憑證
    print(f"失敗：{type(e).__name__}: {str(e)[:300]}")
