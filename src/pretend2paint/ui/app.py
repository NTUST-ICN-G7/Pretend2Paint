"""UI 主程式：開視窗、從 ui_queue 取事件、依階段切換畫面、把操作放進 net_queue。

不 import runtime（分層規則）；由 ``__main__.py`` 把兩個 queue 交進來。
"""

import logging
import queue
import tkinter as tk
from collections.abc import Callable
from math import ceil
from typing import Any

from pretend2paint.common.app import LeaveRoom
from pretend2paint.core.flow import CastVote, GuessWord, NextRound, PlayerView
from pretend2paint.ui._landing_window import _LandingScreen
from pretend2paint.ui._lobby import _lobby_info, _LobbyPlayer
from pretend2paint.ui._lobby_window import _LobbyScreen
from pretend2paint.ui._role_prompt_window import _RolePromptScreen
from pretend2paint.ui.app_logic import (
    AppState,
    EventAdapter,
    Screen,
    drawing_to_canvas,
    room_choices,
    room_code,
    waiting_text,
)
from pretend2paint.ui.countdown import Countdown
from pretend2paint.ui.drawing_screens import DrawingScreen, SpyDrawingScreen
from pretend2paint.ui.i18n import load_language, save_language, tr, word
from pretend2paint.ui.theme import COLORS, PillButton, font
from pretend2paint.ui.tk_screens import RoundResultScreen, SpyGuessScreen
from pretend2paint.ui.tk_voting import VotingScreen
from pretend2paint.ui.waiting_screen import WaitingScreen

logger = logging.getLogger(__name__)

POLL_MS = 50


