"""串起壓力測試、最佳化與規則式說明，產生前端需要的完整分析結果。"""
from typing import Any, Dict, List, Optional

from .optimizer import (CONFIG, DIMENSIONS, PLAN_META, WEIGHTS, _weighted, optimize, projection,
                        same_allocation)
from .profile import deposits_view, load_policies, load_products, load_profile, missing_information
from .simulator import SCENARIO_ORDER, narrative, resolve_params, scenario_defs, simulate

DISCLAIMER = ("本頁為財務健檢與情境試算，非投資建議或保險要約。商品與數據為 Demo Data（虛構），"
              "不是華南銀行正式在售商品。投資有風險，試算報酬不代表未來績效，理賠以保險公司審核為準。"
              "正式推薦與交易須依銀行合規程序並經專業人員確認，系統不會自動申購、解約或交易。")

PLAN_ORDER = ["A", "B", "C", "D"]


def money(n: float) -> str:
    return f"NT$ {round(n):,}"


def _clamp_int(v: Any, lo: int, hi: int, default: int) -> int:
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return default
    return min(max(n, lo), hi)


# ---------- 證據目錄（AI 只能引用這裡的項目）----------

def _cov_text(c: Dict[str, Any]) -> str:
    parts = []
    for k, label in (("daily_amount", "每日給付"), ("lump_sum", "一次給付"), ("max_per_day", "每日上限"),
                     ("max_per_visit", "每次上限"), ("max_total", "總額上限")):
        if c.get(k):
            parts.append(f"{label} {c[k]:,.0f} 元")
    return f"{c['name']}：" + ("、".join(parts) or "未提供金額")


def evidence_catalog(profile, policies, products) -> List[Dict[str, Any]]:
    no_doc = "無保單條款原文，僅有結構化欄位，無法提供頁碼或條款編號"
    ev: List[Dict[str, Any]] = []
    for p in policies:
        doc = f"銀行帶入保單資料：{p.get('insurance_company')} {p.get('policy_type')}"
        items = p.get("coverage_items") or []
        summary = "；".join(_cov_text(c) for c in items) or (
            f"無保障項目，保單價值準備金 {p['cash_value']:,.0f} 元" if p.get("cash_value") else "無保障項目")
        ev.append({"id": f"POL:{p['policy_id']}", "type": "policy_data", "document": doc, "page": None,
                   "clause": None, "excerpt": summary, "note": no_doc})
        for i, c in enumerate(items):
            ev.append({"id": f"POL:{p['policy_id']}:{i}", "type": "policy_data", "document": doc, "page": None,
                       "clause": None, "excerpt": _cov_text(c) + (f"（{c['description']}）" if c.get("description") else ""),
                       "note": no_doc})
    for s in profile["supplemental_protections"]:
        ev.append({"id": f"SUP:{s['id']}", "type": "supplemental", "document": "Demo 補充保障資料（虛構）",
                   "page": None, "clause": None,
                   "excerpt": f"{s['label']}：{s['amount']:,.0f} 元；給付條件：{s['condition'] or '未提供'}",
                   "note": s["source_note"] or "無保單條款原文"})
    for prod in products["insurance"] + products["investment"]:
        ev.append({"id": f"PRD:{prod['id']}", "type": "product", "document": prod["document"], "page": None,
                   "clause": None, "excerpt": f"{prod['name']}（{prod['category']}）", "note": "Demo 虛構商品"})
        for k, t in enumerate(prod.get("terms", [])):
            ev.append({"id": f"PRD:{prod['id']}:{k}", "type": "product_terms", "document": prod["document"],
                       "page": t.get("page"), "clause": t.get("clause"), "excerpt": f"{t['title']}：{t['text']}",
                       "note": "Demo 虛構條款"})
    for rid, text in (
        ("RULE:earmark", "已指定用途的資金（例如購屋金）不列入可動用資金，也不列入可投資的存量資金"),
        ("RULE:pending", "給付條件不明確或需依收據核定的保險給付標示為待確認，不計入缺口"),
        ("RULE:unrealized", "投資部位以市值與成本取低者計算，未實現獲利不視為可動用現金，並保守折價"),
        ("RULE:emergency", "緊急預備金 = 每月必要支出（含保費與負債月付）× 預備月數，不足時不推薦投資"),
        ("RULE:risk", "投資商品風險等級不得高於客戶風險屬性上限，風險屬性未確認時不推薦投資"),
        ("RULE:budget", "新增保費＋儲蓄＋投資不得超過每月可分配預算，並保留 20% 彈性"),
    ):
        ev.append({"id": rid, "type": "system_rule", "document": "系統計算規則（docs/decision-center.md）",
                   "page": None, "clause": None, "excerpt": text, "note": "本系統確定性規則"})
    return ev


