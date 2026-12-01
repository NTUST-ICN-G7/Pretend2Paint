"""單機測試模式：真的主程式與畫面，其他三位玩家由電腦扮演，不連線。

uv run python -m pretend2paint.ui.solo
"""

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.app import App
from pretend2paint.ui.solo_game import SoloGame

TICK_MS = 100


def attach(root: tk.Tk, game: SoloGame, net_queue: queue.Queue[Any]) -> None:
    """定時把主程式的指令交給假 runtime。"""

    def step() -> None:
        while True:
            try:
                game.handle(net_queue.get_nowait())
            except queue.Empty:
                break
        game.tick()
        root.after(TICK_MS, step)

    step()


def main() -> None:
    root = tk.Tk()
    net_queue: queue.Queue[Any] = queue.Queue()
    ui_queue: queue.Queue[Any] = queue.Queue()
    App(root, net_queue, ui_queue)
    root.title("Pretend2Paint（單機測試）")
    attach(root, SoloGame(ui_queue), net_queue)
    root.mainloop()


if __name__ == "__main__":
    main()
