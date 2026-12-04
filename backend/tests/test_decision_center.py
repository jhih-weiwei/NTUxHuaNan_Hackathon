"""AI 財務決策中心測試（只用標準函式庫 unittest）。

執行（在 backend 資料夾）：
    python -m unittest discover -s tests -v
API 測試需要 httpx（FastAPI TestClient 依賴，未列在 requirements.txt）；未安裝時會自動略過。
"""
import copy
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.decision_center import engine  # noqa: E402
from services.decision_center.advisor import (build_payload, generate_advice, rule_based_advice,  # noqa: E402
                                              unknown_numbers, validate_llm_output)
from services.decision_center.engine import run_analysis  # noqa: E402
from services.decision_center.profile import load_demo, load_products  # noqa: E402
from services.decision_center.simulator import scenario_defs, resolve_params, simulate  # noqa: E402

DEMO = load_demo()["profiles"]["CUST-0001"]


def profile(**changes):
    p = copy.deepcopy(DEMO)
    for k, v in changes.items():
        p[k] = v
    return p


def analyze(**req):
    return run_analysis(req)


def plans(r):
    return {p["id"]: p for p in r["plans"]}


class FakeLLM:
    model_id = "fake-model"

    def __init__(self, reply=None, error=None):
        self.reply, self.error, self.calls = reply, error, 0

    def complete(self, system, user, max_tokens=2000):
        self.calls += 1
        if self.error:
            raise self.error
        return self.reply if isinstance(self.reply, str) else json.dumps(self.reply, ensure_ascii=False)


class TestSimulator(unittest.TestCase):
    def setUp(self):
        self.r = analyze()

    def test_gap_formula_identity(self):
        """缺口 = max(0, 需求 − 保險 − 流動資產 − 其他收入)，且與逐月模擬一致。"""
        for sid, s in self.r["baseline"].items():
            expect = max(0, s["needs"]["total"] - s["insurance"]["eligible_total"] - s["liquid"]["total"] - s["other_income"])
            self.assertLessEqual(abs(s["gap"] - expect), 2, sid)
            self.assertEqual(sum(seg["amount"] for seg in s["bar"]) - s["needs"]["total"] <= 2, True, sid)

    def test_income_loss_not_double_counted(self):
        ci = self.r["baseline"]["critical_illness"]
        labels = [n["label"] for n in ci["needs"]["breakdown"]]
        self.assertNotIn("收入損失", labels)
        # 12 個月：生活支出 50,000 + 既有保費 4,000 + 醫療 1,000,000
        self.assertEqual(ci["needs"]["total"], 54000 * 12 + 1000000)
        self.assertEqual(ci["income_loss"], 80000 * 12)

    def test_pending_benefits_not_counted(self):
        ci = self.r["baseline"]["critical_illness"]
        pending = [b for b in ci["insurance"]["items"] if b["status"] == "pending"]
        self.assertTrue(pending, "實支實付應標示待確認")
        eligible = sum(b["amount"] for b in ci["insurance"]["items"] if b["status"] == "eligible")
        self.assertEqual(ci["insurance"]["eligible_total"], eligible)
        # 重大疾病一次金 300,000 + 住院日額 2,000×14 + 手術津貼 15,000
        self.assertEqual(eligible, 300000 + 28000 + 15000)
        accident = [b for b in ci["insurance"]["items"] if "傷害" in b["label"]]
        self.assertTrue(all(b["status"] == "not_applicable" for b in accident))

    def test_policies_not_summed_blindly(self):
        """死亡情境不得把醫療險、意外醫療的保額當成身故給付。"""
        death = self.r["baseline"]["death"]
        self.assertEqual(death["insurance"]["eligible_total"], 0)
        self.assertTrue(any(b["status"] == "pending" for b in death["insurance"]["items"]))

    def test_unrealized_gain_and_earmark_excluded(self):
        liq = self.r["baseline"]["critical_illness"]["liquid"]
        # 存款 2,120,000 − 購屋 1,200,000 + 基金 min(150,000, 140,000) × 0.9
        self.assertEqual(liq["total"], 920000 + 126000)
        self.assertTrue(any(not i["counted"] and "指定用途" in i["label"] for i in liq["items"]))
        self.assertTrue(any(not i["counted"] and "保單價值準備金" in i["label"] for i in liq["items"]))

    def test_use_earmarked_only_when_user_opts_in(self):
        r = analyze(scenario_params={"critical_illness": {"use_earmarked_funds": True}})
        self.assertEqual(r["baseline"]["critical_illness"]["liquid"]["total"], 2120000 + 126000)

    def test_payout_timing_affects_runway(self):
        p, _, _ = engine.load_profile(None, None)
        pols, _, _ = engine.load_policies(None)
        defs = scenario_defs(p)
        params = resolve_params(defs, "critical_illness", {})
        early = simulate(p, pols, "critical_illness", params)
        p2 = copy.deepcopy(p)
        p2["supplemental_protections"][0]["payout_delay_months"] = 12
        late = simulate(p2, pols, "critical_illness", params)
        self.assertEqual(early["gap"], late["gap"])  # 12 個月內都會入帳，總額相同
        self.assertLess(late["runway_months"], early["runway_months"])  # 但較晚入帳，撐得較短

    def test_params_update_results(self):
        a = analyze(scenario_params={"critical_illness": {"medical_cost": 500000}})["baseline"]["critical_illness"]
        b = analyze(scenario_params={"critical_illness": {"medical_cost": 2000000}})["baseline"]["critical_illness"]
        self.assertLess(a["gap"], b["gap"])
        self.assertGreaterEqual(a["runway_months"], b["runway_months"])

    def test_market_crash_scales_with_drop(self):
        a = analyze(scenario_params={"market_crash": {"drop_pct": 20}})["baseline"]["market_crash"]
        b = analyze(scenario_params={"market_crash": {"drop_pct": 50}})["baseline"]["market_crash"]
        self.assertLess(a["liquid"]["investment_loss"], b["liquid"]["investment_loss"])