# ---------- 方案輸出 ----------

def _gap_delta_text(defs, base, after) -> List[str]:
    out = []
    for sid in SCENARIO_ORDER:
        b, a = base[sid], after[sid]
        label = defs[sid]["label"]
        if a["gap"] < b["gap"]:
            tail = "補足" if a["gap"] == 0 else f"降至 {money(a['gap'])}"
            out.append(f"{label}缺口由 {money(b['gap'])} {tail}")
        elif a["gap"] > b["gap"]:
            out.append(f"{label}缺口由 {money(b['gap'])} 增加至 {money(a['gap'])}")
    return out


def build_plan(pid: str, c: Optional[Dict[str, Any]], opt: Dict[str, Any], ctx: Dict[str, Any]) -> Dict[str, Any]:
    defs, baseline = ctx["defs"], ctx["baseline"]
    profile, policies, params = ctx["profile"], ctx["policies"], ctx["params"]
    budget, cap = opt["budget"], opt["capital"]
    chosen_a = opt["chosen"]["A"]
    deferred_reason = None
    if c is None:
        deferred_reason = ctx["defer_reason"]
        c = chosen_a
    prod = opt["inv_by_id"].get(c["product_id"]) if c["product_id"] else None
    plan_in = {"insurance": c["insurance"], "new_premium": c["new_premium"], "capital_invest": c["capital_invest"],
               "invest_product": prod if c["capital_invest"] else None}
    if pid == "A" or deferred_reason:
        stress = baseline
    else:
        stress = {}
        for sid in SCENARIO_ORDER:
            r = simulate(profile, policies, sid, params[sid], plan_in)
            r["narrative"] = narrative(defs, r)
            stress[sid] = r

    total_alloc = c["new_premium"] + c["savings"] + c["invest_monthly"]
    total_premium = profile["existing_premiums_monthly"] + c["new_premium"]
    income = budget["income"] or 1
    years = opt["years"]
    proj = [projection(c["capital_invest"], c["invest_monthly"], c["savings"], prod, opt["savings_rate"], y)
            for y in sorted({10, years})]
    drop = params["market_crash"]["drop_pct"] / 100
    exposure = c["capital_invest"] + c["invest_monthly"] * 12
    loss = exposure * min(1.0, drop * prod["market_beta"]) if prod else 0

    pros, tradeoffs, warnings = [], [], []
    deltas = _gap_delta_text(defs, baseline, stress)
    if pid == "A":
        pros += ["不增加任何保費或投資，保留全部流動性", "可作為其他方案的比較基準"]
        open_gaps = [f"{defs[s]['label']} {money(baseline[s]['gap'])}" for s in SCENARIO_ORDER if baseline[s]["gap"] > 0]
        if open_gaps:
            tradeoffs.append("仍有保障缺口：" + "、".join(open_gaps))
        if budget["budget"] > 0:
            tradeoffs.append(f"每月可分配預算 {money(budget['budget'])} 沒有明確規劃")
    else:
        pros += [d for d in deltas if "增加" not in d]
        tradeoffs += [d for d in deltas if "增加" in d]
        if c["insurance"]:
            names = "、".join(f"{i['category']} {money(i['amount'])}" + ("／月" if i["kind"] == "ltc_monthly" else "")
                              for i in c["insurance"])
            pros.append(f"新增保障：{names}")
            tradeoffs.append(f"每月新增保費 {money(c['new_premium'])}，總保費占月收入 {total_premium / income * 100:.1f}%")
            if total_premium / income > CONFIG["premium_guideline_ratio"]:
                tradeoffs.append(f"總保費超過月收入 {int(CONFIG['premium_guideline_ratio'] * 100)}% 的一般參考比例")
            waits = [i for i in c["insurance"] if i["waiting_period_days"]]
            if waits:
                tradeoffs.append("新保單有等待期（" + "、".join(f"{i['category']} {i['waiting_period_days']} 天" for i in waits)
                                 + "），試算假設已過等待期")
        if c["savings"]:
            pros.append(f"每月儲蓄 {money(c['savings'])}，一年可增加 {money(c['savings'] * 12)} 流動資金")
        if prod:
            pros.append(f"投入 {prod['name']}（RR{prod['risk_level']}），基準情境 {years} 年後約 "
                        f"{money(proj[-1]['base'])}（試算，非保證）")
            tradeoffs.append(f"若股市下跌 {params['market_crash']['drop_pct']}%，新增投資部位估計減少 {money(loss)}")
        if c["capital_invest"]:
            tradeoffs.append(f"單筆投入 {money(c['capital_invest'])}，存款由 {money(cap['deposits_free'])} 降至 "
                             f"{money(cap['deposits_free'] - c['capital_invest'])}")
        if pid == "D":
            open_ins = [n for n in opt["needs"] if n["suitable"] and
                        stress[n["scenario"]]["gap"] > 0]
            if open_ins:
                warnings.append("仍有重大保障缺口（" + "、".join(defs[n["scenario"]]["label"] for n in open_ins)
                                + "），此方案適合保障已相對充足的客戶")
    if deferred_reason:
        pros, tradeoffs = [], [deferred_reason]

    scores = {k: round(v) for k, v in c["scores"].items()}
    return {
        "id": pid,
        "name": PLAN_META[pid]["name"],
        "tagline": PLAN_META[pid]["tagline"],
        "status": "deferred" if deferred_reason else "feasible",
        "deferred_reason": deferred_reason,
        "same_as_baseline": pid != "A" and same_allocation(c, chosen_a),
        "requires_purchase": bool(c["insurance"] or prod),
        "allocation": {
            "budget": budget["budget"],
            "allocatable": budget["allocatable"],
            "new_premium": round(c["new_premium"]),
            "savings": round(c["savings"]),
            "invest_monthly": round(c["invest_monthly"]),
            "unallocated": round(budget["budget"] - total_alloc),
            "total_premium": round(total_premium),
            "premium_ratio": round(total_premium / income, 4),
        },
        "capital": {"available": cap["capital"], "invest_lump": round(c["capital_invest"]),
                    "keep_liquid": round(cap["deposits_free"] - c["capital_invest"])},
        "insurance": c["insurance"],
        "investment_product": ({"id": prod["id"], "name": prod["name"], "category": prod["category"],
                                "risk_level": prod["risk_level"]} if prod else None),
        "scores": scores,
        "score_total": round(_weighted(c["scores"], "neutral"), 1),
        "strategy_score": round(_weighted(c["scores"], pid if pid in WEIGHTS else "neutral"), 1),
        "stress": stress,
        "projection": proj,
        "risk": {"max_risk_level": prod["risk_level"] if prod else 0,
                 "market_drop_pct": params["market_crash"]["drop_pct"],
                 "exposure_first_year": round(exposure), "potential_loss": round(loss)},
        "pros": pros, "tradeoffs": tradeoffs, "fit_warnings": warnings,
    }


