"""Review screen (REVIEW): Sequential anonymous drawing inspection for Civilians."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.canvas_widget import (
    THEME,
    CountdownBar,
    DrawingPreview,
    FlatButton,
    bind_hover,
    make_card,
    ui_font,
)


class ReviewScreen(tk.Frame):
    """Sequential drawing review screen with card-based UI.

    - Civilians inspect drawings one by one (default 5s each, default = pass).
    - If Core flags a drawing as the player's own (is_own_drawing=True or
      can_report=False), skips review and displays a clean waiting card.
    - If Core omits the player's own drawing entirely, simply displays received items.
    - Spy cannot review and sees a waiting card.
    """

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
    ) -> None:
        super().__init__(master, bg=THEME["bg"], padx=20, pady=14)
        self._net_queue = net_queue

        self._timer_id: str | None = None
        self._total_seconds: int = 5
        self._remaining_seconds: int = 0
        self._current_drawing_index: int | None = None
        self._remaining_reports: int = 0
        self._reported_current: bool = False
        self._can_report_current: bool = True

        self._build_civilian_view()
        self._build_own_drawing_skipped_view()
        self._build_spy_waiting_view()

    def _build_civilian_view(self) -> None:
        self._civilian_frame = tk.Frame(self, bg=THEME["bg"])

        # Top header card
        header_card = make_card(self._civilian_frame, padx=16, pady=12)
        header_card.pack(fill="x", pady=(0, 12))

        top_row = tk.Frame(header_card, bg=THEME["surface"])
        top_row.pack(fill="x")

        title_pill = tk.Frame(top_row, bg=THEME["primary_soft"], padx=12, pady=5)
        title_pill.pack(side="left")

        self._title_label = tk.Label(
            title_pill,
            text="🔍 畫作審查 — 畫作 #—",
            font=ui_font(13, "bold"),
            bg=THEME["primary_soft"],
            fg=THEME["primary_text"],
        )
        self._title_label.pack()

        timer_pill = tk.Frame(top_row, bg=THEME["danger_soft"], padx=12, pady=5)
        timer_pill.pack(side="right")

        self._timer_label = tk.Label(
            timer_pill,
            text="⏱ 5s",
            font=ui_font(12, "bold"),
            bg=THEME["danger_soft"],
            fg=THEME["danger_text"],
        )
        self._timer_label.pack()

        self._progress_bar = CountdownBar(header_card, accent_color=THEME["warning"], height=7)
        self._progress_bar.pack(fill="x", pady=(10, 6))

        tk.Label(
            header_card,
            text="請檢查畫作是否直接寫字作弊；沒違規請勿點擊，倒數結束將自動視為通過。",
            font=ui_font(9),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            anchor="w",
        ).pack(fill="x")

        # Main gallery card
        gallery_card = make_card(self._civilian_frame, padx=16, pady=14)
        gallery_card.pack(fill="both", expand=True)

        self.drawing_preview = DrawingPreview(gallery_card)
        self.drawing_preview.pack(anchor="center", pady=(0, 14))

        # Bottom control bar
        control_bar = tk.Frame(
            gallery_card,
            bg=THEME["surface_alt"],
            highlightbackground=THEME["border_light"],
            highlightthickness=1,
            padx=14,
            pady=10,
        )
        control_bar.pack(fill="x")

        info_box = tk.Frame(control_bar, bg=THEME["surface_alt"])
        info_box.pack(side="left")

        self._quota_label = tk.Label(
            info_box,
            text="本回合剩餘可檢舉次數：1",
            font=ui_font(10, "bold"),
            bg=THEME["surface_alt"],
            fg=THEME["primary_text"],
            anchor="w",
        )
        self._quota_label.pack(anchor="w")

        self._status_label = tk.Label(
            info_box,
            text="目前判定：沒違規（預設通過）",
            font=ui_font(9),
            bg=THEME["surface_alt"],
            fg=THEME["text_secondary"],
            anchor="w",
        )
        self._status_label.pack(anchor="w", pady=(2, 0))

        self._report_button = FlatButton(
            control_bar,
            text="🚨 檢舉違規（畫裡有寫字）",
            font=ui_font(11, "bold"),
            bg=THEME["danger"],
            fg="#FFFFFF",
            activebackground=THEME["danger_hover"],
            activeforeground="#FFFFFF",
            disabledforeground=THEME["disabled_fg"],
            relief="flat",
            bd=0,
            padx=18,
            pady=9,
            cursor="hand2",
            command=self.report_violation,
        )
        self._report_button.pack(side="right")
        bind_hover(self._report_button, THEME["danger"], THEME["danger_hover"])

    def _build_own_drawing_skipped_view(self) -> None:
        self._own_drawing_frame = tk.Frame(self, bg=THEME["bg"])

        card = make_card(self._own_drawing_frame, padx=40, pady=40)
        card.pack(expand=True, pady=36)

        tk.Label(
            card,
            text="🛡️",
            font=ui_font(28),
            bg=THEME["primary_soft"],
            fg=THEME["primary"],
            padx=18,
            pady=8,
        ).pack(pady=(0, 14))

        self._own_title_label = tk.Label(
            card,
            text="畫作審查 — 已略過自己的畫作",
            font=ui_font(16, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
        )
        self._own_title_label.pack(pady=(0, 8))

        tk.Label(
            card,
            text="目前輪到你自己的畫作，系統已自動略過審查。\n正在等待其他玩家完成判定……",
            font=ui_font(11),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            justify="center",
        ).pack(pady=(0, 16))

        self._own_progress_bar = CountdownBar(card, accent_color=THEME["primary"], height=7)
        self._own_progress_bar.pack(fill="x", pady=(0, 10))

        self._own_timer_label = tk.Label(
            card,
            text="⏱ 剩餘時間：5s",
            font=ui_font(11, "bold"),
            bg=THEME["primary_soft"],
            fg=THEME["primary_text"],
            padx=12,
            pady=4,
        )
        self._own_timer_label.pack()

    def _build_spy_waiting_view(self) -> None:
        self._waiting_frame = tk.Frame(self, bg=THEME["bg"])

        card = make_card(self._waiting_frame, padx=40, pady=44)
        card.pack(expand=True, pady=40)

        tk.Label(
            card,
            text="🕵️",
            font=ui_font(28),
            bg=THEME["spy_soft"],
            fg=THEME["spy"],
            padx=18,
            pady=8,
        ).pack(pady=(0, 14))

        tk.Label(
            card,
            text="畫作審查階段",
            font=ui_font(17, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
        ).pack(pady=(0, 8))

        tk.Label(
            card,
            text="一般玩家正在逐張審查畫作是否違規，間諜無法參與審查，請稍候……",
            font=ui_font(11),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            justify="center",
        ).pack()

    def _hide_all_views(self) -> None:
        self._civilian_frame.pack_forget()
        self._own_drawing_frame.pack_forget()
        self._waiting_frame.pack_forget()

    def show_spy_waiting(self) -> None:
        """Display waiting card for the Spy during REVIEW phase."""
        self.stop_timer()
        self._current_drawing_index = None
        self._can_report_current = False
        self._hide_all_views()
        self._waiting_frame.pack(fill="both", expand=True)

    def show_drawing(self, payload: dict[str, Any], *, local_role: str = "civilian") -> None:
        """Display one anonymous drawing for review, or skip if it's the player's own."""
        if local_role == "spy" or payload.get("role") == "spy":
            self.show_spy_waiting()
            return

        self.stop_timer()
        self._hide_all_views()

        drawing_index = int(payload.get("drawing_index", 1))
        total_drawings = payload.get("total_drawings")
        time_limit = max(0, int(payload.get("time_limit", 5)))
        self._remaining_reports = max(0, int(payload.get("remaining_reports", 1)))
        self._reported_current = False

        is_own_drawing = bool(payload.get("is_own_drawing", False)) or (
            payload.get("can_report") is False
        )

        if total_drawings is not None:
            title = (
                f"🔍 畫作審查 — 畫作 #{drawing_index}（{drawing_index} / {int(total_drawings)}）"
            )
        else:
            title = f"🔍 畫作審查 — 畫作 #{drawing_index}"

        if is_own_drawing:
            self._current_drawing_index = None
            self._can_report_current = False
            self._own_title_label.configure(text=title)
            self._own_drawing_frame.pack(fill="both", expand=True)
            self._start_countdown(time_limit)
            return

        self._current_drawing_index = drawing_index
        self._can_report_current = True

        drawing_payload = (
            payload.get("drawing") or payload.get("drawing_data") or payload.get("image")
        )

        self._title_label.configure(text=title)
        self.drawing_preview.set_drawing(drawing_payload)
        self._update_quota_and_button()

        if self._remaining_reports <= 0:
            self._status_label.configure(
                text="本回合檢舉次數已用完，等待其他玩家……",
                fg=THEME["text_muted"],
            )
        else:
            self._status_label.configure(
                text="目前判定：沒違規（預設通過）",
                fg=THEME["text_secondary"],
            )

        self._civilian_frame.pack(fill="both", expand=True)
        self._start_countdown(time_limit)

    def _update_quota_and_button(self) -> None:
        self._quota_label.configure(text=f"本回合剩餘可檢舉次數：{self._remaining_reports}")
        can_click = (
            not self._reported_current
            and self._can_report_current
            and self._remaining_reports > 0
            and self._remaining_seconds >= 0
        )
        self._report_button.configure(
            state="normal" if can_click else "disabled",
            bg=THEME["danger"] if can_click else THEME["disabled_bg"],
        )

    def _start_countdown(self, seconds: int) -> None:
        self._total_seconds = max(1, seconds)
        self._remaining_seconds = seconds
        self._update_timer_ui()
        if seconds > 0:
            self._timer_id = self.after(1000, self._tick)

    def _tick(self) -> None:
        self._timer_id = None
        self._remaining_seconds = max(0, self._remaining_seconds - 1)
        self._update_timer_ui()
        if self._remaining_seconds <= 0:
            self._report_button.configure(state="disabled", bg=THEME["disabled_bg"])
            if self._can_report_current and not self._reported_current:
                self._status_label.configure(
                    text="✔ 時間到（視為沒違規），等待下一張……",
                    fg=THEME["success"],
                )
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_ui(self) -> None:
        sec = self._remaining_seconds
        self._timer_label.configure(text=f"⏱ {sec}s")
        self._own_timer_label.configure(text=f"⏱ 剩餘時間：{sec}s")
        self._progress_bar.set_progress(sec, self._total_seconds)
        self._own_progress_bar.set_progress(sec, self._total_seconds)

    def report_violation(self) -> None:
        """Report the current drawing as violating rules and lock button."""
        if (
            self._reported_current
            or not self._can_report_current
            or self._remaining_reports <= 0
            or self._current_drawing_index is None
        ):
            return

        self._reported_current = True
        self._remaining_reports -= 1
        self._update_quota_and_button()
        self._status_label.configure(
            text="🚨 已檢舉此畫作違規，等待下一張……",
            fg=THEME["danger"],
        )

        self._net_queue.put(
            {
                "event": "SUBMIT_REVIEW",
                "payload": {
                    "drawing_index": self._current_drawing_index,
                    "is_violation": True,
                },
            }
        )

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()
