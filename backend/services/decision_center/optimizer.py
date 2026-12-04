"""保障與資產配置聯動最佳化（Protection-Growth Optimizer）。

流程：
1. 計算每月可分配預算（流量）與可評估的存量資金（存量），兩者分開處理。
2. 依壓力測試的保障缺口，產生候選保額；搭配每月儲蓄／投資比例、單筆投入比例、投資商品，列舉候選方案。
3. 先以硬性限制排除不合格的候選（預算、保費上限、風險屬性、緊急預備金、投資期間）。
4. 每個候選帶回壓力測試重新計算，依六個可解釋構面評分，再依各方案策略權重選出 B／C／D。
5. 以中性權重比較 A～D，產生「建議進一步評估」的方案；維持現況（A）也可能是建議。

排序完全不使用商品佣金（bank_commission_rate）或銷售金額。
"""
import math
from itertools import product as cartesian
from typing import Any, Dict, List, Optional, Tuple

from .profile import deposits_view, fixed_outflow_parts, income_total
from .simulator import SCENARIO_ORDER, round_up, simulate

CONFIG = {
    "flex_buffer_ratio": 0.2,        # 每月預算保留 20% 作為生活彈性，不配置
    "max_premium_ratio": 0.15,       # 硬性：總保費不超過月收入 15%
    "premium_guideline_ratio": 0.10,  # 參考：保費不超過收入 10%（雙十原則）
    "liquidity_target_months": 12,
    "short_term_months": 36,
    "savings_splits": [1.0, 0.75, 0.5, 0.25, 0.0],
    "capital_fractions": [0.0, 0.25, 0.5, 0.75],
    "money_step": 100,
}

DIMENSIONS = [
    ("protection", "保障完整度"),
    ("emergency", "緊急預備金"),
    ("premium", "保費負擔"),
    ("liquidity", "資金流動性"),
    ("short_term", "短期目標"),
    ("growth", "長期累積"),
]

WEIGHTS = {
    "B": {"protection": 0.45, "emergency": 0.15, "premium": 0.10, "liquidity": 0.15, "short_term": 0.10, "growth": 0.05},
    "C": {"protection": 0.30, "emergency": 0.10, "premium": 0.15, "liquidity": 0.15, "short_term": 0.10, "growth": 0.20},
    "D": {"protection": 0.10, "emergency": 0.10, "premium": 0.15, "liquidity": 0.10, "short_term": 0.10, "growth": 0.45},
    "neutral": {"protection": 0.30, "emergency": 0.15, "premium": 0.15, "liquidity": 0.15, "short_term": 0.10, "growth": 0.15},
}

PLAN_META = {
    "A": {"name": "維持現況", "tagline": "不購買新商品，作為比較基準"},
    "B": {"name": "保障優先", "tagline": "優先補足重大風險缺口，控制保費並保留流動性"},
    "C": {"name": "均衡配置", "tagline": "在保障、預備金與長期投資間取得平衡"},
    "D": {"name": "資產累積優先", "tagline": "保障相對充足時，把長期資金投入符合風險屬性的商品"},
}

REJECT_LABELS = {
    "budget": "超過每月可分配預算",
    "premium_cap": f"總保費超過月收入 {int(CONFIG['max_premium_ratio'] * 100)}%",
    "risk_unconfirmed": "風險屬性尚未確認，不可投資",
    "risk_level": "商品風險等級高於客戶風險屬性",
    "emergency_first": "緊急預備金不足，需先儲蓄",
    "horizon": "投資期間短於商品建議持有期間",
}


def _step(x: float) -> float:
    s = CONFIG["money_step"]
    return math.floor(x / s + 1e-9) * s


# ---------- 預算與存量 ----------

def monthly_budget(profile: Dict[str, Any]) -> Dict[str, Any]:
    essential = profile["essential_expenses_monthly"] or 0
    income = income_total(profile)
    parts = fixed_outflow_parts(profile, essential)
    out = sum(v for _, v in parts)
    notes = []
    if profile["essential_expenses_include_premiums"]:
        notes.append("必要支出已包含保費，不重複扣除")
    if profile["essential_expenses_include_debt_payments"]:
        notes.append("必要支出已包含負債還款，不重複扣除")
    budget = max(0.0, income - out)
    return {
        "income": round(income),
        "deductions": [{"label": k, "amount": round(v)} for k, v in parts],
        "monthly_fixed_outflow": round(out),
        "budget": round(budget),
        "allocatable": round(_step(budget * (1 - CONFIG["flex_buffer_ratio"]))),
        "flex_buffer_ratio": CONFIG["flex_buffer_ratio"],
        "notes": notes,
    }


