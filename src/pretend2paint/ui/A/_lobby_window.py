"""Tkinter Waiting / Lobby screen prototype."""

import tkinter as tk
from queue import Queue
from tkinter import ttk

from pretend2paint.ui.A._lobby import (
    _format_player_label,
    _LobbyPlayer,
    _start_game_event,
    _StartGameEvent,
)


class _LobbyScreen(ttk.Frame):
    """Display room details, players, and the current player's lobby action."""

    def __init__(
        self,
        parent: tk.Misc,
        ui_to_core: Queue[_StartGameEvent],
        room_id: str,
        players: list[_LobbyPlayer],
        is_current_player_host: bool,
    ) -> None:
        super().__init__(parent, padding=20)
        self._ui_to_core = ui_to_core
        self._status = tk.StringVar(value="等待房主開始遊戲。")

        ttk.Label(self, text="Lobby", font=("TkDefaultFont", 18, "bold")).grid(
            row=0, column=0, sticky="w", pady=(0, 16)
        )
        ttk.Label(self, text=f"房間：{room_id}").grid(row=1, column=0, sticky="w", pady=(0, 12))
        ttk.Label(self, text="玩家").grid(row=2, column=0, sticky="w")

        for row, player in enumerate(players, start=3):
            ttk.Label(self, text=f"• {_format_player_label(player)}").grid(
                row=row, column=0, sticky="w", pady=2
            )

        action_row = len(players) + 3
        if is_current_player_host:
            ttk.Button(
                self,
                text="開始遊戲",
                command=self._start_game,
            ).grid(row=action_row, column=0, sticky="ew", pady=(16, 8))
        else:
            ttk.Label(self, text="等待房主開始").grid(
                row=action_row, column=0, sticky="w", pady=(16, 8)
            )

        ttk.Label(self, textvariable=self._status, wraplength=320).grid(
            row=action_row + 1, column=0, sticky="w"
        )
        self.columnconfigure(0, weight=1)

    def _start_game(self) -> None:
        """Enqueue the planned start-game event."""
        self._ui_to_core.put(_start_game_event())
        self._status.set("Prototype：已產生 START_GAME 事件；尚未連接 Core。")


def _main() -> None:
    """Open the standalone Lobby screen prototype."""
    root = tk.Tk()
    root.title("Pretend2Paint - Lobby Prototype")
    root.resizable(False, False)

    ui_to_core: Queue[_StartGameEvent] = Queue()
    players = [
        _LobbyPlayer(name="Alice", is_host=True),
        _LobbyPlayer(name="Bob", is_host=False),
        _LobbyPlayer(name="Charlie", is_host=False),
    ]
    _LobbyScreen(
        root,
        ui_to_core,
        room_id="room-123",
        players=players,
        is_current_player_host=True,
    ).grid(sticky="nsew")
    root.mainloop()


if __name__ == "__main__":
    _main()
