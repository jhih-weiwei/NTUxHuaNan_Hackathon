"""人生風險壓力測試（Life Event Simulator）。

確定性計算，不使用 LLM。核心概念：

    財務缺口 = max(0, 情境期間總需求 − 符合情境的保險給付 − 可動用流動資產 − 情境期間其他收入)

逐月現金流模擬：事件發生於第 1 個月，每月「收入 + 當月入帳給付 − 支出」累計到流動資產餘額。
- 情境期間（duration）內的累計結果即為上式的缺口，兩者在數學上一致。
- 可支撐月數：餘額第一次小於 0 之前的完整月數。情境期間結束後仍假設收入未恢復，
  藉此回答「如果收入一直沒恢復，家庭資金能撐多久」，上限 120 個月。

避免重複計算：需求只算「支出」，收入損失只作為說明，不另外加進需求。
"""
import math
from typing import Any, Dict, List, Optional, Tuple

from ..funding import plan_funding
from ..matcher import compute_amount
from .profile import deposits_view, fixed_outflow_parts

RUNWAY_CAP = 120
TREATMENT_MONTHS_MAX = 6
DEFAULT_BENEFIT_DELAY = 2


def _p(key, label, lo, hi, step, unit, default, kind="number", help_text=""):
    return {"key": key, "label": label, "min": lo, "max": hi, "step": step, "unit": unit,
            "default": default, "type": kind, "help": help_text}


def _education_default(profile: Dict[str, Any]) -> float:
    return sum(g["amount"] or 0 for g in profile["goals"] if g["type"] == "education")


