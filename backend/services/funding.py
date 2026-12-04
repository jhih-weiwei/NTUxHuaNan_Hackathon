"""資金需求分析：跨多張保單比較保單借款與解約。

所有費率與成數都取自保單資料，缺少資料的保單不列入該項試算，不使用預設假設值。
"""
from typing import Any, Dict, List, Optional


def _options(policies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    opts = []
    for p in policies:
        cv = p.get("cash_value")
        if not cv:
            continue
        li = p.get("loan_info") or {}
        si = p.get("surrender_info") or {}
        rate = li.get("annual_interest_rate")
        cap: Optional[float] = None
        if rate is not None:
            if li.get("max_loan_amount"):
                cap = li["max_loan_amount"]
            elif li.get("max_loan_ratio"):
                cap = cv * li["max_loan_ratio"]
        charge = si.get("surrender_charge_rate")
        fee = cv * charge if charge is not None else None
        opts.append({
            "policy_id": p.get("policy_id"),
            "label": f"{p.get('insurance_company')} {p.get('policy_type')}（{p.get('policy_number')}）",
            "cash_value": cv,
            "loan_cap": cap,
            "loan_rate": rate,
            "surrender_fee": fee,
            "surrender_net": cv - fee if fee is not None else None,
            "coverage_count": len(p.get("coverage_items", [])),
        })
    return opts


def _fill_loans(need: float, opts: List[Dict[str, Any]], exclude: Optional[str] = None):
    loans, remaining = [], need
    for o in sorted((o for o in opts if o["loan_cap"] and o["policy_id"] != exclude),
                    key=lambda o: o["loan_rate"]):
        if remaining <= 0:
            break
        amt = min(o["loan_cap"], remaining)
        loans.append({"policy_id": o["policy_id"], "label": o["label"], "amount": amt,
                      "annual_rate": o["loan_rate"], "annual_interest": amt * o["loan_rate"]})
        remaining -= amt
    return loans, max(remaining, 0)


def plan_funding(need: float, policies: List[Dict[str, Any]]) -> Dict[str, Any]:
    opts = _options(policies)
    if not opts:
        return {"strategy": "none", "need_amount": need, "per_policy": [],
                "recommendation": "沒有可用的保單",
                "reason": "名下保單都沒有填寫解約金，無法試算借款或解約。"}

    total_cap = sum(o["loan_cap"] or 0 for o in opts)
    base = {"need_amount": need, "per_policy": opts, "total_loan_capacity": total_cap}

    loans, short = _fill_loans(need, opts)
    if short == 0:
        interest = sum(l["annual_interest"] for l in loans)
        names = "、".join(l["label"] for l in loans)
        return {**base, "strategy": "loan", "loans": loans, "surrender": None,
                "annual_interest": interest,
                "recommendation": "建議保單借款",
                "reason": (f"借款額度合計 {total_cap:,.0f} 元，足以支應 {need:,.0f} 元。"
                           f"依利率由低到高借：{names}，預估年利息約 {interest:,.0f} 元，所有保障維持有效。"
                           "借款未還清時利息會滾入本金，本息超過保單價值準備金時保單可能失效。")}

    # 借款不足：找「損失保障最少」且能補足缺口的單張保單解約
    best = None
    feasible = []
    for s in opts:
        if s["surrender_net"] is None:
            continue
        other_cap = sum(o["loan_cap"] or 0 for o in opts if o["policy_id"] != s["policy_id"])
        if s["surrender_net"] + other_cap >= need:
            feasible.append(s)
    if feasible:
        best = min(feasible, key=lambda s: (s["coverage_count"], s["surrender_fee"]))
        loans2, _ = _fill_loans(max(need - best["surrender_net"], 0), opts, exclude=best["policy_id"])
        interest = sum(l["annual_interest"] for l in loans2)
        surrender = {"policy_id": best["policy_id"], "label": best["label"],
                     "cash_value": best["cash_value"], "fee": best["surrender_fee"],
                     "net": best["surrender_net"]}
        loan_text = ("，其餘" + f"{need - best['surrender_net']:,.0f} 元用保單借款補足") if loans2 else ""
        return {**base, "strategy": "mixed", "loans": loans2, "surrender": surrender,
                "annual_interest": interest,
                "recommendation": "借款額度不足，建議搭配解約",
                "reason": (f"所有保單借款額度合計 {total_cap:,.0f} 元，低於需求 {need:,.0f} 元。"
                           f"解約損失保障最少的是「{best['label']}」，實拿 {best['surrender_net']:,.0f} 元"
                           f"（已扣解約費用 {best['surrender_fee']:,.0f} 元）{loan_text}。"
                           "解約後保障終止，之後重新投保需重新核保。")}

    best_possible = max(
        [o["surrender_net"] + sum(x["loan_cap"] or 0 for x in opts if x["policy_id"] != o["policy_id"])
         for o in opts if o["surrender_net"] is not None] + [total_cap]
    )
    return {**base, "strategy": "insufficient", "loans": loans, "surrender": None,
            "annual_interest": sum(l["annual_interest"] for l in loans),
            "recommendation": "保單資金不足",
            "reason": f"即使結合借款與解約，最多約可取得 {best_possible:,.0f} 元，低於需求 {need:,.0f} 元，需另找資金來源。"}