class TestOptimizerCases(unittest.TestCase):
    def assert_within_budget(self, r):
        for p in r["plans"]:
            a = p["allocation"]
            self.assertLessEqual(a["new_premium"] + a["savings"] + a["invest_monthly"], a["budget"], p["id"])
            self.assertLessEqual(a["new_premium"] + a["savings"] + a["invest_monthly"], a["allocatable"], p["id"])
            self.assertGreaterEqual(a["unallocated"], 0, p["id"])
            self.assertLessEqual(p["capital"]["invest_lump"], r["capital"]["capital"], p["id"])

    # 1. 有大量定存但有明確購屋需求
    def test_case1_home_fund_not_invested(self):
        r = analyze()
        self.assertEqual(r["capital"]["short_term_commitments"], 1200000)
        self.assertEqual(r["capital"]["capital"], 2120000 - 324000 - 1200000)
        for p in r["plans"]:
            self.assertGreaterEqual(p["capital"]["keep_liquid"], 324000, p["id"])
        codes = [f["code"] for f in r["findings"]]
        self.assertIn("earmarked_deposit", codes)
        self.assertIn("time_deposit_not_idle", codes)
        # 全部定存都指定購屋時，沒有任何方案做單筆投資
        deps = copy.deepcopy(DEMO["deposits"])
        deps[1]["earmarks"] = [{"goal_id": "GOAL-HOME", "amount": 2000000}]
        goals = copy.deepcopy(DEMO["goals"])
        goals[0]["amount"] = 2000000
        r2 = analyze(profile=profile(deposits=deps, goals=goals))
        self.assertEqual(r2["capital"]["capital"], 0)
        self.assertTrue(all(p["capital"]["invest_lump"] == 0 for p in r2["plans"]))

    # 2. 已有充分保障
    def test_case2_no_forced_insurance(self):
        sup = [
            {"id": "S1", "label": "重大疾病險", "kind": "critical_illness_lump", "amount": 3000000, "certainty": "confirmed", "payout_delay_months": 1},
            {"id": "S2", "label": "壽險", "kind": "death_lump", "amount": 12000000, "certainty": "confirmed", "payout_delay_months": 1},
            {"id": "S3", "label": "長照險", "kind": "ltc_monthly", "amount": 120000, "certainty": "confirmed", "payout_delay_months": 1, "benefit_months_max": 240},
        ]
        r = analyze(profile=profile(supplemental_protections=sup))
        self.assertTrue(all(s["gap"] == 0 for s in r["baseline"].values()))
        self.assertTrue(all(not p["insurance"] for p in r["plans"]))
        self.assertIn("protection_sufficient", [f["code"] for f in r["findings"]])
        self.assertTrue(all(not x["suitable"] for x in r["suitability"]["insurance"]))

    # 3. 緊急預備金不足
    def test_case3_emergency_shortfall_blocks_investment(self):
        deps = [{"id": "D1", "type": "demand", "balance": 100000, "purpose_confirmed": True}]
        r = analyze(profile=profile(deposits=deps, goals=[g for g in DEMO["goals"] if g["type"] != "home"]))
        self.assertGreater(r["capital"]["emergency_shortfall"], 0)
        for p in r["plans"]:
            self.assertIsNone(p["investment_product"], p["id"])
            self.assertEqual(p["allocation"]["invest_monthly"], 0)
        self.assertEqual(plans(r)["D"]["status"], "deferred")
        self.assertGreater(plans(r)["B"]["allocation"]["savings"], 0)
        self.assertIn("emergency_shortfall", [f["code"] for f in r["findings"]])
        self.assert_within_budget(r)

    # 4. 不符合風險屬性的商品會被排除
    def test_case4_risk_mismatch_excluded(self):
        products = {p["id"]: p for p in load_products()["investment"]}
        for level, max_rr in (("保守型", 2), ("穩健型", 3)):
            r = analyze(profile=profile(risk_profile={"level": level, "confirmed": True}))
            for p in r["plans"]:
                if p["investment_product"]:
                    self.assertLessEqual(products[p["investment_product"]["id"]]["risk_level"], max_rr, (level, p["id"]))
            excluded = {x["product_id"] for x in r["suitability"]["investment"] if not x["suitable"]}
            self.assertEqual(excluded, {pid for pid, x in products.items() if x["risk_level"] > max_rr})
            self.assertTrue(any(x["code"] == "risk_level" and x["count"] > 0 for x in r["optimizer"]["rejected"]))
        r = analyze(profile=profile(risk_profile={"level": "積極型", "confirmed": False}))
        self.assertTrue(all(p["investment_product"] is None for p in r["plans"]))
        self.assertIn("risk_unconfirmed", [f["code"] for f in r["findings"]])

    # 5. 切換方案時壓力測試正確更新
    def test_case5_plan_results_feed_back_into_simulator(self):
        r = analyze()
        p_by = plans(r)
        self.assertEqual(p_by["A"]["stress"], r["baseline"])
        prof, _, _ = engine.load_profile(None, None)
        pols, _, _ = engine.load_policies(None)
        prods = {p["id"]: p for p in load_products()["investment"]}
        for pid in ("B", "C", "D"):
            p = p_by[pid]
            plan_in = {"insurance": p["insurance"], "new_premium": p["allocation"]["new_premium"],
                       "capital_invest": p["capital"]["invest_lump"],
                       "invest_product": prods.get((p["investment_product"] or {}).get("id")) if p["capital"]["invest_lump"] else None}
            for sid in r["scenario_order"]:
                again = simulate(prof, pols, sid, r["params"][sid], plan_in, with_hints=False)
                self.assertEqual(again["gap"], p["stress"][sid]["gap"], (pid, sid))
                self.assertEqual(again["runway_months"], p["stress"][sid]["runway_months"], (pid, sid))
        self.assertLess(p_by["C"]["stress"]["critical_illness"]["gap"], p_by["A"]["stress"]["critical_illness"]["gap"])
        # 單筆投資會降低市場大跌情境的資產
        self.assertLess(p_by["D"]["stress"]["market_crash"]["liquid"]["total"], r["baseline"]["market_crash"]["liquid"]["total"])

    # 6. 保費＋儲蓄＋投資不超過預算
    def test_case6_budget_never_exceeded(self):
        variants = [
            {},
            {"profile": profile(existing_premiums_monthly=12000)},
            {"profile": profile(essential_expenses_monthly=70000)},
            {"profile": profile(essential_expenses_monthly=54000, essential_expenses_include_premiums=True)},
            {"profile": profile(debts=[{"label": "房貸", "balance": 3000000, "monthly_payment": 15000}])},
        ]
        for req in variants:
            r = run_analysis(req)
            self.assert_within_budget(r)
        r = run_analysis({"profile": profile(essential_expenses_monthly=54000, essential_expenses_include_premiums=True)})
        self.assertEqual(r["budget"]["budget"], 80000 - 54000)  # 保費已含在必要支出中，不重複扣除

    # 9. 缺少資料、無預算、無適合商品
    def test_case9_missing_data(self):
        r = analyze(profile=profile(income={"self_monthly": None}))
        self.assertEqual(r["status"], "insufficient_data")
        self.assertEqual(r["plans"], [])
        advice = rule_based_advice(r)
        self.assertFalse(advice["purchase_needed"])
        self.assertTrue(advice["missing_information"])

    def test_case9_no_budget(self):
        r = analyze(profile=profile(essential_expenses_monthly=80000))
        self.assertEqual(r["budget"]["budget"], 0)
        for p in r["plans"]:
            a = p["allocation"]
            self.assertEqual(a["new_premium"] + a["savings"] + a["invest_monthly"], 0, p["id"])
        self.assertIn("no_budget", [f["code"] for f in r["findings"]])

    def test_case9_no_suitable_product(self):
        prods = load_products()
        only_risky = [p for p in prods["investment"] if p["risk_level"] >= 4]
        with mock.patch.object(engine, "load_products", return_value={**prods, "investment": only_risky}):
            r = analyze()
        self.assertTrue(all(p["investment_product"] is None for p in r["plans"]))
        self.assertEqual(plans(r)["D"]["status"], "deferred")
        self.assertIn("no_suitable_product", [f["code"] for f in r["findings"]])

    def test_commission_does_not_affect_ranking(self):
        base = analyze()
        prods = load_products()
        bumped = copy.deepcopy(prods)
        # 把佣金順序完全反轉（原本最低佣金的商品變成最高），方案不應改變
        for group in ("insurance", "investment"):
            for i, p in enumerate(bumped[group]):
                p["bank_commission_rate"] = 0.9 - 0.15 * i if i % 2 else 0.01 * i
        with mock.patch.object(engine, "load_products", return_value=bumped):
            r = analyze()
        key = lambda x: [(p["id"], p["allocation"], p["insurance"], p["investment_product"]) for p in x["plans"]]
        self.assertEqual(key(base), key(r))


