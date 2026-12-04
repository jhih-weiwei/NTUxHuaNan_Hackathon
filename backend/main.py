"""
保險智能助手 - 後端 API
FastAPI 服務
"""
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from services.claim_form import render_claim_form
from services.llm import get_llm
from services.matcher import analyze
from services.policy_parser import MAX_PDF_BYTES, PolicyParseError, parse_policy_pdf

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

app = FastAPI(title="保險智能助手 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _load(name: str) -> dict:
    with open(DATA_DIR / name, encoding="utf-8") as f:
        return json.load(f)


# ===== 資料模型 =====

class Transaction(BaseModel):
    id: str
    date: str
    merchant: str
    amount: float
    category: str = ""
    description: str = ""


class AnalyzeRequest(BaseModel):
    transactions: List[Transaction]
    policy: Dict[str, Any]


class ClaimFormRequest(BaseModel):
    claim: Dict[str, Any]
    policy: Dict[str, Any]
    applicant: Dict[str, Any] = {}


class LoanRequest(BaseModel):
    need_amount: float
    policy: Dict[str, Any]


# ===== API 端點 =====

@app.get("/")
async def root():
    return {"message": "保險智能助手 API", "version": "1.1.0"}


@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "llm_configured": get_llm() is not None}


@app.get("/api/demo/policy")
async def demo_policy():
    """示範保單（未實作 PDF 解析，Demo 使用 data/mock_policy.json）"""
    return _load("mock_policy.json")["policy"]


@app.get("/api/demo/transactions")
async def demo_transactions():
    """示範銀行交易（模擬開放金融 API 授權後取得的資料）"""
    data = _load("mock_transactions.json")
    return {"user": data["user"], "transactions": data["transactions"]}


@app.post("/api/policy/upload")
def upload_policy(file: UploadFile = File(...)):
    """上傳保單 PDF，以 LLM 擷取保障項目與借款、解約條件"""
    data = file.file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="檔案超過 10MB")
    try:
        policy, warnings = parse_policy_pdf(data, get_llm())
    except PolicyParseError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"policy": policy, "warnings": warnings}


@app.post("/api/transactions/analyze")
def analyze_transactions(req: AnalyzeRequest):
    """比對交易與保單條款，回傳可申請理賠與不可申請的項目"""
    txns = [t.model_dump() for t in req.transactions]
    result = analyze(txns, req.policy, get_llm())
    return {"status": "success", **result}


@app.post("/api/claims/form", response_class=HTMLResponse)
def claim_form(req: ClaimFormRequest):
    """產生理賠申請書草稿（HTML，可列印成 PDF）"""
    return render_claim_form(req.claim, req.policy, req.applicant)


@app.post("/api/advice/loan-or-surrender")
def loan_or_surrender_advice(req: LoanRequest):
    """依保單內的借款與解約條件，比較保單借款與解約"""
    policy, need = req.policy, req.need_amount
    if need <= 0:
        raise HTTPException(status_code=400, detail="需求金額必須大於 0")
    cash_value = policy.get("cash_value")
    loan_info = policy.get("loan_info") or {}
    surrender_info = policy.get("surrender_info") or {}
    rate = loan_info.get("annual_interest_rate")
    if not cash_value or rate is None:
        raise HTTPException(status_code=400, detail="保單缺少解約金或借款利率資訊")

    max_loan = loan_info.get("max_loan_amount") or cash_value * loan_info.get("max_loan_ratio", 0.8)
    surrender_fee = cash_value * surrender_info.get("surrender_charge_rate", 0)
    net_surrender = cash_value - surrender_fee

    loan_option = {
        "可借金額": max_loan,
        "年利率": f"{rate * 100:.1f}%",
        "借 {:,.0f} 元的年利息".format(need): need * rate,
        "優點": "保障繼續有效、可隨時還款",
        "缺點": "需付利息；若本息超過現金價值，保單可能失效",
    }
    surrender_option = {
        "解約金": cash_value,
        "解約費用": surrender_fee,
        "實拿金額": net_surrender,
        "優點": "一次取得、無需還款",
        "缺點": "保障終止，之後重新投保需重新核保且保費較高",
    }

    if need <= max_loan:
        recommendation = "建議保單借款"
        reason = (f"需求 {need:,.0f} 元在可借額度 {max_loan:,.0f} 元內，年利率 {rate * 100:.1f}%，"
                  "可保留保障，並在資金充裕時還款。")
    elif need <= net_surrender:
        recommendation = "借款不足，考慮解約"
        reason = (f"需求 {need:,.0f} 元超過可借額度 {max_loan:,.0f} 元，解約可拿 {net_surrender:,.0f} 元，"
                  "但會失去保障。建議先評估其他資金來源。")
    else:
        recommendation = "保單無法滿足需求"
        reason = f"即使解約也只能拿 {net_surrender:,.0f} 元，低於需求 {need:,.0f} 元，需另找資金來源。"

    return {
        "need_amount": need,
        "loan_option": loan_option,
        "surrender_option": surrender_option,
        "recommendation": recommendation,
        "reason": reason,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
