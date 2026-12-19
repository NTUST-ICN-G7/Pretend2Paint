"""RuntimeThread：在背景執行緒跑 GameRuntime 的 asyncio event loop（ADR 0004）。

UI 在主執行緒，兩邊只透過兩個 `queue.Queue` 溝通：

- `net_queue`（UI → runtime）：`AppCommand` 或 core 的 `UiCommand`。
- `ui_queue`（runtime → UI）：`AppEvent`、core 的 `ViewChanged` / `GameOver`。
"""

import asyncio
import logging
import queue
import threading
from typing import Any

from pretend2paint.common.app import Shutdown

from .game import GameRuntime, RuntimeOptions

logger = logging.getLogger(__name__)


class RuntimeThread:
    """背景網路執行緒。

    Args:
        net_queue: UI → runtime 的指令。
        ui_queue: runtime → UI 的事件。
        options: 網路設定。
    """

    def __init__(
        self,
        net_queue: queue.Queue[Any],
        ui_queue: queue.Queue[Any],
        options: RuntimeOptions | None = None,
    ) -> None:
        self._net = net_queue
        self._ui = ui_queue
        self._options = options
        self._thread: threading.Thread | None = None

    @property
    def is_alive(self) -> bool:
        """背景執行緒是否還在跑。"""
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        """啟動背景執行緒（立刻返回）。

        Raises:
            RuntimeError: 已經啟動過。
        """
        if self._thread is not None:
            raise RuntimeError("RuntimeThread already started")
        self._thread = threading.Thread(target=self._main, name="pretend2paint-net", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """送出 `Shutdown` 並等背景執行緒結束（從主執行緒呼叫）。可重複呼叫。"""
        if self._thread is None:
            return
        if self._thread.is_alive():
            self._net.put(Shutdown())
            self._thread.join(timeout)

    def _main(self) -> None:
        try:
            asyncio.run(self._run())
        except Exception:
            logger.exception("runtime thread crashed")

    async def _run(self) -> None:
        runtime = GameRuntime(self._ui, self._options)
        await runtime.start()
        try:
            while True:
                command = await asyncio.to_thread(self._net.get)
                await runtime.handle_command(command)
                if isinstance(command, Shutdown):
                    break
        finally:
            await runtime.stop()
