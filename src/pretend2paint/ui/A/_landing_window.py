"""Tkinter Landing screen prototype."""

import tkinter as tk
from queue import Queue
from tkinter import ttk

from pretend2paint.ui.A._landing import (
    _create_room_event,
    _join_room_event,
    _normalize_player_name,
    _UiEvent,
)


class _LandingScreen(ttk.Frame):
    """Landing form that sends planned UI events to a queue."""

    def __init__(self, parent: tk.Misc, ui_to_core: Queue[_UiEvent]) -> None:
        super().__init__(parent, padding=20)
        self._ui_to_core = ui_to_core

        self._player_name = tk.StringVar()
        self._room_id = tk.StringVar()
        self._status = tk.StringVar(value="建立房間，或先選擇加入房間。")

        ttk.Label(self, text="Pretend2Paint", font=("TkDefaultFont", 18, "bold")).grid(
            row=0, column=0, columnspan=2, pady=(0, 20)
        )
        ttk.Label(self, text="玩家名稱").grid(row=1, column=0, sticky="w", pady=4)
        ttk.Entry(self, textvariable=self._player_name, width=30).grid(
            row=1, column=1, sticky="ew", pady=4
        )

        self._create_room_button = ttk.Button(
            self,
            text="建立房間",
            command=self._create_room,
        )
        self._create_room_button.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 16))

        self._join_option_button = ttk.Button(
            self,
            text="加入房間",
            command=self._show_join_form,
        )
        self._join_option_button.grid(
            row=3,
            column=0,
            columnspan=2,
            sticky="ew",
            pady=(0, 16),
        )

        self._join_form = ttk.Frame(self)
        ttk.Label(self._join_form, text="房間 ID").grid(row=0, column=0, sticky="w", pady=4)
        self._room_id_entry = ttk.Entry(
            self._join_form,
            textvariable=self._room_id,
            width=30,
        )
        self._room_id_entry.grid(row=0, column=1, sticky="ew", pady=4)
        self._join_confirm_button = ttk.Button(
            self._join_form,
            text="確認加入",
            command=self._join_room,
            state=tk.DISABLED,
        )
        self._join_confirm_button.grid(row=1, column=0, sticky="ew", pady=(8, 16), padx=(0, 4))
        ttk.Button(
            self._join_form,
            text="取消",
            command=self._cancel_join,
        ).grid(row=1, column=1, sticky="ew", pady=(8, 16), padx=(4, 0))
        self._join_form.grid(
            row=4,
            column=0,
            columnspan=2,
            sticky="ew",
        )
        self._join_form.grid_remove()

        ttk.Label(self, textvariable=self._status, wraplength=320).grid(
            row=5, column=0, columnspan=2, sticky="w"
        )
        self.columnconfigure(1, weight=1)
        self._join_form.columnconfigure(1, weight=1)
        self._player_name.trace_add("write", self._update_join_button_state)
        self._room_id.trace_add("write", self._update_join_button_state)

    def _create_room(self) -> None:
        """Validate the player name and enqueue a create-room event."""
        try:
            event = _create_room_event(self._player_name.get())
        except ValueError as error:
            self._status.set(str(error))
            return

        self._ui_to_core.put(event)
        self._status.set("Prototype：已產生 CREATE_ROOM 事件；尚未連接 Core。")

    def _join_room(self) -> None:
        """Validate the form and enqueue a join-room event."""
        try:
            event = _join_room_event(
                self._player_name.get(),
                self._room_id.get(),
            )
        except ValueError as error:
            self._status.set(str(error))
            return

        self._ui_to_core.put(event)
        self._status.set("Prototype：已產生 JOIN_ROOM 事件；尚未連接 Core。")

    def _show_join_form(self) -> None:
        """Show the room ID field after the player selects join-room."""
        try:
            _normalize_player_name(self._player_name.get())
        except ValueError as error:
            self._status.set(str(error))
            return

        self._create_room_button.grid_remove()
        self._join_option_button.grid_remove()
        self._join_form.grid()
        self._room_id_entry.focus_set()
        self._status.set("請輸入房間 ID。")

    def _cancel_join(self) -> None:
        """Hide the join form and return to the Landing choices."""
        self._join_form.grid_remove()
        self._create_room_button.grid()
        self._join_option_button.grid()
        self._room_id.set("")
        self._status.set("建立房間，或先選擇加入房間。")

    def _update_join_button_state(self, *_trace_details: str) -> None:
        """Enable joining only when both required fields contain text."""
        can_join = bool(self._player_name.get().strip() and self._room_id.get().strip())
        self._join_confirm_button.configure(state=tk.NORMAL if can_join else tk.DISABLED)


def _main() -> None:
    """Open the standalone Landing screen prototype."""
    root = tk.Tk()
    root.title("Pretend2Paint - Landing Prototype")
    root.resizable(False, False)

    ui_to_core: Queue[_UiEvent] = Queue()
    _LandingScreen(root, ui_to_core).grid(sticky="nsew")
    root.mainloop()


if __name__ == "__main__":
    _main()