def scenario_defs(profile: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """情境定義與可調參數（前端依此產生滑桿）。預設值取自客戶資料。"""
    essential = profile["essential_expenses_monthly"] or 0
    ess = _p("essential_monthly", "每月家庭必要支出", 0, 500000, 1000, "元", essential,
             help_text="不含保費與負債月付")
    extra = _p("extra_insurance_benefit", "其他可獲得的保險給付", 0, 10000000, 10000, "元", 0,
               help_text="例如團體保險。為使用者自行輸入，系統未查證")
    earmark = _p("use_earmarked_funds", "允許動用已指定用途資金", 0, 1, 1, "", False, "bool",
                 "預設不動用（例如購屋金）。開啟代表該目標將延後或取消")
    return {
        "critical_illness": {
            "label": "重大疾病", "short": "確診重大疾病，需治療並暫停工作",
            "params": [
                _p("duration_months", "收入中斷月數", 1, 36, 1, "月", 12),
                _p("medical_cost", "醫療及自費支出", 0, 5000000, 50000, "元", 1000000,
                   help_text="健保以外自費（標靶藥物、病房差額等），平均分攤於前 6 個月"),
                _p("hospital_days", "住院天數", 0, 180, 1, "天", 14),
                _p("surgery", "需要手術", 0, 1, 1, "", True, "bool"),
                _p("income_loss_pct", "收入減少比例", 0, 100, 10, "%", 100),
                ess, extra, earmark,
            ],
        },
        "unemployment": {
            "label": "失業與收入中斷", "short": "主要經濟支柱失去工作",
            "params": [
                _p("duration_months", "收入中斷月數", 1, 36, 1, "月", 6),
                _p("income_loss_pct", "收入減少比例", 10, 100, 10, "%", 100),
                ess, extra, earmark,
            ],
        },
        "death": {
            "label": "經濟支柱身故", "short": "家庭失去主要收入來源",
            "params": [
                _p("support_months", "家庭扶養期間", 12, 300, 12, "月", 120),
                _p("family_support_monthly", "家庭每月扶養費用", 0, 500000, 1000, "元", round(essential * 0.8),
                   help_text="預設為必要支出的 80%（扣除本人生活費）"),
                _p("funeral_cost", "喪葬費用", 0, 2000000, 50000, "元", 300000),
                _p("education_need", "子女教育金", 0, 10000000, 100000, "元", _education_default(profile),
                   help_text="未來學費，不含日常生活費"),
                extra, earmark,
            ],
        },
        "long_term_care": {
            "label": "長期照護", "short": "失能需要長期照護，無法工作",
            "params": [
                _p("duration_months", "照護期間", 6, 180, 6, "月", 60),
                _p("care_cost_monthly", "每月照護費用", 0, 200000, 5000, "元", 40000),
                _p("income_loss_pct", "收入減少比例", 0, 100, 10, "%", 100),
                ess, extra, earmark,
            ],
        },
        "market_crash": {
            "label": "投資大幅下跌", "short": "股市重挫，投資部位縮水",
            "params": [
                _p("drop_pct", "股市跌幅", 10, 70, 5, "%", 30,
                   help_text="依各商品與股市的連動程度換算實際跌幅"),
                _p("income_loss_pct", "同時收入減少", 0, 100, 10, "%", 0),
                _p("duration_months", "觀察期間", 6, 36, 6, "月", 12),
                ess, extra, earmark,
            ],
        },
    }


SCENARIO_ORDER = ["critical_illness", "unemployment", "death", "long_term_care", "market_crash"]


def resolve_params(defs: Dict[str, Any], scenario_id: str, overrides: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """預設值 + 使用者覆寫，數值夾在 min/max 範圍內。"""
    out: Dict[str, Any] = {}
    overrides = overrides if isinstance(overrides, dict) else {}
    for spec in defs[scenario_id]["params"]:
        k, v = spec["key"], overrides.get(spec["key"], spec["default"])
        if spec["type"] == "bool":
            out[k] = bool(v) if isinstance(v, (bool, int)) else bool(spec["default"])
            continue
        try:
            n = float(v)
            if n != n:
                raise ValueError
        except (TypeError, ValueError):
            n = float(spec["default"])
        n = min(max(n, spec["min"]), spec["max"])
        out[k] = int(round(n)) if spec["unit"] in ("月", "天", "%") else round(n)
    return out


# ---------- 給付來源 ----------

def _benefit(label, source, amount, status, reason, month=DEFAULT_BENEFIT_DELAY, monthly_months=0,
             policy_id=None, evidence_id=None):
    return {"label": label, "source": source, "amount": round(amount or 0), "status": status, "reason": reason,
            "month": max(1, int(month)), "monthly_months": monthly_months,
            "policy_id": policy_id, "evidence_id": evidence_id}


def policy_evidence_id(policy_id: str, idx: Optional[int] = None) -> str:
    return f"POL:{policy_id}" + (f":{idx}" if idx is not None else "")


def _policy_benefits(scenario_id: str, params: Dict[str, Any], policies: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for pol in policies:
        name = f"{pol.get('insurance_company')} {pol.get('policy_type')}"
        pid = pol.get("policy_id")
        items = pol.get("coverage_items") or []
        if scenario_id == "critical_illness":
            days = params["hospital_days"]
            surgery = params["surgery"]
            cost = params["medical_cost"]
            for i, c in enumerate(items):
                ev, bt = c.get("event_type"), c.get("benefit_type")
                label = f"{name}「{c['name']}」"
                eid = policy_evidence_id(pid, i)
                applies = (ev == "hospitalization" and days > 0) or (ev == "surgery" and surgery)
                if ev == "accident":
                    out.append(_benefit(label, "existing_policy", 0, "not_applicable",
                                        "疾病不屬於意外事故，意外險不給付", policy_id=pid, evidence_id=eid))
                elif not applies:
                    if ev in ("hospitalization", "surgery"):
                        out.append(_benefit(label, "existing_policy", 0, "not_applicable",
                                            "此情境設定未住院或未手術", policy_id=pid, evidence_id=eid))
                    else:
                        out.append(_benefit(label, "existing_policy", 0, "not_applicable",
                                            "此情境未納入門診、急診類給付", policy_id=pid, evidence_id=eid))
                elif bt == "fixed_daily":
                    amt, _ = compute_amount(c, 0, days)
                    out.append(_benefit(label, "existing_policy", amt, "eligible",
                                        f"日額定額給付，依住院 {days} 天計算，與實際花費無關",
                                        policy_id=pid, evidence_id=eid))
                elif bt == "fixed_lump":
                    amt, _ = compute_amount(c, 0, 1)
                    out.append(_benefit(label, "existing_policy", amt, "eligible", "定額一次給付",
                                        policy_id=pid, evidence_id=eid))
                else:
                    amt, _ = compute_amount(c, cost, days if ev == "hospitalization" else 1)
                    out.append(_benefit(label, "existing_policy", amt, "pending",
                                        "實支實付，需依實際收據核定，且以自費項目符合條款為限，未計入缺口",
                                        policy_id=pid, evidence_id=eid))
        elif scenario_id == "death":
            names = " ".join([pol.get("policy_type") or ""] + [c["name"] for c in items])
            if "身故" in names or "壽險" in names or (not items and pol.get("cash_value")):
                out.append(_benefit(name, "existing_policy", 0, "pending",
                                    "保單資料未提供身故保險金金額，需向保險公司確認，未計入缺口",
                                    policy_id=pid, evidence_id=policy_evidence_id(pid)))
            elif items:
                kind = "意外傷害醫療" if all(c.get("event_type") == "accident" for c in items) else "醫療費用"
                out.append(_benefit(name, "existing_policy", 0, "not_applicable",
                                    f"保單資料僅列{kind}給付，未列身故保險金",
                                    policy_id=pid, evidence_id=policy_evidence_id(pid)))
        elif scenario_id == "long_term_care":
            if items:
                out.append(_benefit(name, "existing_policy", 0, "not_applicable",
                                    "長期照護多在居家或機構，非住院治療，醫療與意外險給付通常不適用",
                                    policy_id=pid, evidence_id=policy_evidence_id(pid)))
    if scenario_id == "critical_illness":
        # 實支實付合計不可能超過實際花費（損害補償原則）
        pend = [b for b in out if b["status"] == "pending"]
        total = sum(b["amount"] for b in pend)
        if total > params["medical_cost"] > 0:
            ratio = params["medical_cost"] / total
            for b in pend:
                b["amount"] = round(b["amount"] * ratio)
    if scenario_id == "unemployment" and policies:
        out.append(_benefit("既有保單", "existing_policy", 0, "not_applicable", "名下保單皆無失業或收入中斷給付"))
    return out


KIND_SCENARIO = {"critical_illness_lump": "critical_illness", "death_lump": "death", "ltc_monthly": "long_term_care"}


def _extra_benefits(scenario_id: str, params: Dict[str, Any], profile: Dict[str, Any],
                    plan: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for s in profile["supplemental_protections"]:
        if KIND_SCENARIO.get(s["kind"]) != scenario_id:
            continue
        status = "eligible" if s["certainty"] == "confirmed" else "pending"
        reason = s["condition"] or "符合契約給付條件時給付"
        if status == "pending":
            reason += "；給付條件尚未確認，未計入缺口"
        if s["kind"] == "ltc_monthly":
            out.append(_benefit(s["label"], "supplemental", s["amount"], status, reason,
                                s["payout_delay_months"], s["benefit_months_max"], evidence_id=f"SUP:{s['id']}"))
        else:
            out.append(_benefit(s["label"], "supplemental", s["amount"], status, reason,
                                s["payout_delay_months"], evidence_id=f"SUP:{s['id']}"))
    for ins in (plan or {}).get("insurance", []):
        if ins["scenario"] != scenario_id:
            continue
        reason = f"方案新增保障：{ins['condition']}（假設已過等待期）"
        if ins["kind"] == "ltc_monthly":
            out.append(_benefit(ins["name"], "plan", ins["amount"], "eligible", reason,
                                ins["payout_delay_months"], ins.get("benefit_months_max", 120),
                                evidence_id=f"PRD:{ins['product_id']}"))
        else:
            out.append(_benefit(ins["name"], "plan", ins["amount"], "eligible", reason,
                                ins["payout_delay_months"], evidence_id=f"PRD:{ins['product_id']}"))
    if params.get("extra_insurance_benefit"):
        out.append(_benefit("其他保險給付（使用者自行輸入）", "user_input", params["extra_insurance_benefit"],
                            "eligible", "使用者自行輸入，系統未查證契約條件"))
    if scenario_id == "unemployment":
        out.append(_benefit("就業保險失業給付（政府）", "government", 0, "pending",
                            "需符合非自願離職與投保年資等資格，金額依投保薪資核定，未計入缺口"))
    if scenario_id == "long_term_care":
        out.append(_benefit("長照 2.0 服務補助（政府）", "government", 0, "pending",
                            "需經評估核定失能等級，補助以服務為主，金額未計入缺口"))
    return out


# ---------- 流動資產 ----------

def _holdings(profile: Dict[str, Any], plan: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    hs = [dict(h) for h in profile["investments"]]
    if plan and plan.get("capital_invest") and plan.get("invest_product"):
        prod = plan["invest_product"]
        hs.append({"id": f"NEW-{prod['id']}", "label": f"{prod['name']}（方案單筆投入）",
                   "market_value": plan["capital_invest"], "cost_basis": plan["capital_invest"],
                   "risk_level": prod["risk_level"], "market_beta": prod["market_beta"],
                   "liquidation_haircut": prod["liquidation_haircut"]})
    return hs


def liquid_assets(profile: Dict[str, Any], scenario_id: str, params: Dict[str, Any],
                  plan: Optional[Dict[str, Any]], policies: List[Dict[str, Any]]) -> Dict[str, Any]:
    view = deposits_view(profile)
    capital_invest = (plan or {}).get("capital_invest", 0) or 0
    use_earmarked = bool(params.get("use_earmarked_funds"))
    deposits = view["total"] - (0 if use_earmarked else view["earmarked_total"]) - capital_invest
    items = [{"label": "存款（活存＋定存，可提前解約）", "amount": round(deposits), "counted": True,
              "note": "定存提前解約會損失部分利息，本金可動用"}]
    if view["earmarked_total"]:
        goals = "、".join(e["goal_label"] for e in view["earmarked"])
        items.append({"label": f"已指定用途資金（{goals}）", "amount": round(view["earmarked_total"]),
                      "counted": use_earmarked,
                      "note": "使用者選擇動用，相關目標將延後或取消" if use_earmarked else "有明確用途，不視為可動用資金"})
    invest_total, invest_loss = 0.0, 0.0
    drop = (params.get("drop_pct") or 0) / 100 if scenario_id == "market_crash" else 0
    for h in _holdings(profile, plan):
        if scenario_id == "market_crash":
            fall = min(1.0, drop * h["market_beta"])
            mv_after = h["market_value"] * (1 - fall)
            invest_loss += h["market_value"] - mv_after
            value = min(mv_after, h["cost_basis"])
            note = f"市值下跌約 {fall * 100:.0f}%，以下跌後市值與成本取低者"
        else:
            value = min(h["market_value"], h["cost_basis"]) * (1 - h["liquidation_haircut"])
            note = f"未實現獲利不計入，緊急贖回保守折價 {h['liquidation_haircut'] * 100:.0f}%"
        invest_total += value
        items.append({"label": h["label"], "amount": round(value), "counted": True, "note": note,
                      "risk_level": h["risk_level"]})
    cv = sum(p.get("cash_value") or 0 for p in policies)
    if cv:
        items.append({"label": "保單價值準備金", "amount": round(cv), "counted": False,
                      "note": "非現金，需透過保單借款或解約取得，不計入（缺口時可參考「資金建議」）"})
    return {"total": round(max(0.0, deposits) + invest_total), "deposits": round(max(0.0, deposits)),
            "investments": round(invest_total), "investment_loss": round(invest_loss), "items": items}


# ---------- 模擬 ----------

def simulate(profile: Dict[str, Any], policies: List[Dict[str, Any]], scenario_id: str,
             params: Dict[str, Any], plan: Optional[Dict[str, Any]] = None,
             with_hints: bool = True) -> Dict[str, Any]:
    plan = plan or {}
    is_death = scenario_id == "death"
    duration = params["support_months"] if is_death else params["duration_months"]
    inc = profile["income"]
    self_income = inc["self_monthly"] or 0
    others_income = (inc["spouse_monthly"] or 0) + (inc["other_monthly"] or 0)
    loss_ratio = 1.0 if is_death else params.get("income_loss_pct", 0) / 100
    remaining_income = self_income * (1 - loss_ratio) + others_income
    normal_income = self_income + others_income

    essential = params["family_support_monthly"] if is_death else params["essential_monthly"]
    outflow_parts = dict(fixed_outflow_parts(profile, essential))
    if is_death:  # 被保險人身故後，其名下保單不再繳費；負債改為一次清償
        outflow_parts.pop("既有保費", None)
        outflow_parts.pop("負債月付", None)
        if "必要生活支出" in outflow_parts:
            outflow_parts["家庭扶養費用"] = outflow_parts.pop("必要生活支出")
    new_premium = 0 if is_death else plan.get("new_premium", 0)
    if new_premium:
        outflow_parts["方案新增保費"] = new_premium
    recurring = sum(outflow_parts.values())

    one_offs: Dict[int, List[Tuple[str, float]]] = {}
    recurring_extra: List[Tuple[str, float]] = []
    if scenario_id == "critical_illness" and params["medical_cost"]:
        months = min(TREATMENT_MONTHS_MAX, duration)
        for t in range(1, months + 1):
            one_offs.setdefault(t, []).append(("醫療及自費支出", params["medical_cost"] / months))
    if scenario_id == "long_term_care" and params["care_cost_monthly"]:
        recurring_extra.append(("照護費用", params["care_cost_monthly"]))
    if is_death:
        if params["funeral_cost"]:
            one_offs.setdefault(1, []).append(("喪葬費用", params["funeral_cost"]))
        debt_total = sum(d["balance"] for d in profile["debts"])
        if debt_total:
            one_offs.setdefault(1, []).append(("清償負債", debt_total))
        if params["education_need"]:
            months = [g["months_until"] for g in profile["goals"] if g["type"] == "education" and g["months_until"]]
            t_edu = min(max(1, min(months) if months else 1), duration)
            one_offs.setdefault(t_edu, []).append(("子女教育金", params["education_need"]))
    recurring_total = recurring + sum(v for _, v in recurring_extra)

    benefits = _policy_benefits(scenario_id, params, policies) + _extra_benefits(scenario_id, params, profile, plan)
    paid: Dict[int, float] = {}
    for b in benefits:
        if b["status"] != "eligible" or not b["amount"]:
            continue
        if b["monthly_months"]:
            for t in range(b["month"], b["month"] + b["monthly_months"]):
                paid[t] = paid.get(t, 0) + b["amount"]
        else:
            paid[b["month"]] = paid.get(b["month"], 0) + b["amount"]

    liquid = liquid_assets(profile, scenario_id, params, plan, policies)
    last_event = max([duration] + list(one_offs) + list(paid))

    balance = float(liquid["total"])
    needs_parts: Dict[str, float] = {}
    insurance_in_horizon = 0.0
    other_income = 0.0
    min_balance, min_month = balance, 0
    runway: Optional[int] = None
    end_balance = balance
    t = 0
    while t < RUNWAY_CAP or t < duration:
        t += 1
        extra = one_offs.get(t, [])
        out_t = recurring_total + sum(v for _, v in extra)
        in_t = remaining_income + paid.get(t, 0)
        balance += in_t - out_t
        if t <= duration:
            for k, v in list(outflow_parts.items()) + recurring_extra + extra:
                needs_parts[k] = needs_parts.get(k, 0) + v
            insurance_in_horizon += paid.get(t, 0)
            other_income += remaining_income
            if balance < min_balance:
                min_balance, min_month = balance, t
            if t == duration:
                end_balance = balance
        if balance < 0 and runway is None:
            runway = t - 1
        if t >= duration and t >= last_event:
            if runway is not None:
                break
            net = remaining_income - recurring_total
            if net >= 0:
                break
            runway = min(RUNWAY_CAP, t + int(balance // -net))  # 之後每月固定淨流出，直接換算
            if runway >= RUNWAY_CAP:
                runway = None
            break

    needs_total = sum(needs_parts.values())
    gap = max(0.0, needs_total - insurance_in_horizon - liquid["total"] - other_income)
    # 堆疊長條：依序以其他收入、保險給付、流動資產支應需求，剩下的就是缺口
    remain = needs_total
    bar = []
    for key, label, amt in (("income", "情境期間其他收入", other_income),
                            ("insurance", "符合情境的保險給付", insurance_in_horizon),
                            ("liquid", "可動用流動資產", liquid["total"])):
        used = min(remain, amt)
        bar.append({"key": key, "label": label, "amount": round(used)})
        remain -= used
    bar.append({"key": "gap", "label": "尚未覆蓋的財務缺口", "amount": round(gap)})

    never = runway is None
    net_after = remaining_income - recurring_total
    if never:
        label = "收支仍有結餘" if net_after >= 0 else f"{RUNWAY_CAP} 個月以上"
    else:
        label = f"{runway} 個月"

    result = {
        "scenario_id": scenario_id,
        "duration_months": duration,
        "params": params,
        "needs": {"total": round(needs_total),
                  "breakdown": [{"label": k, "amount": round(v)} for k, v in needs_parts.items() if v]},
        "income_loss": round((normal_income - remaining_income) * duration),
        "other_income": round(other_income),
        "insurance": {
            "eligible_total": round(insurance_in_horizon),
            "pending_total": round(sum(b["amount"] for b in benefits if b["status"] == "pending")),
            "items": benefits,
        },
        "liquid": liquid,
        "gap": round(gap),
        "bar": bar,
        "surplus_end": round(max(0.0, end_balance)),
        "min_balance": round(min_balance),
        "min_balance_month": min_month,
        # 總額足夠但給付入帳前資金先用完（例如理賠需 2 個月才入帳）
        "timing_shortfall": round(max(0.0, -min_balance)) if gap == 0 else 0,
        "runway_months": RUNWAY_CAP if never else runway,
        "runway_capped": never,
        "runway_label": label,
        "monthly_net": round(net_after),
        "new_premium": round(new_premium),
    }
    if with_hints and gap > 0 and policies:
        try:
            f = plan_funding(gap, policies)
            result["policy_loan_hint"] = {"recommendation": f.get("recommendation"),
                                          "total_loan_capacity": round(f.get("total_loan_capacity") or 0),
                                          "reason": f.get("reason")}
        except Exception:  # 既有功能出錯不影響壓力測試
            pass
    return result


def _wan(n: float) -> str:
    return f"{n / 10000:,.1f} 萬" if abs(n) >= 10000 else f"{n:,.0f} 元"


def narrative(defs: Dict[str, Any], r: Dict[str, Any]) -> str:
    """規則式白話說明（非 AI 產生）。"""
    label = defs[r["scenario_id"]]["label"]
    d = r["duration_months"]
    head = f"若發生「{label}」，在 {d} 個月期間家庭需要約 {_wan(r['needs']['total'])}"
    parts = [f"符合條件的保險給付 {_wan(r['insurance']['eligible_total'])}",
             f"可動用資產 {_wan(r['liquid']['total'])}"]
    if r["other_income"]:
        parts.append(f"其他收入 {_wan(r['other_income'])}")
    text = head + "，" + "、".join(parts) + "。"
    if r["gap"] > 0:
        text += f"仍有 {_wan(r['gap'])} 缺口，資金約可支撐 {r['runway_label']}。"
    elif r.get("timing_shortfall"):
        text += (f"總額足夠，但保險給付入帳前（第 {r['min_balance_month']} 個月）資金短缺約 "
                 f"{_wan(r['timing_shortfall'])}，需預留周轉資金。")
    elif r["runway_capped"]:
        text += "資金足以支應，" + ("每月收支仍有結餘。" if r["monthly_net"] >= 0 else f"即使收入未恢復也可支撐 {r['runway_label']}。")
    else:
        text += f"情境期間資金足夠；若收入持續未恢復，約可支撐 {r['runway_label']}。"
    if r["insurance"]["pending_total"]:
        text += f"另有 {_wan(r['insurance']['pending_total'])} 給付待確認，未計入。"
    if r["liquid"].get("investment_loss"):
        text += f"投資部位市值估計減少 {_wan(r['liquid']['investment_loss'])}。"
    return text


def round_up(x: float, unit: float) -> float:
    return math.ceil(x / unit - 1e-9) * unit
