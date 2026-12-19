"""Main Menu（Landing）畫面：Logo、暱稱、建立房間、加入房間、附近的房間。

送出的事件格式不變（``_landing.py``）；畫面樣式來自 ``theme.py``。

預覽::

    uv run python -m pretend2paint.ui._landing_window
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from queue import Queue

from pretend2paint.ui._landing import (
    _create_room_event,
    _join_room_event,
    _normalize_player_name,
    _UiEvent,
)
from pretend2paint.ui.app_logic import RoomChoice
from pretend2paint.ui.i18n import set_language, tr
from pretend2paint.ui.settings_dialog import SettingsDialog
from pretend2paint.ui.theme import (
    COLORS,
    SPACE,
    PillButton,
    RoundedCard,
    font,
    label,
    rounded_rect,
    styled_entry,
)

FORM_WIDTH = 340
LOGO_WIDTH = 420
HINT_IDLE = "輸入暱稱，建立房間或加入朋友的房間。"


class _LandingScreen(tk.Frame):
    """Main Menu：把建立／加入房間的事件放進 queue。

    :param on_quit: 按「離開遊戲」時呼叫；不給就關閉整個視窗。
    :param on_language: 在設定視窗選了別的語言時呼叫（參數是語言代碼）；
        不給就只切換語言、重建這個畫面（預覽用）。
    """

    def __init__(
        self,
        parent: tk.Misc,
        ui_to_core: Queue[_UiEvent],
        on_quit: Callable[[], None] | None = None,
        on_language: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"])
        self._ui_to_core = ui_to_core
        self._on_quit = on_quit
        self._on_language = on_language
        self._player_name = tk.StringVar(master=self)
        self._room_id = tk.StringVar(master=self)
        self._rooms_key: tuple[RoomChoice, ...] | None = None

        self._stage = tk.Canvas(self, bg=COLORS["bg"], highlightthickness=0, bd=0)
        self._stage.pack(fill="both", expand=True)
        self._card = RoundedCard(self._stage, padding=SPACE["lg"])
        self._card_item = self._stage.create_window(0, 0, window=self._card, anchor="nw")
        self._settings_button = PillButton(
            self._stage, tr("⚙  設定"), self._open_settings, variant="ghost", size="sm"
        )
        self._settings_item = self._stage.create_window(
            0, SPACE["md"], window=self._settings_button, anchor="ne"
        )
        self._build_form(self._card.body)
        self._stage.bind("<Configure>", self._layout)
        self._card.bind("<Configure>", self._layout, add="+")

    # ---------------------------------------------------------------- 表單

    def _build_form(self, body: tk.Frame) -> None:
        label(body, tr("準備好開畫了嗎？"), "heading").pack(anchor="w")
        label(body, tr("你的暱稱"), "caption", fg=COLORS["text_secondary"]).pack(
            anchor="w", pady=(SPACE["md"], SPACE["xs"])
        )
        self._name_entry = styled_entry(body, self._player_name, width=24)
        self._name_entry.pack(fill="x", ipady=8)
        self._name_entry.bind("<Return>", lambda _e: self._create_room())

        self._choices = tk.Frame(body, bg=COLORS["surface"])
        self._choices.pack(fill="x", pady=(SPACE["lg"], 0))
        self._create_room_button = PillButton(
            self._choices, tr("▶  建立房間"), self._create_room, size="lg", width=FORM_WIDTH
        )
        self._create_room_button.pack(pady=(0, SPACE["sm"] + 2))
        self._join_option_button = PillButton(
            self._choices,
            tr("🔍  加入房間"),
            self._show_join_form,
            variant="ghost",
            size="lg",
            width=FORM_WIDTH,
        )
        self._join_option_button.pack()

        self._join_form = tk.Frame(body, bg=COLORS["surface"])
        label(
            self._join_form, tr("房號（4 位數）或房主 IP"), "caption", fg=COLORS["text_secondary"]
        ).pack(anchor="w", pady=(0, SPACE["xs"]))
        self._room_id_entry = styled_entry(self._join_form, self._room_id, width=24)
        self._room_id_entry.pack(fill="x", ipady=8)
        self._room_id_entry.bind("<Return>", lambda _e: self._join_room())
        buttons = tk.Frame(self._join_form, bg=COLORS["surface"])
        buttons.pack(fill="x", pady=(SPACE["md"], 0))
        half = (FORM_WIDTH - SPACE["sm"]) // 2
        self._join_confirm_button = PillButton(buttons, tr("確認加入"), self._join_room, width=half)
        self._join_confirm_button.configure(state="disabled")
        self._join_confirm_button.pack(side="left")
        PillButton(buttons, tr("取消"), self._cancel_join, variant="ghost", width=half).pack(
            side="right"
        )

        self._status = label(
            body,
            tr(HINT_IDLE),
            "caption",
            fg=COLORS["text_secondary"],
            wraplength=FORM_WIDTH,
            justify="left",
        )
        self._status.pack(anchor="w", pady=(SPACE["md"], 0))

        tk.Frame(body, bg=COLORS["border"], height=1).pack(fill="x", pady=SPACE["md"])
        label(body, tr("附近的房間"), "body_bold").pack(anchor="w")
        self._room_list = tk.Frame(body, bg=COLORS["surface"])
        self._room_list.pack(fill="x", pady=(SPACE["xs"], 0))
        self.set_rooms(())

        quit_row = tk.Frame(body, bg=COLORS["surface"])
        quit_row.pack(fill="x", pady=(SPACE["md"], 0))
        quit_link = label(
            quit_row, tr("⏏  離開遊戲"), "caption", fg=COLORS["text_muted"], cursor="hand2"
        )
        quit_link.pack(side="right")
        quit_link.bind("<ButtonRelease-1>", lambda _e: self._quit())

        self._player_name.trace_add("write", self._update_join_button_state)
        self._room_id.trace_add("write", self._update_join_button_state)

    def set_rooms(self, rooms: Sequence[RoomChoice]) -> None:
        """更新「附近的房間」；點一下可加入的房間就帶入房號。"""
        key = tuple(rooms)
        if key == self._rooms_key:
            return
        self._rooms_key = key
        for child in self._room_list.winfo_children():
            child.destroy()
        if not rooms:
            label(
                self._room_list,
                tr("還沒找到房間，可以自己開一間！"),
                "caption",
                fg=COLORS["text_muted"],
            ).pack(anchor="w", pady=SPACE["xs"])
            return
        for room in rooms[:4]:
            self._room_row(room)

    def _room_row(self, room: RoomChoice) -> None:
        row_bg = COLORS["surface_alt"]
        row = tk.Frame(self._room_list, bg=row_bg, padx=12, pady=8)
        row.pack(fill="x", pady=3)
        tk.Label(
            row,
            text=room.code,
            font=font("body_bold"),
            bg=COLORS["primary_soft"] if room.open else COLORS["disabled"],
            fg=COLORS["primary_text"] if room.open else COLORS["disabled_text"],
            padx=8,
        ).pack(side="left")
        tk.Label(
            row, text=room.name, font=font("caption"), bg=row_bg, fg=COLORS["text"], padx=8
        ).pack(side="left")
        tk.Label(
            row,
            text=f"👥 {room.players}" + ("" if room.open else tr("・遊戲中")),
            font=font("caption"),
            bg=row_bg,
            fg=COLORS["text_secondary"],
        ).pack(side="right")
        if room.open:
            for widget in (row, *row.winfo_children()):
                widget.configure(cursor="hand2")
                widget.bind("<ButtonRelease-1>", lambda _e, c=room.code: self._pick_room(c))

    def _pick_room(self, code: str) -> None:
        self._room_id.set(code)
        self._show_join_form()

    # ---------------------------------------------------------------- 背景與 Logo

    def _layout(self, _event: object = None) -> None:
        stage = self._stage
        w, h = stage.winfo_width(), stage.winfo_height()
        if w < 2 or h < 2:
            return
        stage.delete("deco")
        self._draw_background(w, h)
        card_w, card_h = self._card.winfo_reqwidth(), self._card.winfo_reqheight()
        gap = SPACE["xl"]
        left = max(SPACE["lg"], (w - LOGO_WIDTH - gap - card_w) // 2)
        self._draw_logo(left + LOGO_WIDTH / 2, h / 2)
        stage.coords(self._card_item, left + LOGO_WIDTH + gap, max(SPACE["lg"], (h - card_h) / 2))
        stage.coords(self._settings_item, w - SPACE["md"], SPACE["md"])
        stage.tag_lower("bg")

    def _draw_background(self, w: int, h: int) -> None:
        stage = self._stage
        for x1, y1, x2, y2, color in (
            (-0.08, -0.15, 0.28, 0.32, COLORS["bg_blob_1"]),
            (0.72, 0.66, 1.1, 1.18, COLORS["bg_blob_2"]),
            (0.82, -0.12, 1.08, 0.22, COLORS["bg_blob_3"]),
            (-0.06, 0.78, 0.2, 1.12, COLORS["bg_blob_3"]),
        ):
            stage.create_oval(
                x1 * w, y1 * h, x2 * w, y2 * h, fill=color, outline="", tags=("deco", "bg")
            )
        for fx, fy, size, color in (
            (0.06, 0.48, 10, COLORS["secondary"]),
            (0.46, 0.12, 8, COLORS["accent"]),
            (0.95, 0.42, 9, COLORS["primary"]),
            (0.52, 0.9, 7, COLORS["secondary"]),
        ):
            self._star(fx * w, fy * h, size, color)

    def _star(self, x: float, y: float, r: float, color: str) -> None:
        """四角星星。"""
        q = r / 3
        points = (x, y - r, x + q, y - q, x + r, y, x + q, y + q, x, y + r, x - q, y + q, x - r, y)
        self._stage.create_polygon(
            (*points, x - q, y - q), fill=color, outline="", tags=("deco", "bg")
        )

    def _draw_logo(self, cx: float, cy: float) -> None:
        stage = self._stage
        tags = "deco"
        # 調色盤＋畫筆
        px, py = cx, cy - 120
        stage.create_oval(px - 70, py - 52, px + 70, py + 52, fill="#FFFFFF",
                          outline=COLORS["border"], width=3, tags=tags)  # fmt: skip
        stage.create_oval(px + 18, py + 8, px + 44, py + 32, fill=COLORS["bg"],
                          outline=COLORS["border"], width=2, tags=tags)  # fmt: skip
        for dx, dy, color in (
            (-40, -14, COLORS["accent"]),
            (-14, -30, COLORS["secondary"]),
            (16, -26, COLORS["success"]),
            (40, -6, COLORS["primary"]),
            (-34, 16, "#EC4899"),
        ):
            stage.create_oval(px + dx - 11, py + dy - 11, px + dx + 11, py + dy + 11,
                              fill=color, outline="", tags=tags)  # fmt: skip
        stage.create_line(px + 50, py + 50, px + 100, py - 26, width=10, capstyle="round",
                          fill="#8B5E3C", tags=tags)  # fmt: skip
        stage.create_line(px + 96, py - 20, px + 112, py - 46, width=15, capstyle="round",
                          fill=COLORS["accent"], tags=tags)  # fmt: skip

        # 文字 Logo：白邊＋立體陰影
        self._logo_text(cx, cy, "Pretend", COLORS["primary"], 46)
        self._logo_text(cx, cy + 62, "2Paint", COLORS["secondary"], 56)
        pill_y = cy + 132
        rounded_rect(stage, cx - 124, pill_y - 21, cx + 124, pill_y + 21, 21,
                     fill=COLORS["surface"], outline="", tags=tags)  # fmt: skip
        stage.create_text(cx, pill_y, text=tr("畫一畫・藏起來・猜間諜！"), font=font("body_bold"),
                          fill=COLORS["primary_text"], tags=tags)  # fmt: skip

    def _logo_text(self, x: float, y: float, text: str, color: str, size: int) -> None:
        stage = self._stage
        face = ("Arial Rounded MT Bold", size, "bold")
        stage.create_text(x + 3, y + 6, text=text, font=face, fill=COLORS["primary_shadow"],
                          tags="deco")  # fmt: skip
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            stage.create_text(x + dx, y + dy, text=text, font=face, fill="#FFFFFF", tags="deco")
        stage.create_text(x, y, text=text, font=face, fill=color, tags="deco")

    # ---------------------------------------------------------------- 動作

    def _set_status(self, text: str, *, error: bool = False) -> None:
        self._status.configure(text=text, fg=COLORS["error"] if error else COLORS["text_secondary"])

    def _create_room(self) -> None:
        """檢查暱稱後送出建立房間。"""
        try:
            event = _create_room_event(self._player_name.get())
        except ValueError:
            self._set_status(tr("請先輸入暱稱。"), error=True)
            self._name_entry.focus_set()
            return
        self._ui_to_core.put(event)
        self._set_status(tr("正在建立房間……"))

    def _join_room(self) -> None:
        """檢查欄位後送出加入房間。"""
        try:
            event = _join_room_event(self._player_name.get(), self._room_id.get())
        except ValueError:
            self._set_status(tr("請輸入暱稱和房號。"), error=True)
            return
        self._ui_to_core.put(event)
        self._set_status(tr("正在加入房間……"))

    def _show_join_form(self) -> None:
        """有暱稱才顯示房號欄位。"""
        try:
            _normalize_player_name(self._player_name.get())
        except ValueError:
            self._set_status(tr("請先輸入暱稱。"), error=True)
            self._name_entry.focus_set()
            return
        self._choices.pack_forget()
        self._join_form.pack(fill="x", pady=(SPACE["lg"], 0), before=self._status)
        self._room_id_entry.focus_set()
        self._set_status(tr("輸入房號，或點下面的房間。"))

    def _cancel_join(self) -> None:
        """回到建立／加入兩個選項。"""
        self._join_form.pack_forget()
        self._choices.pack(fill="x", pady=(SPACE["lg"], 0), before=self._status)
        self._room_id.set("")
        self._set_status(tr(HINT_IDLE))

    def _update_join_button_state(self, *_trace_details: str) -> None:
        """暱稱和房號都有填才可以按確認加入。"""
        can_join = bool(self._player_name.get().strip() and self._room_id.get().strip())
        self._join_confirm_button.configure(state="normal" if can_join else "disabled")

    def _open_settings(self) -> None:
        SettingsDialog(self, self._on_language or set_language)

    @property
    def player_name(self) -> str:
        return self._player_name.get()

    def set_player_name(self, name: str) -> None:
        self._player_name.set(name)

    def _quit(self) -> None:
        if self._on_quit is not None:
            self._on_quit()
        else:
            self.winfo_toplevel().destroy()


def _main() -> None:
    """單獨打開 Main Menu 預覽（假資料）。"""
    root = tk.Tk()
    root.title("Pretend2Paint")
    root.geometry("1100x720")
    root.minsize(960, 640)
    ui_to_core: Queue[_UiEvent] = Queue()
    rooms = (RoomChoice("8427", "呈恩的房間", 3, True), RoomChoice("1093", "小美的房間", 4, False))
    screens: list[_LandingScreen] = []

    def build() -> None:
        for old in screens:
            old.destroy()
        screens[:] = [_LandingScreen(root, ui_to_core, on_language=switch)]
        screens[0].pack(fill="both", expand=True)
        screens[0].set_rooms(rooms)

    def switch(code: str) -> None:
        set_language(code)
        build()

    build()
    root.mainloop()


if __name__ == "__main__":
    _main()
