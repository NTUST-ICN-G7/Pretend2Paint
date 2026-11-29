"""Runtime：背景 asyncio 執行緒，把 p2p、streaming、core 接起來並執行 core 的 Effect。

與 UI 之間的 queue 契約見 `pretend2paint.common.app`；公開 API 見同目錄的 README.md。
"""

from .game import GameRuntime, RuntimeOptions
from .thread import RuntimeThread

__all__ = ["GameRuntime", "RuntimeOptions", "RuntimeThread"]
