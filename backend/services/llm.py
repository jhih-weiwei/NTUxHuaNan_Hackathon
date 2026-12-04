"""LLM 客戶端（AWS Bedrock Converse API）。

未設定 BEDROCK_MODEL_ID 時 get_llm() 回傳 None，呼叫端會改用規則比對。
boto3 在實際呼叫時才載入，沒安裝也不影響其他功能。
"""
import json
import os
import re
from typing import Optional


class BedrockLLM:
    def __init__(self, model_id: str, region: str):
        self.model_id = model_id
        self.region = region
        self._client = None

    def complete(self, system: str, user: str, max_tokens: int = 2000) -> str:
        if self._client is None:
            import boto3  # 延遲載入
            self._client = boto3.client("bedrock-runtime", region_name=self.region)
        resp = self._client.converse(
            modelId=self.model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": user}]}],
            inferenceConfig={"maxTokens": max_tokens},
        )
        # 新版模型的回應可能先有推理區塊，只取有 text 的區塊
        blocks = resp["output"]["message"]["content"]
        text = "".join(b["text"] for b in blocks if isinstance(b, dict) and "text" in b)
        if not text:
            kinds = [next(iter(b), "?") if isinstance(b, dict) else "?" for b in blocks]
            raise ValueError(f"模型回應中沒有文字內容（區塊類型：{kinds}）")
        return text


def get_llm() -> Optional[BedrockLLM]:
    model_id = os.getenv("BEDROCK_MODEL_ID", "").strip()
    if not model_id:
        return None
    return BedrockLLM(model_id, os.getenv("AWS_REGION", "us-east-1"))


def extract_json(text: str) -> dict:
    """從模型輸出取出第一個 JSON 物件（容忍 ```json 圍欄與前後說明文字）。"""
    text = re.sub(r"```(?:json)?", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError("模型輸出中找不到 JSON")
    return json.loads(text[start : end + 1])