class App:
    """主程式。

    :param net_queue: UI → runtime（``AppCommand`` 或 Core 的 ``UiCommand``）。
    :param ui_queue: runtime → UI（``AppEvent``、``ViewChanged``、``GameOver``）。
    """

    def __init__(
        self, root: tk.Tk, net_queue: queue.Queue[Any], ui_queue: queue.Queue[Any]
    ) -> None:
        self.root = root
        self._net = net_queue
        self._ui = ui_queue
        self.state = AppState()
        self._adapter = EventAdapter(net_queue.put, self.state)
        self._countdown = Countdown()
        self._current: tk.Widget | None = None
        self._started: dict[Screen, Any] = {}
        """畫圖畫面目前是為哪一局開始的；同一局重送不可清掉畫布。"""

        force_light(root)
        root.title("Pretend2Paint")
        root.protocol("WM_DELETE_WINDOW", root.destroy)
        root.geometry("1100x760")
        root.minsize(960, 660)
        root.configure(bg=COLORS["bg"])
        self._body = tk.Frame(root, bg=COLORS["bg"])
        self._body.pack(fill="both", expand=True)
        self._build_bar()
        self._build_screens()
        self._refresh()
        root.after(POLL_MS, self._poll)

    # ---------------------------------------------------------------- 建立畫面

    def _build_bar(self) -> None:
        bar = tk.Frame(self.root, bg=COLORS["bg"])
        bar.pack(side="bottom", fill="x", padx=8, pady=4)
        self._error = tk.Label(
            bar,
            fg=COLORS["error"],
            bg=COLORS["bg"],
            font=font("caption"),
            anchor="w",
            wraplength=480,
            justify="left",
        )
        self._error.pack(side="left", fill="x", expand=True)
        self._leave = PillButton(
            bar, tr("⏏  離開房間"), self._leave_room, variant="ghost", size="sm"
        )

    def _build_screens(self) -> None:
        self._landing_page = _LandingScreen(
            self._body,
            self._adapter,  # type: ignore[arg-type]
            on_language=self._change_language,
        )
        self._lobby_page = tk.Frame(self._body, bg=COLORS["bg"])
        self._role_page = tk.Frame(self._body, bg=COLORS["bg"])
        self._waiting = WaitingScreen(self._body)
        self._drawing = DrawingScreen(self._body, self._adapter, authoritative=True)  # type: ignore[arg-type]
        self._spy_drawing = SpyDrawingScreen(self._body, self._adapter, authoritative=True)  # type: ignore[arg-type]
        self._voting = VotingScreen(
            self._body,
            on_vote=lambda label: self._net.put(CastVote(label)),
            on_abstain=lambda: self._net.put(CastVote(None)),
        )
        self._guess = SpyGuessScreen(
            self._body, on_guess=lambda text: self._net.put(GuessWord(text))
        )
        self._result = RoundResultScreen(
            self._body,
            on_leave=self._leave_room,
            on_next_round=lambda: self._net.put(NextRound()),
        )
        self._pages: dict[Screen, tuple[tk.Widget, Callable[[PlayerView], None]]] = {
            Screen.LOBBY: (self._lobby_page, self._show_lobby),
            Screen.ROLE: (self._role_page, self._show_role),
            Screen.DRAWING: (self._drawing, self._show_drawing),
            Screen.SPY_DRAWING: (self._spy_drawing, self._show_spy_drawing),
            Screen.VOTING: (self._voting, self._voting.show),
            Screen.SPY_GUESS: (self._guess, self._guess.show),
            Screen.RESULT: (self._result, self._result.show),
        }

    # ---------------------------------------------------------------- 事件

    def _poll(self) -> None:
        changed = False
        while True:
            try:
                event = self._ui.get_nowait()
            except queue.Empty:
                break
            self.state.apply(event)
            changed = True
        if changed:
            try:
                self._refresh()
            except Exception:
                logger.exception("畫面更新失敗")
                self._error.config(text=tr("畫面更新失敗，請看終端機的錯誤訊息"))
        self._auto_submit()
        self.root.after(POLL_MS, self._poll)

    def _change_language(self, code: str) -> None:
        """存下語言設定，重建所有畫面（只在 Main Menu 打開設定，所以不會打斷遊戲）。"""
        save_language(code)
        name = self._landing_page.player_name
        for page in (self._landing_page, *(page for page, _show in self._pages.values()),
                     self._waiting):  # fmt: skip
            page.destroy()
        self._current = None
        self._started.clear()
        self._build_screens()
        self._landing_page.set_player_name(name)
        self._leave.configure(text=tr("⏏  離開房間"))
        self._refresh()

    def _leave_room(self) -> None:
        self._net.put(LeaveRoom())

    def _refresh(self) -> None:
        state, screen = self.state, self.state.screen
        self._error.config(text=state.error)
        if state.in_room and screen is not Screen.RESULT:  # 結算畫面自己有離開按鈕
            self._leave.pack(side="right")
        else:
            self._leave.pack_forget()
        if screen not in (Screen.DRAWING, Screen.SPY_DRAWING):
            self._countdown.sync(None, None)
        if not state.in_room:
            self._started.clear()

        if screen is Screen.LANDING:
            self._landing_page.set_rooms(room_choices(state.rooms))
            self._switch(self._landing_page)
        elif screen is Screen.WAITING or state.view is None:
            self._waiting.set_text(waiting_text(state.view))
            self._switch(self._waiting)
        else:
            page, show = self._pages[screen]
            show(state.view)
            self._switch(page)

    def _switch(self, page: tk.Widget) -> None:
        if page is self._current:
            return
        if self._current is not None:
            self._current.pack_forget()
        page.pack(fill="both", expand=True)
        self._current = page

    # ---------------------------------------------------------------- 各畫面

    def _show_lobby(self, view: PlayerView) -> None:
        room = self.state.room
        assert room is not None
        key = (room.room_id, view.players, view.is_owner, view.settings, view.can_start)
        if self._started.get(Screen.LOBBY) == key:
            return
        self._started[Screen.LOBBY] = key
        _clear(self._lobby_page)
        players = [
            _LobbyPlayer(p.nickname, p.id == self.state.host_id, p.id == room.my_id)
            for p in view.players
        ]
        _LobbyScreen(
            self._lobby_page,
            self._adapter,  # type: ignore[arg-type]
            room_id=room_code(room.room_id),
            players=players,
            is_current_player_host=view.is_owner,
            info=_lobby_info(view.settings),
            host_ips=room.local_ips if room.is_owner else (),
            can_start=view.can_start,
        ).pack(fill="both", expand=True)

    def _show_role(self, view: PlayerView) -> None:
        key = (view.attempt_id, view.my_role, view.my_text)
        if self._started.get(Screen.ROLE) == key:
            return
        self._started[Screen.ROLE] = key
        _clear(self._role_page)
        assert view.my_role is not None
        text = {"answer" if view.my_role == "civilian" else "hint": word(view.my_text)}
        _RolePromptScreen(self._role_page, view.round_no, view.my_role, **text).pack(
            fill="both", expand=True
        )

    def _show_drawing(self, view: PlayerView) -> None:
        self._start_drawing(Screen.DRAWING, self._drawing, view, {"hint": word(view.my_text)})

    def _show_spy_drawing(self, view: PlayerView) -> None:
        refs = [] if view.reference is None else [drawing_to_canvas(view.reference)]
        self._start_drawing(Screen.SPY_DRAWING, self._spy_drawing, view, {"drawings": refs})

    def _start_drawing(
        self,
        screen: Screen,
        page: DrawingScreen | SpyDrawingScreen,
        view: PlayerView,
        payload: dict[str, Any],
    ) -> None:
        seconds = view.seconds_left
        self._countdown.sync((view.attempt_id, view.phase), seconds)
        # 參考圖可能比階段晚到，到了要重新開始；其他重送都不動畫布。
        key = (view.attempt_id, view.reference if screen is Screen.SPY_DRAWING else None)
        remaining = self._countdown.remaining()
        if self._started.get(screen) != key:
            self._started[screen] = key
            page.start({**payload, "time_limit": 0 if remaining is None else ceil(remaining)})
        page.update_submission(view, drawing_open=remaining != 0)

    def _auto_submit(self) -> None:
        """時間到自動交畫（DESIGN.md：倒數到 0 由 UI 送出）；畫面自己會擋重複送。"""
        if self._countdown.remaining() != 0:
            return
        if self._current is self._drawing:
            self._drawing.submit_at_deadline()
        elif self._current is self._spy_drawing:
            self._spy_drawing.submit_at_deadline()


def force_light(root: tk.Tk) -> None:
    """macOS 深色模式下仍用淺色外觀。

    各畫面的背景是固定的淺色，文字卻多半用系統預設色，深色模式會變成白底白字。
    """
    if root.tk.call("tk", "windowingsystem") != "aqua":
        return
    try:
        root.tk.call("::tk::unsupported::MacWindowStyle", "appearance", root, "aqua")
    except tk.TclError:
        logger.warning("無法切換成淺色外觀", exc_info=True)


def _clear(frame: tk.Misc) -> None:
    for child in frame.winfo_children():
        child.destroy()


def run(net_queue: queue.Queue[Any], ui_queue: queue.Queue[Any]) -> None:
    """開視窗直到使用者關閉；在主執行緒呼叫。"""
    load_language()
    root = tk.Tk()
    App(root, net_queue, ui_queue)
    root.mainloop()
