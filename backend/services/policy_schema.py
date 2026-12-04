"""保單資料驗證與正規化。

手動輸入、PDF 解析、銀行 API 三種來源都經過 sanitize_policy，輸出同一種格式。
"""
from typing import Any, Dict, List, Optional, Tuple

from .policy_parser import PolicyParseError, _amount, _ratio, _text

EVENT_TYPES = {
    "hospitalization": "住院",
    "emergency": "急診",
    "surgery": "手術",
    "outpatient_surgery": "門診手術",
    "outpatient": "門診",
    "accident": "意外傷害",
}
BENEFIT_TYPES = {
    "reimbursement": "實支實付",
    "fixed_daily": "日額定額",
    "fixed_lump": "一次給付",
}
NUM_KEYS = ("max_per_day", "max_per_visit", "max_total", "daily_amount", "lump_sum")
MAX_COVERAGES = 30


def infer_event_type(name: str) -> Optional[str]:
    for kw, ev in (("門診手術", "outpatient_surgery"), ("急診", "emergency"), ("手術", "surgery"),
                   ("住院", "hospitalization"), ("意外", "accident"), ("傷害", "accident"),
                   ("門診", "outpatient")):
        if kw in name:
            return ev
    return None


def infer_benefit_type(name: str) -> str:
    if "日額" in name:
        return "fixed_daily"
    if "津貼" in name or "定額" in name or "一次" in name:
        return "fixed_lump"
    return "reimbursement"


def sanitize_policy(raw: Any) -> Tuple[Dict[str, Any], List[str]]:
    if not isinstance(raw, dict):
        raise PolicyParseError("保單資料格式不正確")
    warnings: List[str] = []
    coverage = []
    for c in (raw.get("coverage_items") or [])[:MAX_COVERAGES]:
        if not isinstance(c, dict) or not _text(c.get("name"), 50):
            continue
        name = _text(c["name"], 50)
        ev = c.get("event_type") if c.get("event_type") in EVENT_TYPES else infer_event_type(name)
        bt = c.get("benefit_type") if c.get("benefit_type") in BENEFIT_TYPES else infer_benefit_type(name)
        item: Dict[str, Any] = {"name": name, "event_type": ev, "benefit_type": bt}
        desc = _text(c.get("description"), 200)
        if desc:
            item["description"] = desc
        for k in NUM_KEYS:
            v = _amount(c.get(k))
            if v:
                item[k] = v
        if bt == "fixed_daily" and "daily_amount" not in item:
            warnings.append(f"「{name}」是日額給付但缺少每日金額，已忽略")
            continue
        if bt == "fixed_lump" and "lump_sum" not in item:
            warnings.append(f"「{name}」是一次給付但缺少給付金額，已忽略")
            continue
        if bt == "reimbursement" and not any(k in item for k in ("max_per_day", "max_per_visit", "max_total")):
            warnings.append(f"「{name}」未設定給付上限，將以實際花費估算，可能偏高")
        if ev is None:
            warnings.append(f"「{name}」無法判斷適用的事故類型，只能由 AI 比對")
        coverage.append(item)

    policy: Dict[str, Any] = {
        "policy_id": _text(raw.get("policy_id"), 40),
        "policy_number": _text(raw.get("policy_number"), 50) or "未填寫",
        "policy_holder": _text(raw.get("policy_holder"), 50),
        "insurance_company": _text(raw.get("insurance_company"), 50) or "未填寫",
        "policy_type": _text(raw.get("policy_type"), 50) or "未填寫",
        "coverage_items": coverage,
    }

    cash_value = _amount(raw.get("cash_value"))
    if cash_value:
        policy["cash_value"] = cash_value
    li = raw.get("loan_info") if isinstance(raw.get("loan_info"), dict) else {}
    loan: Dict[str, Any] = {}
    rate = _ratio(li.get("annual_interest_rate"))
    ratio = _ratio(li.get("max_loan_ratio"))
    max_amt = _amount(li.get("max_loan_amount"))
    if rate is not None:
        loan["annual_interest_rate"] = rate
    if ratio is not None:
        loan["max_loan_ratio"] = ratio
    if max_amt:
        loan["max_loan_amount"] = max_amt
    if loan:
        policy["loan_info"] = loan
    si = raw.get("surrender_info") if isinstance(raw.get("surrender_info"), dict) else {}
    charge = _ratio(si.get("surrender_charge_rate"))
    if charge is not None:
        policy["surrender_info"] = {"surrender_charge_rate": charge}

    if not coverage and not cash_value:
        raise PolicyParseError("保單至少需要一項保障項目，或填寫解約金")
    if cash_value and ("annual_interest_rate" not in loan or not (ratio or max_amt)):
        warnings.append("缺少借款利率或可借成數，這張保單不會列入保單借款試算")
    if cash_value and "surrender_info" not in policy:
        warnings.append("缺少解約費用率，這張保單不會列入解約試算")
    return policy, warnings
