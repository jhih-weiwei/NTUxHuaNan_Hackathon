"""LLM 客戶端（AWS Bedrock Converse API）。

未設定 BEDROCK_MODEL_ID 時 get_llm() 回傳 None，呼叫端會改用規則比對。
boto3 在實際呼叫時才載入，沒安裝也不影響其他功能。
"""
import json
import os
import re
from typing import Optional


# 新版 Claude 回答前會先思考，思考也計入輸出上限；呼叫端給的上限太小時，
# 輸出會在寫到 JSON 之前就被截斷。這裡統一保證一個下限（只按實際用量計費）。
MIN_OUTPUT_TOKENS = int(os.getenv("BEDROCK_MIN_OUTPUT_TOKENS", "8000"))


class BedrockLLM:
    def __init__(self, model_id: str, region: str):
        self.model_id = model_id
        self.region = region
        self._client = None

    def complete(self, system: str, user: str, max_tokens: int = 2000) -> str:
        max_tokens = max(max_tokens, MIN_OUTPUT_TOKENS)
        if self._client is None:
            import boto3  # 延遲載入
            self._client = boto3.client("bedrock-runtime", region_name=self.region)
        resp = self._client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": user}]}],
            inferenceConfig={"maxTokens": max_tokens},
        )
        blocks = resp["output"]["message"]["content"]
        text = "".join(b["text"] for b in blocks if isinstance(b, dict) and "text" in b)
        if not text:
            raise ValueError(f"模型回應中沒有文字內容（stopReason={resp.get('stopReason')}）")
        if resp.get("stopReason") == "max_tokens" and "}" not in text:
            raise ValueError(f"模型輸出被截斷（上限 {max_tokens} tokens），可調高環境變數 BEDROCK_MIN_OUTPUT_TOKENS")
        return text



def get_llm() -> Optional[BedrockLLM]:
    model_id = os.getenv("BEDROCK_MODEL_ID", "").strip()
    if not model_id:
        return None
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or "us-east-1"
    return BedrockLLM(model_id, region)


def extract_json(text: str) -> dict:
    """從模型輸出取出第一個 JSON 物件（容忍 ```json 圍欄與前後說明文字）。"""
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        snippet = text.strip().replace("\n", " ")[:100]
        raise ValueError(f"模型輸出中找不到 JSON（輸出開頭：{snippet!r}）")
    return json.loads(text[start : end + 1])
