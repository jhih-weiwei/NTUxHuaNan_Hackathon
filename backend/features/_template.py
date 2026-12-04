"""後端功能範本。

使用方式：
1. 複製這個檔案，改名為 your_feature.py（不要以 _ 開頭）
2. 修改下面的 router，不要改變量名稱 `router`
3. 重新啟動後端，端點會出現在 /api/features/your_feature/...，
   也可在 http://localhost:8000/docs 看到並測試

可以直接使用現有的共用程式：
    from services.policy_schema import sanitize_policy   # 保單驗證
    from services.matcher import analyze                  # 理賠比對
    from services.llm import get_llm                      # LLM（可能是 None）
    from services.data_source import get_data_source      # 銀行資料來源
"""
from typing import Any, Dict, List

from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class PingRequest(BaseModel):
    policies: List[Dict[str, Any]] = []


@router.post("/ping")
def ping(req: PingRequest):
    return {"message": "功能範本運作中", "policy_count": len(req.policies)}