# ---------- 規則式結論 ----------

def findings(profile, opt, baseline, defs, missing, recommended) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    cap, budget = opt["capital"], opt["budget"]
    rp = profile["risk_profile"]

    def add(code, level, text, evidence=None):
        out.append({"code": code, "level": level, "text": text, "evidence": evidence or []})

    critical = [m for m in missing if m["critical"]]
    if critical:
        add("insufficient_data", "warning", "現有資料不足（" + "、".join(m["message"] for m in critical)
            + "），暫時無法產生可靠的推薦")
    if not recommended["requires_purchase"]:
        add("no_purchase", "positive", "建議方案不需要購買任何新的金融商品")
    if all(n["gap"] <= 0 for n in opt["needs"]):
        add("protection_sufficient", "positive", "各情境下目前保障已足以支應，暫時無須增加保險")
    if cap["emergency_shortfall"] > 0:
        add("emergency_shortfall", "warning",
            f"緊急預備金不足 {money(cap['emergency_shortfall'])}（目標 {cap['emergency_months']} 個月），"
            "應優先累積存款，暫不推薦投資", ["RULE:emergency"])
    for e in cap["earmarked"]:
        when = f"{e['months_until']} 個月後" if e["months_until"] is not None else "未來"
        add("earmarked_deposit", "info",
            f"{e['deposit_label']}中 {money(e['amount'])} 已指定用於「{e['goal_label']}」（{when}），"
            "不列入可動用資金，也不適合投入長期投資", ["RULE:earmark"])
    for d in profile["deposits"]:
        if d["type"] == "time" and (d["years_held"] or 0) >= 3:
            add("time_deposit_not_idle", "info",
                f"{d['label']}存放較久，但存放時間長不代表是閒置資金；扣除指定用途、緊急預備金後，"
                f"可評估的存量資金為 {money(cap['capital'])}", ["RULE:earmark", "RULE:emergency"])
    if not rp["level"] or not rp["confirmed"]:
        add("risk_unconfirmed", "warning", "尚未完成或確認投資風險屬性評估，暫不推薦任何投資商品", ["RULE:risk"])
    else:
        excluded = [s for s in opt["suitability"] if "risk_level" in s["codes"]]
        if excluded:
            add("risk_excluded", "info", f"不符合「{rp['level']}」風險屬性的商品已排除："
                + "、".join(f"{s['name']}（RR{s['risk_level']}）" for s in excluded), ["RULE:risk"])
    if cap["unconfirmed"]:
        add("purpose_unconfirmed", "warning", "部分存款用途尚未確認（"
            + "、".join(f"{u['label']} {money(u['amount'])}" for u in cap["unconfirmed"])
            + "），不列入可投資資金，請先確認用途")
    if budget["budget"] <= 0:
        add("no_budget", "warning", "扣除必要支出、保費與負債後，每月沒有可分配預算，暫不建議新增保費或定期投入")
    if (budget["allocatable"] > 0 or cap["capital"] > 0) and not any(s["suitable"] for s in opt["suitability"]):
        add("no_suitable_product", "info", "目前沒有同時符合風險屬性、投資期間與預備金條件的投資商品，暫緩投資")
    for n in opt["needs"]:
        if n["capped"]:
            add("need_capped", "info", f"{defs[n['scenario']]['label']}缺口超過 {n['product']['name']} 的最高投保額度，"
                "即使投保最高額度仍有缺口")
    return out


