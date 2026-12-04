# AI 財務決策中心（AI Financial Decision Center）

> Other platforms tell you what to buy. We help you understand what you need.

三項功能整合在同一頁：人生風險壓力測試 → 保障與資產配置最佳化 → 改善前後比較 → 可信賴 AI 說明。
所有金額由後端規則引擎計算，AI 只負責解釋。

## 使用方式

- 前端分頁：「AI 財務決策中心」（`frontend/src/features/decision_center/`，由擴充區自動載入）
- 後端端點（`backend/features/decision_center.py`，自動掛在 `/api/features/decision_center/`）

| 方法 | 路徑 | 說明 |
|---|---|---|
| POST | `/analyze` | 確定性計算：壓力測試、方案、規則式說明。不呼叫 AI |
| POST | `/advice` | 同樣的計算結果交給 Amazon Bedrock 產生白話說明，經驗證後回傳；失敗時回傳規則式分析 |
| GET | `/demo` | 以示範客戶執行 `/analyze` |

請求內容（皆為選填）：

```json
{
  "customer_id": "CUST-0001",
  "profile": null,
  "policies": [],
  "scenario_params": { "critical_illness": { "medical_cost": 1500000 } },
  "emergency_months": 6,
  "selected_scenario": "critical_illness"
}
```

- `policies` 有值時使用「我的保單」頁的保單，否則從主系統 `DataSource` 帶入。
- `profile` 有值時使用自訂財務資料，否則讀 `data/decision_center_demo.json`。

## 架構

```
backend/services/decision_center/
├── profile.py    財務資料載入、驗證、缺漏檢查；存款拆成「可動用／指定用途／用途未確認」
├── simulator.py  人生風險壓力測試（逐月現金流模擬）
├── optimizer.py  預算與存量計算、候選方案列舉、硬性限制、六構面評分
├── advisor.py    Bedrock 說明、去識別化、輸出驗證、規則式備援
└── engine.py     串接流程、方案輸出、規則結論、證據目錄
```

重用的既有程式：`services.policy_schema.sanitize_policy`（保單驗證）、`services.matcher.compute_amount`
（日額與實支實付上限計算）、`services.funding.plan_funding`（缺口出現時提示保單借款額度，不計入缺口）、
`services.data_source.get_data_source`（銀行帶入保單）、`services.llm.get_llm`（Bedrock 設定）。
**沒有修改任何既有檔案。**

## 一、人生風險壓力測試

五種情境：重大疾病、失業與收入中斷、經濟支柱身故、長期照護、投資大幅下跌。每個情境的可調參數與預設值由
`scenario_defs()` 提供，前端依此產生滑桿。

```
財務缺口 = max(0, 情境期間總需求 − 符合情境的保險給付 − 可動用流動資產 − 情境期間其他收入)
```

逐月模擬：事件發生於第 1 個月，每月「剩餘收入 + 當月入帳給付 − 支出」累計到流動資產。

| 規則 | 做法 |
|---|---|
| 不重複計算 | 需求只算支出；收入損失只顯示，不加進需求 |
| 保單不可直接加總 | 依情境逐項判斷：日額與一次給付依參數計算；實支實付需依收據核定，標示「待確認」不計入；意外險不給付疾病；醫療險不給付身故 |
| 待確認 | 條件不明確（例如儲蓄險未提供身故金額、政府失業給付）一律不計入缺口，另外列出 |
| 指定用途資金 | 預設不動用（例如購屋金）；使用者勾選後才計入，並提示目標會延後 |
| 未實現獲利 | 投資以 min(市值, 成本) 計算，再依風險等級保守折價；股市大跌情境改用跌幅 × 連動係數 |
| 保單價值準備金 | 不計入（需借款或解約），缺口出現時顯示既有「資金建議」的借款額度參考 |
| 給付時間 | 一次金約第 2 個月入帳；長照月給付含 90 天免責期 |
| 可支撐月數 | 餘額第一次小於 0 前的月數；情境期間結束後仍假設收入未恢復，最長 120 個月 |
| 身故情境 | 被保險人名下保單停止繳費；負債一次清償；加計喪葬費與子女教育金 |

## 二、保障與資產配置最佳化

```
每月可分配預算 = max(0, 收入 − 必要支出 − 既有保費 − 負債月付 − 其他固定支出)
可評估存量資金 = max(0, 存款 − 緊急預備金 − 短期承諾 − 其他保留)
```

- 必要支出若已包含保費或還款（`essential_expenses_include_*`），不重複扣除。
- 緊急預備金 = 月數（3～12，可調）×（必要支出＋保費＋負債月付）。
- 短期承諾：36 個月內的目標（已指定的存款＋尚未籌措的金額）。其他保留：較長期的指定用途與用途未確認的存款。
- 每月預算保留 20% 生活彈性，只配置 80%。

候選方案 = 保額組合（各缺口 0／一半／單獨補足／組合補足）× 每月儲蓄比例（100%～0%）× 單筆投入比例（0～75%）× 投資商品。

硬性限制（不符合即排除，並統計排除次數）：

1. 新增保費＋儲蓄＋投資 ≤ 每月可分配預算
2. 總保費 ≤ 月收入 15%
3. 投資商品風險等級 ≤ 風險屬性上限（保守 RR2、穩健 RR3、積極 RR5）；風險屬性未確認時不投資
4. 緊急預備金不足時不投資
5. 商品建議持有期間 ≤ 可投資期間
6. 指定用途與短期承諾的資金不列入存量資金
7. 保額不超過缺口（取整到投保單位），且符合投保年齡

