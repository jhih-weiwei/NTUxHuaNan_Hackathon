"""功能擴充區（後端）。

隊友新增功能的方式：複製 _template.py，改名成 your_feature.py（檔名不要以 _ 開頭），
裡面有一個 `router` 即可。啟動時會自動載入，路徑為 /api/features/<檔名>/...

某個功能載入失敗只會被記錄並略過，不會影響主流程與其他功能。
"""
import importlib
import logging
import pkgutil
from typing import List

logger = logging.getLogger("features")


def load_features(app) -> List[str]:
    loaded: List[str] = []
    for mod_info in pkgutil.iter_modules(__path__):
        name = mod_info.name
        if name.startswith("_"):
            continue
        try:
            module = importlib.import_module(f"{__name__}.{name}")
            router = getattr(module, "router")
            app.include_router(router, prefix=f"/api/features/{name}", tags=[f"feature:{name}"])
            loaded.append(name)
        except Exception:
            logger.exception("功能 %s 載入失敗，已略過", name)
    return loaded