def _assumptions(profile, cap) -> List[str]:
    return [
        "所有金額由系統依規則計算，AI 只負責解釋，不產生或修改數字",
        "事件發生於第 1 個月；保險給付依給付時間入帳（一次金約 2 個月、長照月給付含 90 天免責期）",
        "可支撐月數假設收入在情境結束後仍未恢復，最長計算 120 個月",
        "定存可提前解約動用本金（會損失部分利息）；已指定用途的資金預設不動用",
        "投資部位以市值與成本取低者計算，並依風險等級保守折價",
        "保單價值準備金需透過保單借款或解約取得，不計入可動用資產",
        "改善後的壓力測試假設方案已生效且新保單已過等待期；每月儲蓄與投資在危機期間暫停",
        f"緊急預備金 = {cap['emergency_months']} 個月 ×（必要支出＋保費＋負債月付）",
        "長期資產試算採悲觀／基準／樂觀三種假設報酬率，皆非保證報酬",
    ] + profile["demo_assumptions"]


def _defer_reason(profile, opt) -> str:
    rp = profile["risk_profile"]
    cap, budget = opt["capital"], opt["budget"]
    if not rp["level"] or not rp["confirmed"]:
        return "暫緩：風險屬性尚未完成評估，請先完成評估再討論投資"
    if cap["emergency_shortfall"] > 0:
        return f"暫緩：緊急預備金仍不足 {money(cap['emergency_shortfall'])}，應先儲蓄"
    if budget["allocatable"] <= 0 and cap["capital"] <= 0:
        return "暫緩：目前沒有可投入的每月預算或存量資金"
    if not any(s["suitable"] for s in opt["suitability"]):
        return "暫緩：沒有符合風險屬性與投資期間的投資商品"
    return "暫緩：保費支出後已沒有可投資的預算"


# ---------- 主流程 ----------

