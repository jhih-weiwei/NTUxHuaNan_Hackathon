"""客戶財務資料：載入 Demo 資料、驗證自訂資料、檢查缺漏。

主系統的 DataSource（services/data_source.py）目前只提供客戶基本資料、保單與交易，
沒有收入、支出、存款、目標與風險屬性。為了不更動共用介面，本模組另外讀取
data/decision_center_demo.json，並以 customer_id 對應主系統的客戶。

所有外部輸入（自訂 profile、前端送來的保單）都視為不可信資料，在此做型別與範圍檢查。
"""
import json
from typing import Any, Dict, List, Optional, Tuple

from ..data_source import DATA_DIR, get_data_source
from ..policy_parser import PolicyParseError
from ..policy_schema import sanitize_policy

DEMO_FILE = DATA_DIR / "decision_center_demo.json"
DEFAULT_CUSTOMER_ID = "CUST-0001"
MAX_ITEMS = 20
MAX_POLICIES = 20
MAX_AMOUNT = 1e10

DEFAULT_BETA = {1: 0.0, 2: 0.25, 3: 0.6, 4: 1.0, 5: 1.3}
DEFAULT_HAIRCUT = {1: 0.0, 2: 0.05, 3: 0.1, 4: 0.2, 5: 0.3}
SUPPLEMENTAL_KINDS = {"critical_illness_lump", "death_lump", "ltc_monthly"}
GOAL_TYPES = {"home", "education", "protection", "retirement", "other"}
SHORT_TERM_MONTHS = 36


def load_demo() -> Dict[str, Any]:
    with open(DEMO_FILE, encoding="utf-8") as f:
        return json.load(f)


# ---------- 型別工具 ----------

def _num(v: Any, default: Optional[float] = None, lo: float = 0.0, hi: float = MAX_AMOUNT) -> Optional[float]:
    if v is None or isinstance(v, bool):
        return default
    try:
        n = float(v)
    except (TypeError, ValueError):
        return default
    if n != n or n < lo or n > hi:  # NaN 或超出範圍
        return default
    return n


def _int(v: Any, default: Optional[int] = None, lo: int = 0, hi: int = 1200) -> Optional[int]:
    n = _num(v, None, lo, hi)
    return default if n is None else int(round(n))


def _str(v: Any, limit: int = 60) -> Optional[str]:
    if isinstance(v, (str, int)) and str(v).strip():
        return str(v).strip()[:limit]
    return None


def _bool(v: Any, default: bool = False) -> bool:
    return v if isinstance(v, bool) else default


def _list(v: Any) -> List[Dict[str, Any]]:
    return [x for x in v if isinstance(x, dict)][:MAX_ITEMS] if isinstance(v, list) else []


# ---------- 正規化 ----------