class TestAdvisor(unittest.TestCase):
    def setUp(self):
        self.r = analyze()
        self.payload = build_payload(self.r)
        self.fallback = rule_based_advice(self.r)

    def good_reply(self):
        rec = self.r["recommended_plan"]
        return {
            "summary": "目前若發生重大疾病，缺口 NT$ 259,000，資金可支撐 7 個月。",
            "key_risks": ["經濟支柱身故缺口 NT$ 5,054,000"],
            "recommended_plan": rec,
            "recommendation_reasons": ["每月可分配預算 NT$ 26,000，新增保費後仍有餘裕"],
            "rejected_options": ["D", "DEMO-INV-EQ"],
            "rejection_reasons": {"D": "仍有保障缺口", "DEMO-INV-EQ": "風險等級不符"},
            "expected_improvements": [{"metric": "critical_illness.gap", "comment": "缺口補足"}],
            "tradeoffs": ["每月保費增加"], "assumptions": ["假設已過等待期"], "missing_information": [],
            "evidence": [{"evidence_id": "PRD:DEMO-INS-CI:2", "reasoning": "一次給付條款"}],
            "next_actions": ["與專人確認條款"],
        }

    def test_payload_has_no_pii(self):
        text = json.dumps(self.payload, ensure_ascii=False)
        for secret in ("王小明", "CUST-0001", "HN-MED-2024-001", "LF-SAV-2019-203", "DEP-TIME"):
            self.assertNotIn(secret, text)

    def test_valid_reply_passes(self):
        advice, v = validate_llm_output(self.good_reply(), self.r, self.payload, self.fallback)
        self.assertTrue(v["passed"], v)
        self.assertEqual(advice["recommended_plan"], self.r["recommended_plan"])

    # 7. AI 不得編造商品、條款或數字
    def test_case7_fabrication_removed(self):
        bad = self.good_reply()
        bad["recommended_plan"] = "D" if self.r["recommended_plan"] != "D" else "B"
        bad["key_risks"].append("重大疾病缺口其實是 NT$ 1,234,567")
        bad["recommendation_reasons"].append("建議加購 DEMO-INS-FAKE 保證理賠")
        bad["recommendation_reasons"].append("此基金保證報酬 8%")
        bad["rejected_options"].append("華南超級保單")
        bad["evidence"].append({"evidence_id": "PRD:FAKE:99", "reasoning": "第 12 條第 3 頁"})
        bad["expected_improvements"].append({"metric": "made_up_metric", "comment": "x"})
        advice, v = validate_llm_output(bad, self.r, self.payload, self.fallback)
        self.assertEqual(advice["recommended_plan"], self.r["recommended_plan"])
        self.assertTrue(v["notes"])
        text = json.dumps(advice, ensure_ascii=False)
        for fake in ("1,234,567", "DEMO-INS-FAKE", "保證報酬", "華南超級保單", "PRD:FAKE:99", "made_up_metric"):
            self.assertNotIn(fake, text)
        self.assertGreaterEqual(len(v["removed"]), 6)

    def test_number_tolerance_follows_precision(self):
        allowed = [259000.0, 5054000.0]
        self.assertEqual(unknown_numbers("缺口約 25.9 萬", allowed), [])
        self.assertEqual(unknown_numbers("缺口約 259,000 元", allowed), [])
        self.assertEqual(unknown_numbers("約 505 萬", allowed), [])
        self.assertEqual(unknown_numbers("約 260,000 元", allowed), [])
        self.assertTrue(unknown_numbers("缺口約 30 萬", allowed))
        self.assertTrue(unknown_numbers("缺口約 300,000 元", allowed))

    # 8. AI 無法使用時仍可運作
    def test_case8_llm_unavailable(self):
        res = generate_advice(self.r, None)
        self.assertEqual(res["source"], "rules")
        self.assertIn("非 AI", res["label"])
        res = generate_advice(self.r, FakeLLM(error=TimeoutError("bedrock timeout")))
        self.assertEqual(res["source"], "rules")
        self.assertIn("TimeoutError", res["llm_error"])
        res = generate_advice(self.r, FakeLLM(reply="這不是 JSON"))
        self.assertEqual(res["source"], "rules")

    def test_llm_result_labeled_and_cached(self):
        llm = FakeLLM(reply=self.good_reply())
        res = generate_advice(self.r, llm)
        self.assertEqual(res["source"], "llm")
        self.assertIn("Bedrock", res["label"])
        evidence = res["advice"]["evidence"][0]
        self.assertEqual((evidence["clause"], evidence["page"]), ("第 6 條", 3))  # 條款與頁碼來自目錄，非 AI 提供
        again = generate_advice(self.r, llm)
        self.assertTrue(again.get("cached"))
        self.assertEqual(llm.calls, 1)

    def test_insufficient_data_advice(self):
        r = analyze(profile=profile(essential_expenses_monthly=None))
        res = generate_advice(r, None)
        self.assertEqual(res["advice"]["recommended_plan"], "A")
        self.assertFalse(res["advice"]["purchase_needed"])