def run_analysis(req: Dict[str, Any]) -> Dict[str, Any]:
    profile, warnings, profile_source = load_profile(req.get("customer_id"), req.get("profile"))
    policies, pol_warnings, policy_source = load_policies(req.get("policies"))
    warnings += pol_warnings
    products = load_products()
    defs = scenario_defs(profile)
    missing = missing_information(profile)
    emergency_months = _clamp_int(req.get("emergency_months"), 3, 12, 6)
    selected = req.get("selected_scenario") if req.get("selected_scenario") in defs else "critical_illness"
    raw_params = req.get("scenario_params") if isinstance(req.get("scenario_params"), dict) else {}
    params = {sid: resolve_params(defs, sid, raw_params.get(sid)) for sid in SCENARIO_ORDER}
    view = deposits_view(profile)

    base = {
        "data_notice": "Demo Data：客戶財務資料、補充保障與商品皆為虛構，非華南銀行正式在售商品",
        "sources": {"profile": profile_source, "policies": policy_source,
                    "products": "Demo 虛構商品（data/decision_center_demo.json）"},
        "customer": {"display_name": profile["display_name"], "age": profile["age"],
                     "marital_status": profile["marital_status"], "children": profile["children"],
                     "risk_profile": profile["risk_profile"], "goals": profile["goals"],
                     "data_label": profile["data_label"]},
        "policies": [{"policy_id": p["policy_id"], "label": f"{p['insurance_company']} {p['policy_type']}",
                      "coverage_count": len(p["coverage_items"]), "cash_value": p.get("cash_value")}
                     for p in policies],
        "scenario_defs": defs, "scenario_order": SCENARIO_ORDER, "params": params,
        "selected_scenario": selected, "emergency_months": emergency_months,
        "missing_information": missing, "warnings": warnings, "disclaimer": DISCLAIMER,
        "dimensions": [{"key": k, "label": v} for k, v in DIMENSIONS],
    }
    if any(m["critical"] for m in missing):
        return {**base, "status": "insufficient_data", "baseline": None, "plans": [], "recommended_plan": "A",
                "findings": [{"code": "insufficient_data", "level": "warning", "evidence": [],
                              "text": "現有資料不足（" + "、".join(m["message"] for m in missing if m["critical"])
                                      + "），暫時無法產生可靠的推薦"}],
                "evidence": evidence_catalog(profile, policies, products), "assumptions": []}

    baseline = {}
    for sid in SCENARIO_ORDER:
        r = simulate(profile, policies, sid, params[sid])
        r["narrative"] = narrative(defs, r)
        baseline[sid] = r

    opt = optimize(profile, policies, products, params, baseline, emergency_months)
    ctx = {"defs": defs, "baseline": baseline, "profile": profile, "policies": policies, "params": params,
           "defer_reason": _defer_reason(profile, opt)}
    plans = [build_plan(pid, opt["chosen"][pid], opt, ctx) for pid in PLAN_ORDER]

    feasible = [p for p in plans if p["status"] == "feasible"]
    best = max(feasible, key=lambda p: (p["score_total"], -PLAN_ORDER.index(p["id"])))
    if best["id"] != "A" and best["same_as_baseline"]:
        best = plans[0]
    for p in plans:
        p["recommended"] = p["id"] == best["id"]

    cap = opt["capital"]
    summary = {
        "monthly_income": opt["budget"]["income"],
        "monthly_fixed_outflow": opt["budget"]["monthly_fixed_outflow"],
        "monthly_budget": opt["budget"]["budget"],
        "deposits_total": round(view["total"]),
        "earmarked_total": round(view["earmarked_total"]),
        "liquid_available": baseline[selected]["liquid"]["total"],
        "investments_market_value": round(sum(h["market_value"] for h in profile["investments"])),
        "capital": cap["capital"],
        "emergency_fund": cap["emergency_fund"],
        "existing_premiums_monthly": round(profile["existing_premiums_monthly"]),
    }
    return {
        **base,
        "status": "ok",
        "summary": summary,
        "budget": opt["budget"],
        "capital": cap,
        "baseline": baseline,
        "plans": plans,
        "recommended_plan": best["id"],
        "findings": findings(profile, opt, baseline, defs, missing, best),
        "suitability": {
            "investment": opt["suitability"],
            "insurance": [{"product_id": n["product"]["id"], "name": n["product"]["name"],
                           "scenario": n["scenario"], "suitable": n["suitable"], "reason": n["reason"],
                           "gap": n["gap"], "suggested_amount": n["full"]} for n in opt["needs"]],
        },
        "optimizer": {**opt["stats"], "weights": WEIGHTS, "config": CONFIG,
                      "method": "候選方案枚舉 → 硬性限制過濾 → 帶回壓力測試 → 六構面加權評分（不使用佣金）"},
        "evidence": evidence_catalog(profile, policies, products),
        "assumptions": _assumptions(profile, cap),
    }