def normalize_profile(raw: Any, data_label: str = "使用者輸入") -> Tuple[Dict[str, Any], List[str]]:
    """把 profile 轉成固定格式。缺少的欄位保留為 None，交由 missing_information() 判斷。"""
    if not isinstance(raw, dict):
        raise ValueError("財務資料格式不正確")
    warnings: List[str] = []
    income_raw = raw.get("income") if isinstance(raw.get("income"), dict) else {}

    deposits = []
    for i, d in enumerate(_list(raw.get("deposits")), 1):
        bal = _num(d.get("balance"))
        if bal is None:
            continue
        earmarks, total = [], 0.0
        for e in _list(d.get("earmarks")):
            amt = _num(e.get("amount"))
            if amt:
                amt = min(amt, bal - total)  # 指定用途合計不可超過餘額
                if amt > 0:
                    earmarks.append({"goal_id": _str(e.get("goal_id"), 40), "amount": amt})
                    total += amt
        deposits.append({
            "id": _str(d.get("id"), 40) or f"DEP-{i}",
            "type": "time" if d.get("type") == "time" else "demand",
            "label": _str(d.get("label")) or ("定期存款" if d.get("type") == "time" else "活期存款"),
            "balance": bal,
            "annual_rate": _num(d.get("annual_rate"), None, 0, 0.2),
            "years_held": _num(d.get("years_held"), None, 0, 100),
            "purpose_confirmed": _bool(d.get("purpose_confirmed"), False),
            "earmarks": earmarks,
        })

    investments = []
    for i, h in enumerate(_list(raw.get("investments")), 1):
        mv = _num(h.get("market_value"))
        if mv is None:
            continue
        rr = _int(h.get("risk_level"), 3, 1, 5)
        cost = _num(h.get("cost_basis"))
        if cost is None:
            cost = mv
            warnings.append(f"投資「{_str(h.get('label')) or i}」缺少成本，未實現損益無法區分，以市值估算")
        investments.append({
            "id": _str(h.get("id"), 40) or f"HOLD-{i}",
            "label": _str(h.get("label")) or f"投資部位 {i}",
            "market_value": mv,
            "cost_basis": cost,
            "risk_level": rr,
            "market_beta": _num(h.get("market_beta"), DEFAULT_BETA[rr], 0, 3),
            "liquidation_haircut": _num(h.get("liquidation_haircut"), DEFAULT_HAIRCUT[rr], 0, 0.9),
        })

    debts = []
    for i, d in enumerate(_list(raw.get("debts")), 1):
        bal = _num(d.get("balance"), 0.0)
        pay = _num(d.get("monthly_payment"), 0.0)
        if bal or pay:
            debts.append({"id": _str(d.get("id"), 40) or f"DEBT-{i}", "label": _str(d.get("label")) or f"負債 {i}",
                          "balance": bal, "monthly_payment": pay})

    goals = []
    for i, g in enumerate(_list(raw.get("goals")), 1):
        gtype = g.get("type") if g.get("type") in GOAL_TYPES else "other"
        goals.append({
            "id": _str(g.get("id"), 40) or f"GOAL-{i}",
            "type": gtype,
            "label": _str(g.get("label")) or gtype,
            "amount": _num(g.get("amount")),
            "months_until": _int(g.get("months_until"), None, 0, 1200),
        })

    supplemental = []
    for i, s in enumerate(_list(raw.get("supplemental_protections")), 1):
        kind = s.get("kind")
        amt = _num(s.get("amount"))
        if kind not in SUPPLEMENTAL_KINDS or not amt:
            continue
        supplemental.append({
            "id": _str(s.get("id"), 40) or f"SUP-{i}",
            "label": _str(s.get("label"), 80) or "補充保障",
            "insurer": _str(s.get("insurer")),
            "kind": kind,
            "amount": amt,
            "certainty": "confirmed" if s.get("certainty") == "confirmed" else "pending",
            "payout_delay_months": _int(s.get("payout_delay_months"), 2, 0, 24),
            "benefit_months_max": _int(s.get("benefit_months_max"), 120, 1, 600),
            "condition": _str(s.get("condition"), 120),
            "source_note": _str(s.get("source_note"), 120),
        })

    rp = raw.get("risk_profile") if isinstance(raw.get("risk_profile"), dict) else {}
    profile = {
        "data_label": _str(raw.get("data_label"), 30) or data_label,
        "display_name": _str(raw.get("display_name"), 40) or "客戶",
        "age": _int(raw.get("age"), None, 18, 100),
        "marital_status": _str(raw.get("marital_status"), 10),
        "children": _int(raw.get("children"), None, 0, 20),
        "retirement_age": _int(raw.get("retirement_age"), 65, 40, 80),
        "income": {
            "self_monthly": _num(income_raw.get("self_monthly")),
            "spouse_monthly": _num(income_raw.get("spouse_monthly")),
            "other_monthly": _num(income_raw.get("other_monthly"), 0.0),
        },
        "essential_expenses_monthly": _num(raw.get("essential_expenses_monthly")),
        "essential_expenses_include_premiums": _bool(raw.get("essential_expenses_include_premiums")),
        "essential_expenses_include_debt_payments": _bool(raw.get("essential_expenses_include_debt_payments")),
        "existing_premiums_monthly": _num(raw.get("existing_premiums_monthly"), 0.0),
        "other_fixed_commitments_monthly": _num(raw.get("other_fixed_commitments_monthly"), 0.0),
        "deposits": deposits,
        "investments": investments,
        "debts": debts,
        "debts_provided": isinstance(raw.get("debts"), list),
        "risk_profile": {
            "level": _str(rp.get("level"), 10),
            "confirmed": _bool(rp.get("confirmed")),
            "assessed_on": _str(rp.get("assessed_on"), 10),
        },
        "goals": goals,
        "supplemental_protections": supplemental,
        "demo_assumptions": [a for a in (_str(x, 120) for x in (raw.get("demo_assumptions") or [])[:MAX_ITEMS]) if a],
    }
    return profile, warnings


