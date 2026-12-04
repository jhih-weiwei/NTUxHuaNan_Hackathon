"""
保險智能助手 - 後端 API
FastAPI 服務
"""
from pathlib import Path
from datetime import date
from typing import Any, Dict, List

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from features import load_features
from services.claim_form import render_claim_form
from services.data_source import get_data_source
from services.funding import plan_funding
from services.llm import get_llm
from services.matcher import analyze, is_medical_candidate
from services.policy_parser import MAX_PDF_BYTES, PolicyParseError, parse_policy_pdf
from services.policy_schema import sanitize_policy

app = FastAPI(title="保險智能助手 API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

MAX_POLICIES = 20
MAX_TRANSACTIONS = 500


def _clean_policies(raw: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """驗證客戶端送來的保單，並確保 policy_id 唯一。"""
    if len(raw) > MAX_POLICIES:
        raise HTTPException(status_code=400, detail=f"保單最多 {MAX_POLICIES} 張")
    out, seen = [], set()
    for i, r in enumerate(raw, 1):
        try:
            p, _ = sanitize_policy(r)
        except PolicyParseError as e:
            raise HTTPException(status_code=422, detail=f"第 {i} 張保單：{e}")
        if not p["policy_id"] or p["policy_id"] in seen:
            p["policy_id"] = f"POL-{i:03d}"
            while p["policy_id"] in seen:
                p["policy_id"] += "x"
        seen.add(p["policy_id"])
        out.append(p)
    return out


# ===== 資料模型 =====

class Transaction(BaseModel):
    id: str = Field(max_length=40)
    date: str
    merchant: str = Field("", max_length=100)
    amount: float = Field(gt=0, le=100_000_000)
    category: str = Field("", max_length=50)
    description: str = Field("", max_length=200)

    @field_validator("date")
    @classmethod
    def _iso_date(cls, v: str) -> str:
        try:
            date.fromisoformat(v)
        except ValueError:
            raise ValueError("日期格式必須為 YYYY-MM-DD")
        return v


class AnalyzeRequest(BaseModel):
    transactions: List[Transaction]
    policies: List[Dict[str, Any]]
    incident: str = Field("", max_length=1000)  # 使用者自述發生了什麼事
    filter_medical: bool = False


class ValidateRequest(BaseModel):
    policy: Dict[str, Any]


class ClaimFormRequest(BaseModel):
    claim: Dict[str, Any]
    policy: Dict[str, Any]
    applicant: Dict[str, Any] = {}


class FundingRequest(BaseModel):
    need_amount: float
    policies: List[Dict[str, Any]]


# ===== API 端點 =====

@app.get("/api/features")
def list_features():
    """目前已載入的擴充功能（backend/features/）"""
    return {"features": FEATURES}


@app.get("/api/health")
async def health_check():
    return {"status": "healthy", "llm_configured": get_llm() is not None}


@app.get("/api/demo/policies")
def demo_policies():
    """客戶名下保單（資料來源由 DATA_SOURCE 決定，預設為 data/mock_policies.json）"""
    ds = get_data_source()
    policies = []
    for raw in ds.get_policies():
        p, _ = sanitize_policy(raw)
        policies.append(p)
    return {"customer": ds.get_customer(), "policies": policies}


@app.get("/api/demo/transactions")
def demo_transactions(medical_only: bool = False):
    """客戶授權後取得的銀行交易（預設為 data/mock_transactions.json）。
    medical_only=true 時只回傳看起來與醫療相關的交易，供使用者核對。"""
    ds = get_data_source()
    txns = ds.get_transactions()
    if medical_only:
        txns = [t for t in txns if is_medical_candidate(t)]
    return {"customer": ds.get_customer(), "transactions": txns}


@app.post("/api/policies/validate")
def validate_policy(req: ValidateRequest):
    """驗證並正規化手動輸入的保單"""
    try:
        policy, warnings = sanitize_policy(req.policy)
    except PolicyParseError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"policy": policy, "warnings": warnings}


@app.post("/api/policy/upload")
def upload_policy(file: UploadFile = File(...)):
    """上傳保單 PDF，以 LLM 擷取保障項目與借款、解約條件"""
    data = file.file.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        raise HTTPException(status_code=413, detail="檔案超過 10MB")
    try:
        policy, warnings = parse_policy_pdf(data, get_llm())
        policy, more = sanitize_policy(policy)
    except PolicyParseError as e:
        raise HTTPException(status_code=422, detail=str(e))
    return {"policy": policy, "warnings": warnings + more}


@app.post("/api/transactions/analyze")
def analyze_transactions(req: AnalyzeRequest):
    """比對交易與名下所有保單，回傳可申請理賠與不可申請的項目"""
    if len(req.transactions) > MAX_TRANSACTIONS:
        raise HTTPException(status_code=400, detail=f"交易最多 {MAX_TRANSACTIONS} 筆")
    ids = [t.id for t in req.transactions]
    if len(ids) != len(set(ids)):
        raise HTTPException(status_code=400, detail="花費項目的 id 不可重複")
    policies = _clean_policies(req.policies)
    txns = [t.model_dump() for t in req.transactions]
    return {"status": "success",
            **analyze(txns, policies, get_llm(), incident=req.incident, filter_medical=req.filter_medical)}


@app.post("/api/claims/form", response_class=HTMLResponse)
def claim_form(req: ClaimFormRequest):
    """產生理賠申請書草稿（HTML，可列印成 PDF）"""
    return render_claim_form(req.claim, req.policy, req.applicant)


@app.post("/api/advice/funding")
def funding_advice(req: FundingRequest):
    """跨保單比較保單借款與解約，建議最適組合"""
    if req.need_amount <= 0:
        raise HTTPException(status_code=400, detail="需求金額必須大於 0")
    return plan_funding(req.need_amount, _clean_policies(req.policies))


# ---- 擴充功能與前端頁面（需放在所有 API 路由之後）----
FEATURES = load_features(app)

DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if DIST.is_dir():
    # 正式部署：由同一個服務提供網頁，不需另外部署前端
    app.mount("/", StaticFiles(directory=DIST, html=True), name="web")
else:
    @app.get("/")
    def root():
        return {"message": "保險智能助手 API", "version": "2.0.0", "docs": "/docs"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
