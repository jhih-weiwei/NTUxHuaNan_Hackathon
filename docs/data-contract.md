# 資料格式說明（給銀行端串接 API 用）

> 這是本專案**提議的**資料格式，不是既有的業界標準。目前由 `data/*.json` 模擬，
> 欄位與下方格式一致。正式串接時，實作 `backend/services/data_source.py` 的
> `ApiDataSource`（回傳同樣格式），並設定環境變數 `DATA_SOURCE=api`，其他程式不需更動。

## 資料來源介面

```python
class DataSource(Protocol):
    def get_customer(self) -> dict        # 客戶基本資料
    def get_policies(self) -> list[dict]  # 客戶名下保單
    def get_transactions(self) -> list[dict]  # 客戶授權的銀行交易
```

建議對應的 API（客戶授權後才可呼叫）：

| 方法 | 路徑（建議） | 對應檔案 |
|---|---|---|
| GET | `/customers/{id}` | `mock_policies.json` 的 `customer` |
| GET | `/customers/{id}/policies` | `mock_policies.json` 的 `policies` |
| GET | `/customers/{id}/transactions?from=&to=` | `mock_transactions.json` 的 `transactions` |

## Customer

| 欄位 | 型別 | 說明 |
|---|---|---|
| customer_id | string | 客戶代碼 |
| name | string | 姓名 |

## Policy

| 欄位 | 型別 | 必填 | 說明 |
|---|---|---|---|
| policy_id | string | 是 | 保單唯一識別，同一客戶內不可重複 |
| policy_number | string | 是 | 保單號碼 |
| insurance_company | string | 是 | 保險公司 |
| policy_type | string | 是 | 險種名稱，例：實支實付醫療險 |
| policy_holder | string | 否 | 要保人／被保險人 |
| status | string | 否 | `active` 等 |
| coverage_items | array | 見下 | 保障項目，可為空（純儲蓄險） |
| cash_value | number | 否 | 目前解約金（保單價值準備金） |
| loan_info | object | 否 | `annual_interest_rate`（小數，0.045 = 4.5%）、`max_loan_ratio`（小數）或 `max_loan_amount`（元） |
| surrender_info | object | 否 | `surrender_charge_rate`（小數） |

一張保單至少要有 `coverage_items` 或 `cash_value`。缺少借款利率、可借成數或解約費用率時，該保單不會列入對應的試算，系統不會自行假設數值。

### CoverageItem

| 欄位 | 型別 | 說明 |
|---|---|---|
| name | string | 保障名稱 |
| event_type | enum | `hospitalization` 住院、`emergency` 急診、`surgery` 手術、`outpatient_surgery` 門診手術、`outpatient` 門診、`accident` 意外傷害 |
| benefit_type | enum | `reimbursement` 實支實付、`fixed_daily` 日額定額、`fixed_lump` 一次給付 |
| description | string | 說明（選填） |
| max_per_day / max_per_visit / max_total | number | 實支實付的每日、每次、總額上限（元） |
| daily_amount | number | `fixed_daily` 必填，每日給付金額 |
| lump_sum | number | `fixed_lump` 必填，一次給付金額 |

`event_type`、`benefit_type` 缺漏時，系統會依 `name` 關鍵字推斷（例如含「日額」判為 `fixed_daily`）。建議銀行端直接提供，推斷只是備援。

## Transaction

| 欄位 | 型別 | 說明 |
|---|---|---|
| id | string | 交易代碼 |
| date | string | `YYYY-MM-DD` |
| merchant | string | 特店名稱 |
| amount | number | 金額（元，正數為支出） |
| category | string | 交易分類 |
| description | string | 交易摘要，系統會用它判斷事故類型 |

## 理賠估算規則（程式內建，非 LLM 計算）

- 實支實付：花費依每日、每次、總額上限取小值。
- 日額定額：`daily_amount × 天數`，天數由同一醫院連續日期的交易推算。
- 一次給付：`lump_sum`。
- 同一筆花費被多張實支實付保單涵蓋時，合計不超過實際花費，依各自金額比例分攤（估算）。

## 個資提醒

保單與交易屬個人資料。正式串接時應取得客戶明確授權、傳輸加密，並避免把完整身分證字號、帳號等欄位送進 LLM 或寫入日誌。