def capital_view(profile: Dict[str, Any], emergency_months: int, fixed_outflow: float) -> Dict[str, Any]:
    view = deposits_view(profile)
    st = CONFIG["short_term_months"]
    by_goal: Dict[str, float] = {}
    for e in view["earmarked"]:
        by_goal[e["goal_id"]] = by_goal.get(e["goal_id"], 0) + e["amount"]
    earmarked_short = sum(e["amount"] for e in view["earmarked"]
                          if e["months_until"] is not None and e["months_until"] <= st)
    earmarked_other = view["earmarked_total"] - earmarked_short
    short_goals, short_unfunded = [], 0.0
    for g in profile["goals"]:
        if g["type"] in ("protection", "retirement") or not g["amount"] or g["months_until"] is None:
            continue
        if g["months_until"] <= st:
            unf = max(0.0, g["amount"] - by_goal.get(g["id"], 0))
            short_unfunded += unf
            short_goals.append({"id": g["id"], "label": g["label"], "amount": g["amount"],
                                "months_until": g["months_until"], "earmarked": by_goal.get(g["id"], 0),
                                "unfunded": unf})
    emergency_fund = emergency_months * fixed_outflow
    free = view["total"] - view["earmarked_total"] - view["unconfirmed_total"]
    emergency_covered = min(max(0.0, free), emergency_fund)
    free2 = max(0.0, free - emergency_covered)
    short_covered = min(free2, short_unfunded)
    capital = free2 - short_covered
    short_term = earmarked_short + short_unfunded
    other_reserved = earmarked_other + view["unconfirmed_total"]
    return {
        "eligible_liquid": round(view["total"]),
        "emergency_months": emergency_months,
        "emergency_fund": round(emergency_fund),
        "short_term_commitments": round(short_term),
        "other_reserved": round(other_reserved),
        "capital": round(max(0.0, capital)),
        "emergency_covered": round(emergency_covered),
        "emergency_shortfall": round(emergency_fund - emergency_covered),
        "short_term_shortfall": round(short_unfunded - short_covered),
        "short_goals": short_goals,
        "earmarked": view["earmarked"],
        "unconfirmed": view["unconfirmed"],
        "deposits_free": round(max(0.0, view["total"] - view["earmarked_total"])),
    }


# ---------- 商品適合度 ----------

def investment_suitability(profile: Dict[str, Any], products: Dict[str, Any], cap: Dict[str, Any],
                           horizon_months: int) -> List[Dict[str, Any]]:
    rp = profile["risk_profile"]
    max_rr = products["risk_profile_max_rr"].get(rp["level"]) if rp["confirmed"] else None
    out = []
    for p in products["investment"]:
        reasons = []
        if max_rr is None:
            reasons.append(("risk_unconfirmed", "風險屬性尚未完成評估或未經確認"))
        elif p["risk_level"] > max_rr:
            reasons.append(("risk_level", f"商品風險 RR{p['risk_level']} 高於{rp['level']}可承受的 RR{max_rr}"))
        if p["min_horizon_months"] > horizon_months:
            reasons.append(("horizon", f"建議持有 {p['min_horizon_months']} 個月以上，超過可投資期間"))
        if cap["emergency_shortfall"] > 0:
            reasons.append(("emergency_first", "緊急預備金不足，應先儲蓄再投資"))
        out.append({"product_id": p["id"], "name": p["name"], "category": p["category"],
                    "risk_level": p["risk_level"], "suitable": not reasons,
                    "reasons": [r for _, r in reasons], "codes": [c for c, _ in reasons]})
    return out


