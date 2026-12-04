"""AI 財務決策中心 API（自動載入於 /api/features/decision_center/...）。

- POST /analyze  確定性計算：壓力測試 + 方案最佳化 + 規則式說明（不呼叫 AI，Demo 不依賴 AI）
- POST /advice   在相同計算結果上，請 Amazon Bedrock 產生白話說明（經驗證；失敗時回傳規則式分析）
- GET  /demo     以示範客戶執行 /analyze，方便快速檢查

核心邏輯在 services/decision_center/，這裡只做輸入驗證。
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from services.decision_center import run_analysis
from services.decision_center.advisor import generate_advice, rules_result
from services.llm import get_llm

router = APIRouter()


class DecisionRequest(BaseModel):
    customer_id: Optional[str] = Field(None, max_length=40)
    profile: Optional[Dict[str, Any]] = None          # 自訂財務資料（格式見 docs/decision-center.md）
    policies: List[Dict[str, Any]] = Field(default_factory=list, max_length=50)  # 「我的保單」頁的保單
    scenario_params: Dict[str, Dict[str, Any]] = Field(default_factory=dict)
    emergency_months: int = Field(6, ge=3, le=12)
    selected_scenario: str = Field("critical_illness", max_length=40)


def _analyze(req: DecisionRequest) -> Dict[str, Any]:
    try:
        return run_analysis(req.model_dump())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/analyze")
def analyze(req: DecisionRequest):
    analysis = _analyze(req)
    return {**analysis, "advice": rules_result(analysis), "llm_configured": get_llm() is not None}


@router.post("/advice")
def advice(req: DecisionRequest):
    analysis = _analyze(req)
    return {"recommended_plan": analysis["recommended_plan"], **generate_advice(analysis, get_llm())}


@router.get("/demo")
def demo():
    return analyze(DecisionRequest())
