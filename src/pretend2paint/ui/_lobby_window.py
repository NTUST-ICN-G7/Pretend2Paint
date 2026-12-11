"""Lobby 畫面：房間資訊卡、玩家卡片格、開始遊戲。

送出的事件格式不變（``_lobby.py``）；畫面樣式來自 ``theme.py``。

預覽::

    uv run python -m pretend2paint.ui._lobby_window
"""

import tkinter as tk
from collections.abc import Sequence
from queue import Queue

from pretend2paint.ui._lobby import (
    GRID_COLUMNS,
    _avatar_letter,
    _LobbyInfo,
    _LobbyPlayer,
    _slot_count,
    _start_game_event,
    _start_hint,
    _StartGameEvent,
)
from pretend2paint.ui.i18n import tr
from pretend2paint.ui.theme import (
    COLORS,
    SPACE,
    PillButton,
    RoundedCard,
    font,
    label,
    rounded_rect,
)

TILE_W, TILE_H = 124, 150
COMPACT_W, COMPACT_H = 172, 56
COMPACT_COLUMNS = 3
AVATAR_COLORS = (
    COLORS["primary"],
    COLORS["accent"],
    COLORS["success"],
    "#A78BFA",
    COLORS["secondary_shadow"],
    "#EC4899",
    "#14B8A6",
    "#6366F1",
)
DOTS_MS = 450