def insurance_needs(profile: Dict[str, Any], products: Dict[str, Any],
                    baseline: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    age = profile["age"]
    out = []
    for prod in products["insurance"]:
        sid = prod["scenario"]
        base = baseline[sid]
        gap = base["gap"]
        need = {"product": prod, "scenario": sid, "gap": gap, "levels": [0], "full": 0,
                "suitable": False, "reason": "", "capped": False}
        if age is None:
            need["reason"] = "年齡未提供，無法確認投保資格"
        elif age > prod["max_issue_age"]:
            need["reason"] = f"超過最高投保年齡 {prod['max_issue_age']} 歲"
        elif gap <= 0:
            need["reason"] = "此情境目前沒有保障缺口，無須新增"
        else:
            unit, ppu = prod["unit"], prod["monthly_premium_per_unit"]
            duration = base["duration_months"]
            pays_premium = sid != "death"  # 身故後不再繳費

            def clamp(x):
                return min(max(x, prod["min_amount"]), prod["max_amount"])

            if prod["kind"] == "ltc_monthly":
                months_in = max(1, min(prod.get("benefit_months_max", 120), duration - prod["payout_delay_months"] + 1))
                full = clamp(round_up(gap / months_in, unit))
                if pays_premium:
                    full = clamp(round_up((gap + full / unit * ppu * duration) / months_in, unit))
                capped = full * months_in < gap
            else:
                full = clamp(round_up(gap, unit))
                if pays_premium:
                    full = clamp(round_up(gap + full / unit * ppu * duration, unit))
                capped = full < gap
            half = clamp(round_up(full / 2, unit))
            need.update({"levels": sorted({0, half, full}), "full": full, "suitable": True, "capped": capped,
                         "reason": "此情境有保障缺口" + ("，最高投保額度仍無法完全補足" if capped else "")})
        out.append(need)
    return out


def _insurance_item(prod: Dict[str, Any], amount: float) -> Dict[str, Any]:
    return {"product_id": prod["id"], "name": prod["name"], "category": prod["category"], "kind": prod["kind"],
            "scenario": prod["scenario"], "amount": amount,
            "monthly_premium": round(amount / prod["unit"] * prod["monthly_premium_per_unit"]),
            "payout_delay_months": prod["payout_delay_months"],
            "benefit_months_max": prod.get("benefit_months_max", 120),
            "waiting_period_days": prod.get("waiting_period_days", 0), "condition": prod["condition"]}


# ---------- 評分 ----------

def _annuity(rate: float, years: float) -> float:
    n = int(round(years * 12))
    rm = (1 + rate) ** (1 / 12) - 1
    return n if abs(rm) < 1e-12 else ((1 + rm) ** n - 1) / rm


def projection(capital_invest: float, invest_monthly: float, savings_monthly: float,
               prod: Optional[Dict[str, Any]], savings_rate: float, years: float) -> Dict[str, Any]:
    principal = capital_invest + (invest_monthly + savings_monthly) * 12 * years
    out = {"years": years, "principal": round(principal)}
    for sc in ("pessimistic", "base", "optimistic"):
        r = prod["annual_return_scenarios"][sc] if prod else 0.0
        fv = capital_invest * (1 + r) ** years + invest_monthly * _annuity(r, years)
        fv += savings_monthly * _annuity(savings_rate, years)
        out[sc] = round(fv)
    return out


def _scores(c: Dict[str, Any], stress: Dict[str, Dict[str, Any]], ctx: Dict[str, Any]) -> Dict[str, float]:
    # 保障完整度：各情境「需求被覆蓋的比例」與「可支撐月數 / 情境期間」各占一半，再取平均
    per = []
    for s in stress.values():
        covered = 1 - min(1.0, s["gap"] / s["needs"]["total"]) if s["needs"]["total"] else 1.0
        runway = 1.0 if s["runway_capped"] else min(1.0, s["runway_months"] / max(1, s["duration_months"]))
        per.append(0.5 * covered + 0.5 * runway)
    protection = 100 * sum(per) / len(per)

    cap = ctx["capital"]
    savings_12 = c["savings"] * 12
    if cap["emergency_fund"] <= 0:
        emergency = 100.0
    else:
        emergency = 100 * min(1.0, (cap["emergency_covered"] + savings_12) / cap["emergency_fund"])
    left_for_short = max(0.0, savings_12 - cap["emergency_shortfall"])

    short_total = sum(g["amount"] for g in cap["short_goals"])
    if short_total <= 0:
        short_term = 100.0
    else:
        months = min(g["months_until"] for g in cap["short_goals"]) or 1
        funded = short_total - cap["short_term_shortfall"] + left_for_short / 12 * months
        short_term = 100 * min(1.0, funded / short_total)

    budget = ctx["budget"]["budget"]
    premium = 100 * max(0.0, 1 - c["new_premium"] / budget) if budget > 0 else (100.0 if not c["new_premium"] else 0.0)

    fixed = ctx["budget"]["monthly_fixed_outflow"] or 1
    liquid_after = cap["deposits_free"] - c["capital_invest"] + savings_12
    liquidity = 100 * min(1.0, liquid_after / fixed / CONFIG["liquidity_target_months"])

    gain = c["projection_base_gain"]
    growth = 100 * min(1.0, gain / ctx["max_gain"]) if ctx["max_gain"] > 0 else 0.0
    return {"protection": protection, "emergency": emergency, "premium": premium,
            "liquidity": liquidity, "short_term": short_term, "growth": max(0.0, growth)}


def _weighted(scores: Dict[str, float], key: str) -> float:
    return sum(scores[d] * w for d, w in WEIGHTS[key].items())


# ---------- 列舉 ----------

def optimize(profile: Dict[str, Any], policies: List[Dict[str, Any]], products: Dict[str, Any],
             params_by_scenario: Dict[str, Dict[str, Any]], baseline: Dict[str, Dict[str, Any]],
             emergency_months: int) -> Dict[str, Any]:
    budget = monthly_budget(profile)
    cap = capital_view(profile, emergency_months, budget["monthly_fixed_outflow"])
    age = profile["age"]
    years = min(25, max(5, profile["retirement_age"] - age)) if age else 10
    horizon_months = years * 12
    suit = investment_suitability(profile, products, cap, horizon_months)
    needs = insurance_needs(profile, products, baseline)
    inv_by_id = {p["id"]: p for p in products["investment"]}
    suit_by_id = {s["product_id"]: s for s in suit}
    income = budget["income"]
    existing_prem = profile["existing_premiums_monthly"]
    allocatable = budget["allocatable"]
    savings_rate = products["savings_rate"]

    suitable_returns = [inv_by_id[s["product_id"]]["annual_return_scenarios"]["base"] for s in suit if s["suitable"]]
    best_r = max(suitable_returns) if suitable_returns else 0.0
    max_capital = cap["capital"] * max(CONFIG["capital_fractions"])
    best_fv = max_capital * (1 + best_r) ** years + allocatable * _annuity(best_r, years)
    max_gain = max(0.0, best_fv - (max_capital + allocatable * 12 * years))
    ctx = {"capital": cap, "budget": budget, "max_gain": max_gain}

    rejected = {k: 0 for k in REJECT_LABELS}
    stress_cache: Dict[Tuple, Dict[str, Dict[str, Any]]] = {}
    candidates: List[Dict[str, Any]] = []
    seen = set()
    all_pids = [p["id"] for p in products["investment"]]

    def plan_input(ins, capital_invest, prod):
        return {"insurance": ins, "new_premium": sum(i["monthly_premium"] for i in ins),
                "capital_invest": capital_invest, "invest_product": prod if capital_invest else None}

    def full_amounts(capital_invest: float, prod: Optional[Dict[str, Any]]) -> Dict[int, float]:
        """在指定的單筆投入下，找出「全部補足」的保額：把其他新增保費與流動性折價一起考慮，最多迭代 3 次。"""
        amounts = {i: n["full"] for i, n in enumerate(needs) if n["suitable"]}
        for _ in range(3):
            plan_in = plan_input([_insurance_item(needs[i]["product"], a) for i, a in amounts.items()],
                                 capital_invest, prod)
            changed = False
            for i, amt in list(amounts.items()):
                n, prod_i = needs[i], needs[i]["product"]
                if amt >= prod_i["max_amount"]:
                    continue
                r = simulate(profile, policies, n["scenario"], params_by_scenario[n["scenario"]], plan_in,
                             with_hints=False)
                if r["gap"] <= 0:
                    continue
                if prod_i["kind"] == "ltc_monthly":
                    months_in = max(1, min(prod_i.get("benefit_months_max", 120),
                                           r["duration_months"] - prod_i["payout_delay_months"] + 1))
                    add = round_up(r["gap"] / months_in, prod_i["unit"])
                else:
                    add = round_up(r["gap"], prod_i["unit"])
                amounts[i] = min(prod_i["max_amount"], amt + add)
                changed = True
            if not changed:
                break
        return amounts

    # 單筆投入只考慮適合的商品；不適合的商品在此計入排除次數
    capital_opts: List[Tuple[float, Optional[str]]] = [(0, None)]
    for frac in CONFIG["capital_fractions"]:
        amount = round(cap["capital"] * frac / 1000) * 1000
        if amount <= 0:
            continue
        for pid in all_pids:
            codes = suit_by_id[pid]["codes"]
            if codes:
                rejected[codes[0]] += 1
            else:
                capital_opts.append((amount, pid))

    for capital_invest, cap_pid in capital_opts:
        cap_prod = inv_by_id.get(cap_pid)
        fulls = full_amounts(capital_invest, cap_prod)
        level_sets = []
        for i, n in enumerate(needs):
            if i in fulls:
                # 0／一半／單獨補足（只計自身保費）／組合補足（計入其他新增保費），避免組合方案超額投保
                own = min(n["full"], fulls[i])
                half = min(max(round_up(own / 2, n["product"]["unit"]), n["product"]["min_amount"]), own)
                level_sets.append(sorted({0, half, own, fulls[i]}))
            else:
                level_sets.append([0])
        for levels in cartesian(*level_sets):
            ins = [_insurance_item(n["product"], lv) for n, lv in zip(needs, levels) if lv > 0]
            new_premium = sum(i["monthly_premium"] for i in ins)
            residual = allocatable - new_premium
            if residual < 0:  # 保費組合本身就超過預算，整組排除
                rejected["budget"] += 1
                continue
            if existing_prem + new_premium > CONFIG["max_premium_ratio"] * income:
                rejected["premium_cap"] += 1
                continue
            for split in CONFIG["savings_splits"]:
                savings = _step(residual * split)
                invest_m = _step(residual - savings)
                if capital_invest:
                    pids = [cap_pid]  # 同一方案只用一檔投資商品
                else:
                    pids = all_pids if invest_m > 0 else [None]
                for pid in pids:
                    key = (levels, savings, invest_m, capital_invest, pid)
                    if key in seen:
                        continue
                    seen.add(key)
                    if pid and suit_by_id[pid]["codes"]:
                        rejected[suit_by_id[pid]["codes"][0]] += 1
                        continue
                    if new_premium + savings + invest_m > budget["budget"] + 1e-6:
                        rejected["budget"] += 1
                        continue
                    prod = inv_by_id.get(pid)
                    skey = (levels, capital_invest, cap_pid)
                    if skey not in stress_cache:
                        plan_in = plan_input(ins, capital_invest, cap_prod)
                        stress_cache[skey] = {sid: simulate(profile, policies, sid, params_by_scenario[sid],
                                                            plan_in, with_hints=False) for sid in SCENARIO_ORDER}
                    proj = projection(capital_invest, invest_m, savings, prod, savings_rate, years)
                    c = {"levels": levels, "insurance": ins, "new_premium": new_premium, "savings": savings,
                         "invest_monthly": invest_m, "capital_invest": capital_invest, "product_id": pid,
                         "projection_base_gain": proj["base"] - proj["principal"]}
                    c["scores"] = _scores(c, stress_cache[skey], ctx)
                    candidates.append(c)

    def tiebreak(c):
        rr = inv_by_id[c["product_id"]]["risk_level"] if c["product_id"] else 0
        return (c["new_premium"], rr, c["capital_invest"], c["invest_monthly"], -c["savings"])

    def pick(key: str, pool: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        if not pool:
            return None
        return min(pool, key=lambda c: (-round(_weighted(c["scores"], key), 6),
                                         -round(_weighted(c["scores"], "neutral"), 6), tiebreak(c)))

    baseline_c = {"levels": tuple(0 for _ in needs), "insurance": [], "new_premium": 0, "savings": 0,
                  "invest_monthly": 0, "capital_invest": 0, "product_id": None, "projection_base_gain": 0}
    baseline_c["scores"] = _scores(baseline_c, baseline, ctx)

    chosen = {
        "A": baseline_c,
        # 保障優先：補保障，剩餘預算全部存起來，不做任何投資，保留流動性
        "B": pick("B", [c for c in candidates if not c["product_id"]]),
        "C": pick("C", candidates),
        # 資產累積優先：必須包含投資；若限制條件下無法投資，則為「暫緩」
        "D": pick("D", [c for c in candidates if c["product_id"]]),
    }
    return {"budget": budget, "capital": cap, "years": years, "needs": needs, "suitability": suit,
            "chosen": chosen, "inv_by_id": inv_by_id, "savings_rate": savings_rate,
            "stats": {"evaluated": len(candidates) + sum(rejected.values()), "feasible": len(candidates),
                      "rejected": [{"code": k, "label": REJECT_LABELS[k], "count": v} for k, v in rejected.items() if v],
                      "unique_stress_tests": len(stress_cache)}}


def same_allocation(a: Dict[str, Any], b: Dict[str, Any]) -> bool:
    return all(a[k] == b[k] for k in ("levels", "savings", "invest_monthly", "capital_invest", "product_id"))
