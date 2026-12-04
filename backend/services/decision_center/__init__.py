"""AI 財務決策中心：人生風險壓力測試 × 保障與資產配置最佳化 × 可信賴 AI 顧問。

模組分工：
- profile.py    客戶財務資料（Demo / 自訂）驗證與正規化，並把既有保單轉成「情境給付來源」
- simulator.py  人生風險壓力測試（確定性計算）
- optimizer.py  保障與資產配置方案產生、硬性限制過濾、可解釋評分
- advisor.py    AI 白話分析（Amazon Bedrock）＋ 驗證 ＋ 規則式備援
- engine.py     串起以上流程，供 API 使用

所有金額由程式計算，LLM 只負責解釋，不得產生或修改數字。
"""
from .engine import run_analysis  # noqa: F401