class _LobbyScreen(tk.Frame):
    """房間資訊、玩家卡片，以及房主的「開始遊戲」。

    :param info: 房間設定（局數、作畫秒數、人數上下限）；不給就用預設值。
    :param host_ips: 開房者自己的 IP，顯示給別人手動輸入。
    :param can_start: Core 說現在能不能開始（``PlayerView.can_start``）。
    """

    def __init__(
        self,
        parent: tk.Misc,
        ui_to_core: Queue[_StartGameEvent],
        room_id: str,
        players: list[_LobbyPlayer],
        is_current_player_host: bool,
        *,
        info: _LobbyInfo | None = None,
        host_ips: Sequence[str] = (),
        can_start: bool = True,
    ) -> None:
        super().__init__(parent, bg=COLORS["bg"], padx=SPACE["lg"], pady=SPACE["md"])
        self._ui_to_core = ui_to_core
        self._info = info or _LobbyInfo()
        self._players = players
        self._is_host = is_current_player_host
        self._dots = 0
        self._dots_id: str | None = None

        self._build_header(room_id)
        body = tk.Frame(self, bg=COLORS["bg"])
        body.pack(fill="both", expand=True, pady=(SPACE["md"], 0))
        self._build_info_card(body, room_id, host_ips)
        self._build_players_card(body, can_start)

    # ---------------------------------------------------------------- 標題列

    def _build_header(self, room_id: str) -> None:
        bar = tk.Canvas(self, height=64, bg=COLORS["bg"], highlightthickness=0, bd=0)
        bar.pack(fill="x")

        def draw(_event: object = None) -> None:
            bar.delete("all")
            w = bar.winfo_width()
            rounded_rect(bar, 0, 0, w, 64, 20, fill=COLORS["primary"], outline="")
            bar.create_text(24, 32, text=tr("🏠  等待房間"), anchor="w", font=font("title"),
                            fill=COLORS["text_on_primary"])  # fmt: skip
            rounded_rect(bar, w - 200, 14, w - 16, 50, 18, fill=COLORS["primary_shadow"],
                         outline="")  # fmt: skip
            bar.create_text(w - 108, 32, text=tr("房號  {code}", code=room_id), font=font("body_bold"),
                            fill=COLORS["text_on_primary"])  # fmt: skip

        bar.bind("<Configure>", draw)

    # ---------------------------------------------------------------- 房間資訊

    def _build_info_card(self, parent: tk.Frame, room_id: str, host_ips: Sequence[str]) -> None:
        card = RoundedCard(parent, padding=SPACE["lg"])
        card.pack(side="left", fill="y", padx=(0, SPACE["md"]))
        body = card.body
        label(body, tr("房號"), "caption", fg=COLORS["text_secondary"]).pack(anchor="w")
        tk.Label(
            body,
            text=room_id,
            font=(font("display")[0], 34, "bold"),
            bg=COLORS["primary_soft"],
            fg=COLORS["primary_text"],
            padx=SPACE["md"],
        ).pack(anchor="w", pady=(SPACE["xs"], SPACE["md"]))

        info = self._info
        host = next((p.name for p in self._players if p.is_host), "—")
        rows = (
            ("👥", tr("玩家"), f"{len(self._players)} / {info.max_players}"),
            ("🎯", tr("局數"), "—" if info.rounds is None else tr("{n} 局", n=info.rounds)),
            (
                "⏱",
                tr("作畫時間"),
                "—" if info.draw_seconds is None else tr("{n} 秒", n=info.draw_seconds),
            ),
            ("👑", tr("房主"), host),
        )
        for icon, name, value in rows:
            row = tk.Frame(body, bg=COLORS["surface"])
            row.pack(fill="x", pady=3)
            label(row, icon, "body").pack(side="left", padx=(0, SPACE["sm"]))
            label(row, name, "body", fg=COLORS["text_secondary"]).pack(side="left")
            label(row, value, "body_bold").pack(side="right", padx=(SPACE["md"], 0))

        if host_ips:
            tip = tk.Frame(body, bg=COLORS["surface_alt"], padx=12, pady=10)
            tip.pack(fill="x", pady=(SPACE["md"], 0))
            label(tip, tr("其他人也可以輸入你的 IP 加入"), "caption",
                  fg=COLORS["text_secondary"]).pack(anchor="w")  # fmt: skip
            label(tip, "\n".join(host_ips), "body_bold", fg=COLORS["primary_text"]).pack(anchor="w")

    # ---------------------------------------------------------------- 玩家卡片

    def _build_players_card(self, parent: tk.Frame, can_start: bool) -> None:
        card = RoundedCard(parent, padding=SPACE["lg"])
        card.pack(side="left", fill="both", expand=True)
        body = card.body
        title = tk.Frame(body, bg=COLORS["surface"])
        title.pack(fill="x")
        label(title, tr("玩家"), "heading").pack(side="left")
        label(
            title,
            tr("至少 {n} 人才能開始", n=self._info.min_players),
            "caption",
            fg=COLORS["text_muted"],
        ).pack(side="left", padx=SPACE["sm"], pady=(6, 0))

        grid = tk.Frame(body, bg=COLORS["surface"])
        grid.pack(pady=SPACE["md"])
        slots = _slot_count(len(self._players), self._info)
        compact = slots > 2 * GRID_COLUMNS  # 三排大卡片放不下，改成橫式小卡片
        columns = COMPACT_COLUMNS if compact else GRID_COLUMNS
        for index in range(slots):
            player = self._players[index] if index < len(self._players) else None
            make = self._compact_tile if compact else self._tile
            tile = make(grid, player, index)
            tile.grid(row=index // columns, column=index % columns, padx=5, pady=5)

        footer = tk.Frame(body, bg=COLORS["surface"])
        footer.pack(fill="x", side="bottom")
        hint = _start_hint(self._players, self._info, is_host=self._is_host)
        enough = len(self._players) >= self._info.min_players
        if self._is_host:
            self._start_button = PillButton(
                footer,
                tr("▶  開始遊戲"),
                self._start_game,
                variant="secondary",
                size="lg",
                width=260,
            )
            self._start_button.configure(state="normal" if can_start else "disabled")
            self._start_button.pack(side="right")
        self._status = label(
            footer,
            hint,
            "body_bold" if enough else "body",
            fg=COLORS["success"] if enough and self._is_host else COLORS["text_secondary"],
            wraplength=250,
            justify="left",
        )
        self._status.pack(side="left")
        if not self._is_host or not enough:
            self._waiting_text = hint
            self._animate_dots()

    def _tile(self, parent: tk.Frame, player: _LobbyPlayer | None, index: int) -> tk.Canvas:
        tile = tk.Canvas(
            parent,
            width=TILE_W,
            height=TILE_H,
            bg=COLORS["surface"],
            highlightthickness=0,
            bd=0,
        )
        cx = TILE_W / 2
        if player is None:
            rounded_rect(tile, 3, 3, TILE_W - 3, TILE_H - 3, 18, fill=COLORS["surface_alt"],
                         outline=COLORS["border"], width=2, dash=(6, 4))  # fmt: skip
            tile.create_text(cx, 62, text="+", font=(font("title")[0], 30, "bold"),
                             fill=COLORS["border"])  # fmt: skip
            tile.create_text(cx, 108, text=tr("等待中…"), font=font("caption"),
                             fill=COLORS["text_muted"])  # fmt: skip
            return tile

        fill = COLORS["primary_soft"] if player.is_me else COLORS["surface"]
        edge = COLORS["primary"] if player.is_me else COLORS["border"]
        rounded_rect(tile, 3, 3, TILE_W - 3, TILE_H - 3, 18, fill=fill, outline=edge, width=2)
        color = AVATAR_COLORS[index % len(AVATAR_COLORS)]
        tile.create_oval(cx - 34, 26, cx + 34, 94, fill=color, outline="#FFFFFF", width=4)
        tile.create_text(cx, 60, text=_avatar_letter(player.name),
                         font=(font("title")[0], 26, "bold"), fill="#FFFFFF")  # fmt: skip
        if player.is_host:
            tile.create_text(cx, 18, text="👑", font=(font("title")[0], 18))
        name = player.name if len(player.name) <= 6 else player.name[:5] + "…"
        tile.create_text(cx, 114, text=name, font=font("body_bold"), fill=COLORS["text"])
        tag = tr("你") if player.is_me else tr("房主") if player.is_host else ""
        if tag:
            tile.create_text(cx, 136, text=tag, font=font("caption"),
                             fill=COLORS["primary_text"])  # fmt: skip
        return tile

    def _compact_tile(self, parent: tk.Frame, player: _LobbyPlayer | None, index: int) -> tk.Canvas:
        """人多時用的橫式小卡片：左邊頭像，右邊名字。"""
        w, h = COMPACT_W, COMPACT_H
        tile = tk.Canvas(parent, width=w, height=h, bg=COLORS["surface"],
                         highlightthickness=0, bd=0)  # fmt: skip
        if player is None:
            rounded_rect(tile, 2, 2, w - 2, h - 2, 14, fill=COLORS["surface_alt"],
                         outline=COLORS["border"], width=2, dash=(6, 4))  # fmt: skip
            tile.create_text(w / 2, h / 2, text=tr("等待中…"), font=font("caption"),
                             fill=COLORS["text_muted"])  # fmt: skip
            return tile
        fill = COLORS["primary_soft"] if player.is_me else COLORS["surface"]
        edge = COLORS["primary"] if player.is_me else COLORS["border"]
        rounded_rect(tile, 2, 2, w - 2, h - 2, 14, fill=fill, outline=edge, width=2)
        color = AVATAR_COLORS[index % len(AVATAR_COLORS)]
        tile.create_oval(10, 9, 48, 47, fill=color, outline="#FFFFFF", width=3)
        tile.create_text(29, 28, text=_avatar_letter(player.name),
                         font=(font("title")[0], 16, "bold"), fill="#FFFFFF")  # fmt: skip
        name = player.name if len(player.name) <= 6 else player.name[:5] + "…"
        crown = "👑 " if player.is_host else ""
        tile.create_text(58, 20, text=crown + name, anchor="w", font=font("body_bold"),
                         fill=COLORS["text"])  # fmt: skip
        tag = tr("你") if player.is_me else tr("房主") if player.is_host else ""
        if tag:
            tile.create_text(58, 40, text=tag, anchor="w", font=font("caption"),
                             fill=COLORS["primary_text"])  # fmt: skip
        return tile

    # ---------------------------------------------------------------- 動作

    def _animate_dots(self) -> None:
        self._dots = (self._dots + 1) % 4
        self._status.configure(text=self._waiting_text + "." * self._dots)
        self._dots_id = self.after(DOTS_MS, self._animate_dots)

    def destroy(self) -> None:
        if self._dots_id is not None:
            self.after_cancel(self._dots_id)
            self._dots_id = None
        super().destroy()

    def _start_game(self) -> None:
        """送出開始遊戲；按過就先停用，避免連按。"""
        self._ui_to_core.put(_start_game_event())
        self._start_button.configure(state="disabled")
        self._status.configure(text=tr("正在開始……"), fg=COLORS["text_secondary"])


def _main() -> None:
    """單獨打開 Lobby 預覽（假資料）。"""
    root = tk.Tk()
    root.title("Pretend2Paint")
    root.geometry("1100x720")
    root.minsize(960, 640)
    root.configure(bg=COLORS["bg"])
    players = [
        _LobbyPlayer(name="呈恩", is_host=True, is_me=True),
        _LobbyPlayer(name="小美", is_host=False),
        _LobbyPlayer(name="阿狗", is_host=False),
        _LobbyPlayer(name="Kevin", is_host=False),
    ]
    _LobbyScreen(
        root,
        Queue(),
        room_id="8427",
        players=players,
        is_current_player_host=True,
        info=_LobbyInfo(rounds=5, draw_seconds=60),
        host_ips=("192.168.0.118",),
    ).pack(fill="both", expand=True)
    root.mainloop()


if __name__ == "__main__":
    _main()
