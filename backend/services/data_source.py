"""資料來源介面。

目前以 data/*.json 模擬「銀行端 Open Finance API」回傳的客戶保單與交易。
正式串接時，實作一個同介面的 ApiDataSource（呼叫銀行 API），
並設定環境變數 DATA_SOURCE=api，其他程式碼不需更動。
API 欄位格式見 docs/data-contract.md。
"""
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Protocol

DATA_DIR = Path(__file__).resolve().parent.parent.parent / "data"


class DataSource(Protocol):
    def get_customer(self) -> Dict[str, Any]: ...
    def get_policies(self) -> List[Dict[str, Any]]: ...
    def get_transactions(self) -> List[Dict[str, Any]]: ...


class JsonDataSource:
    """讀取 data/ 底下的假資料。"""

    def _load(self, name: str) -> dict:
        with open(DATA_DIR / name, encoding="utf-8") as f:
            return json.load(f)

    def get_customer(self) -> Dict[str, Any]:
        return self._load("mock_policies.json")["customer"]

    def get_policies(self) -> List[Dict[str, Any]]:
        return self._load("mock_policies.json")["policies"]

    def get_transactions(self) -> List[Dict[str, Any]]:
        return self._load("mock_transactions.json")["transactions"]


def get_data_source() -> DataSource:
    kind = os.getenv("DATA_SOURCE", "json").lower()
    if kind == "json":
        return JsonDataSource()
    raise NotImplementedError(
        f"DATA_SOURCE={kind} 尚未實作，請依 docs/data-contract.md 實作 ApiDataSource"
    )