def load_profile(customer_id: Optional[str], custom: Optional[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[str], str]:
    """回傳 (profile, warnings, 來源說明)。有自訂資料時優先使用，否則讀 Demo 資料。"""
    if custom:
        p, w = normalize_profile(custom, "使用者輸入")
        return p, w, "使用者提供的財務資料"
    demo = load_demo()
    cid = customer_id or DEFAULT_CUSTOMER_ID
    raw = demo["profiles"].get(cid)
    if raw is None:
        raise ValueError(f"找不到客戶 {cid} 的財務資料")
    p, w = normalize_profile(raw, "Demo Data")
    return p, w, f"Demo Data（{DEMO_FILE.name}）"


def load_policies(raw_policies: Optional[List[Any]]) -> Tuple[List[Dict[str, Any]], List[str], str]:
    """前端有傳保單就用前端的（使用者在「我的保單」頁加入的），否則從主系統資料來源帶入。"""
    warnings: List[str] = []
    if raw_policies:
        source, items = "「我的保單」頁加入的保單", raw_policies[:MAX_POLICIES]
        if len(raw_policies) > MAX_POLICIES:
            warnings.append(f"保單超過 {MAX_POLICIES} 張，只分析前 {MAX_POLICIES} 張")
    else:
        source, items = "銀行帶入的示範保單（主系統資料來源）", get_data_source().get_policies()
    out, seen = [], set()
    for i, r in enumerate(items, 1):
        try:
            p, _ = sanitize_policy(r)
        except PolicyParseError as e:
            warnings.append(f"第 {i} 張保單無法使用：{e}")
            continue
        if not p["policy_id"] or p["policy_id"] in seen:
            p["policy_id"] = f"POL-{i:03d}"
        seen.add(p["policy_id"])
        out.append(p)
    return out, warnings, source


def load_products() -> Dict[str, Any]:
    demo = load_demo()
    return {
        "insurance": demo["products"]["insurance"],
        "investment": demo["products"]["investment"],
        "risk_profile_max_rr": demo["risk_profile_max_rr"],
        "savings_rate": float(demo.get("savings_rate_assumption", 0.015)),
    }


# ---------- 衍生數值 ----------

def income_total(p: Dict[str, Any]) -> float:
    inc = p["income"]
    return (inc["self_monthly"] or 0) + (inc["spouse_monthly"] or 0) + (inc["other_monthly"] or 0)


def debt_payments(p: Dict[str, Any]) -> float:
    return sum(d["monthly_payment"] for d in p["debts"])


def fixed_outflow_parts(p: Dict[str, Any], essential: float) -> List[Tuple[str, float]]:
    """每月必須支出的組成。必要支出若已含保費或還款，就不再重複扣除。"""
    parts = [("必要生活支出", essential)]
    if not p["essential_expenses_include_premiums"]:
        parts.append(("既有保費", p["existing_premiums_monthly"]))
    if not p["essential_expenses_include_debt_payments"]:
        parts.append(("負債月付", debt_payments(p)))
    parts.append(("其他固定支出", p["other_fixed_commitments_monthly"]))
    return [(k, v) for k, v in parts if v]


def deposits_view(p: Dict[str, Any]) -> Dict[str, Any]:
    """存款拆成：可動用、已指定用途、用途未確認。"""
    goals = {g["id"]: g for g in p["goals"]}
    demand = sum(d["balance"] for d in p["deposits"] if d["type"] == "demand")
    time_total = sum(d["balance"] for d in p["deposits"] if d["type"] == "time")
    earmarked = []
    for d in p["deposits"]:
        for e in d["earmarks"]:
            g = goals.get(e["goal_id"]) or {}
            earmarked.append({"deposit_id": d["id"], "deposit_label": d["label"], "goal_id": e["goal_id"],
                              "goal_label": g.get("label") or "指定用途", "months_until": g.get("months_until"),
                              "amount": e["amount"]})
    unconfirmed = [{"deposit_id": d["id"], "label": d["label"],
                    "amount": d["balance"] - sum(e["amount"] for e in d["earmarks"])}
                   for d in p["deposits"] if not d["purpose_confirmed"]]
    earmarked_total = sum(e["amount"] for e in earmarked)
    return {
        "demand": demand,
        "time": time_total,
        "total": demand + time_total,
        "earmarked": earmarked,
        "earmarked_total": earmarked_total,
        "unconfirmed": [u for u in unconfirmed if u["amount"] > 0],
        "unconfirmed_total": sum(u["amount"] for u in unconfirmed if u["amount"] > 0),
        "available": demand + time_total - earmarked_total,
    }


def missing_information(p: Dict[str, Any]) -> List[Dict[str, Any]]:
    """critical=True 代表缺了就無法產生可靠的分析。"""
    out: List[Dict[str, Any]] = []

    def add(field: str, message: str, critical: bool = False, impact: str = ""):
        out.append({"field": field, "message": message, "critical": critical, "impact": impact})

    inc = p["income"]
    if not inc["self_monthly"] and not inc["spouse_monthly"] and not inc["other_monthly"]:
        add("income", "每月收入未提供", True, "無法計算可分配預算與收入中斷影響")
    if p["essential_expenses_monthly"] is None:
        add("essential_expenses_monthly", "每月必要支出未提供", True, "無法計算壓力測試與緊急預備金")
    if p["age"] is None:
        add("age", "年齡未提供", False, "無法確認投保年齡限制與退休年限")
    if inc["spouse_monthly"] is None and p["marital_status"] == "已婚":
        add("spouse_monthly", "配偶收入未提供，以 0 計算", False, "身故情境可能高估缺口")
    if p["children"] is None:
        add("children", "扶養子女人數未提供", False, "身故情境的扶養需求可能不準確")
    if not p["deposits"]:
        add("deposits", "存款資料未提供", False, "可動用資產以 0 計算")
    if not p["debts_provided"]:
        add("debts", "負債資料未提供，以無負債計算", False, "可分配預算可能高估")
    rp = p["risk_profile"]
    if not rp["level"] or not rp["confirmed"]:
        add("risk_profile", "投資風險屬性尚未完成評估或未經確認", False, "暫不推薦任何投資商品")
    view = deposits_view(p)
    if view["unconfirmed_total"] > 0:
        add("deposit_purpose", "部分存款用途尚未確認", False, "用途未確認的資金不列入可投資的存量資金")
    for g in p["goals"]:
        if g["type"] in ("home", "education") and (g["amount"] is None or g["months_until"] is None):
            add(f"goal:{g['id']}", f"財務目標「{g['label']}」缺少金額或時間", False, "無法確認需預留的資金")
    return out