try:
    from fastapi.testclient import TestClient
    import main
    HAS_CLIENT = True
except Exception:  # httpx 未安裝
    HAS_CLIENT = False


@unittest.skipUnless(HAS_CLIENT, "需要 httpx 才能執行 API 測試")
class TestApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.pop("BEDROCK_MODEL_ID", None)
        cls.c = TestClient(main.app)

    def test_feature_endpoints(self):
        self.assertIn("decision_center", self.c.get("/api/features").json()["features"])
        r = self.c.post("/api/features/decision_center/analyze", json={})
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(d["status"], "ok")
        self.assertEqual(d["advice"]["source"], "rules")
        self.assertFalse(d["llm_configured"])
        self.assertEqual(self.c.post("/api/features/decision_center/advice", json={}).json()["source"], "rules")
        self.assertEqual(self.c.post("/api/features/decision_center/analyze", json={"emergency_months": 99}).status_code, 422)
        bad = self.c.post("/api/features/decision_center/analyze", json={"customer_id": "NOPE"})
        self.assertEqual(bad.status_code, 422)

    def test_uses_policies_from_main_page(self):
        pols = self.c.get("/api/demo/policies").json()["policies"][:1]
        d = self.c.post("/api/features/decision_center/analyze", json={"policies": pols}).json()
        self.assertEqual(len(d["policies"]), 1)
        self.assertIn("我的保單", d["sources"]["policies"])

    # 10. 不影響既有頁面與 API
    def test_case10_existing_api_unchanged(self):
        self.assertEqual(self.c.get("/api/health").json()["status"], "healthy")
        p = self.c.get("/api/demo/policies").json()
        self.assertEqual(len(p["policies"]), 4)
        t = self.c.get("/api/demo/transactions", params={"medical_only": True}).json()["transactions"]
        keys = ("id", "date", "merchant", "amount", "category", "description")
        r = self.c.post("/api/transactions/analyze", json={
            "transactions": [{k: x[k] for k in keys} for x in t], "policies": p["policies"],
            "incident": "11/1 騎機車跌倒"}).json()
        self.assertEqual((len(r["claims"]), r["estimated_total"]), (10, 92800))  # 與加入本功能前相同
        f = self.c.post("/api/advice/funding", json={"need_amount": 30000, "policies": p["policies"]}).json()
        self.assertEqual(f["strategy"], "loan")


if __name__ == "__main__":
    unittest.main()