每個通過的候選帶回壓力測試（五個情境）重新計算，依六個構面評分（0～100）：

| 構面 | 計算 |
|---|---|
| 保障完整度 | 各情境「需求被覆蓋比例」與「可支撐月數 / 情境期間」各半，再平均 |
| 緊急預備金 | (已備妥預備金 + 12 個月儲蓄) / 目標 |
| 保費負擔 | 1 − 新增保費 / 每月預算 |
| 資金流動性 | (保留存款 + 12 個月儲蓄) / 每月固定支出 / 12 個月 |
| 短期目標 | 短期目標已籌措比例 |
| 長期累積 | 基準報酬試算的增值 / 理論最大增值 |

| 權重 | 保障 | 預備金 | 保費 | 流動性 | 短期 | 累積 |
|---|---|---|---|---|---|---|
| B 保障優先（不投資） | .45 | .15 | .10 | .15 | .10 | .05 |
| C 均衡配置 | .30 | .10 | .15 | .15 | .10 | .20 |
| D 資產累積優先（必須含投資，否則「暫緩」） | .10 | .10 | .15 | .10 | .10 | .45 |
| 中性（選出建議方案） | .30 | .15 | .15 | .15 | .10 | .15 |

A「維持現況」也參與比較；分數相同時優先選擇支出較少的方案。排序完全不使用 `bank_commission_rate`（有測試確認反轉佣金不影響結果）。

## 三、可信賴 AI 顧問（Amazon Bedrock）

- 沿用 `services/llm.py` 的 `BedrockLLM`（Converse API、`BEDROCK_MODEL_ID`、`AWS_REGION`、本機 AWS 憑證）。未設定時不呼叫。
- 只有使用者按「請 AI 解釋」才會呼叫；相同輸入快取（最多 32 筆），符合競賽「控制呼叫頻率」規定。
- 送出的資料去識別化：不含姓名、客戶代碼、保單號碼、存款代碼。保單只傳險種名稱。
- 回覆格式：`summary, key_risks, recommended_plan, recommendation_reasons, rejected_options, rejection_reasons,
  expected_improvements, tradeoffs, assumptions, missing_information, evidence, next_actions`。
- 驗證：
  - `recommended_plan` 必須等於規則引擎結果，否則改回並記錄
  - `expected_improvements` 只能選指標 key，前後數值由系統填入
  - `evidence` 只能引用證據目錄 id，文件名稱、條款、頁碼、原文由系統填入；沒有原文的項目顯示「無法提供頁碼或條款編號」
  - 文字中的數字必須能在送給 AI 的資料中找到（依書寫精度容許誤差，最多 2%），否則移除該段
  - 含「保證報酬」「一定理賠」「已為您申購」等用語的段落移除
- 失敗、逾時、格式錯誤或主要內容都未通過驗證時，回傳 `source: "rules"` 的規則式分析，畫面標示「規則式分析（非 AI 產生）」。

## 資料：既有 vs Demo

| 資料 | 來源 |
|---|---|
| 客戶（王小明 CUST-0001）與 4 張保單 | 既有：`data/mock_policies.json`（經主系統 DataSource） |
| 收入、支出、存款、投資、目標、風險屬性 | Demo：`data/decision_center_demo.json` → `profiles.CUST-0001` |
| 重大疾病一次給付 NT$300,000 | Demo 補充保障（主系統保單格式沒有重大疾病欄位） |
| 保險與投資商品、條款原文 | Demo 虛構商品，名稱皆標示（Demo） |

### Profile 格式（自訂客戶或日後串接銀行 API 用）

| 欄位 | 說明 |
|---|---|
| `age`, `marital_status`, `children`, `retirement_age` | 基本資料 |
| `income.self_monthly / spouse_monthly / other_monthly` | 收入。`self` 為主要經濟支柱 |
| `essential_expenses_monthly` | 必要支出；`essential_expenses_include_premiums`、`essential_expenses_include_debt_payments` 避免重複扣除 |
| `existing_premiums_monthly`, `other_fixed_commitments_monthly` | 既有保費與其他固定支出 |
| `deposits[]` | `type`（demand/time）、`balance`、`purpose_confirmed`、`earmarks[{goal_id, amount}]` |
| `investments[]` | `market_value`、`cost_basis`、`risk_level`（1～5）、`market_beta`、`liquidation_haircut` |
| `debts[]` | `balance`、`monthly_payment` |
| `risk_profile` | `level`（保守型/穩健型/積極型）、`confirmed` |
| `goals[]` | `type`（home/education/protection/retirement/other）、`amount`、`months_until` |
| `supplemental_protections[]` | `kind`（critical_illness_lump/death_lump/ltc_monthly）、`amount`、`certainty`（confirmed/pending）、`payout_delay_months` |

缺少收入或必要支出時回傳 `status: "insufficient_data"`，不產生任何推薦。

## 測試

```bash
cd backend
python -m unittest discover -s tests -v   # API 測試需要 httpx<0.28（未列入 requirements.txt）
```

## 已知限制

- 費率、報酬率、給付時間、折價比例皆為 Demo 假設，非精算結果。
- 主系統保單格式沒有身故、重大疾病、長照欄位，這些保障暫以 Demo 補充資料提供。
- 既有保單沒有條款原文，無法引用頁碼與條款編號，系統會明確標示。
- 改善後試算假設新保單已過等待期；情境期間暫停每月儲蓄與投資。
