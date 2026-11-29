"""Review screen (REVIEW): Sequential anonymous drawing inspection for Civilians."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.canvas_widget import DrawingPreview


class ReviewScreen(tk.Frame):
    """Sequential drawing review screen.

    - Civilians inspect drawings one by one (default 5s each, default = pass).
    - Clicking "檢舉違規" sends SUBMIT_REVIEW to net_queue and locks the button
      for the current drawing.
    - Spy cannot review and sees a waiting view.
    """

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
    ) -> None:
        super().__init__(master, padx=16, pady=12)
        self._net_queue = net_queue

        self._timer_id: str | None = None
        self._remaining_seconds: int = 0
        self._current_drawing_index: int | None = None
        self._remaining_reports: int = 0
        self._reported_current: bool = False
        self._can_report_current: bool = True

        self._build_civilian_view()
        self._build_spy_waiting_view()

    def _build_civilian_view(self) -> None:
        self._civilian_frame = tk.Frame(self)

        # Header row: progress & timer
        header = tk.Frame(self._civilian_frame)
        header.pack(fill="x", pady=(0, 8))

        self._title_label = tk.Label(
            header,
            text="畫作審查 — 畫作 #—",
            font=("TkDefaultFont", 15, "bold"),
        )
        self._title_label.pack(side="left")

        self._timer_label = tk.Label(
            header,
            text="剩餘時間：5s",
            font=("TkDefaultFont", 13, "bold"),
            fg="#D32F2F",
        )
        self._timer_label.pack(side="right")

        # Rule reminder
        tk.Label(
            self._civilian_frame,
            text="請檢查畫作是否直接寫字作弊；沒違規請勿點擊，時間到自動視為通過。",
            fg="#424242",
        ).pack(anchor="w", pady=(0, 8))

        # Anonymous read-only drawing preview
        self.drawing_preview = DrawingPreview(self._civilian_frame)
        self.drawing_preview.pack(pady=(0, 12))

        # Bottom controls: remaining quota + report violation button
        control_bar = tk.Frame(self._civilian_frame)
        control_bar.pack(fill="x")

        info_box = tk.Frame(control_bar)
        info_box.pack(side="left")

        self._quota_label = tk.Label(
            info_box,
            text="本回合剩餘可檢舉次數：1",
            font=("TkDefaultFont", 11, "bold"),
            fg="#1565C0",
        )
        self._quota_label.pack(anchor="w")

        self._status_label = tk.Label(
            info_box,
            text="目前判定：沒違規（預設）",
            fg="#616161",
        )
        self._status_label.pack(anchor="w")

        self._report_button = tk.Button(
            control_bar,
            text="檢舉違規（畫裡有寫字）",
            font=("TkDefaultFont", 12, "bold"),
            bg="#D32F2F",
            fg="#FFFFFF",
            padx=16,
            pady=8,
            command=self.report_violation,
        )
        self._report_button.pack(side="right")

    def _build_spy_waiting_view(self) -> None:
        self._waiting_frame = tk.Frame(self, pady=60)

        tk.Label(
            self._waiting_frame,
            text="畫作審查階段",
            font=("TkDefaultFont", 16, "bold"),
            fg="#8E24AA",
        ).pack(pady=(0, 12))

        tk.Label(
            self._waiting_frame,
            text="一般玩家正在逐張審查畫作是否違規，間諜無法參與審查，請稍候……",
            font=("TkDefaultFont", 12),
            fg="#616161",
        ).pack()

    def show_spy_waiting(self) -> None:
        """Display waiting view for the Spy during REVIEW phase."""
        self.stop_timer()
        self._current_drawing_index = None
        self._civilian_frame.pack_forget()
        self._waiting_frame.pack(fill="both", expand=True)

    def show_drawing(self, payload: dict[str, Any], *, local_role: str = "civilian") -> None:
        """Display one anonymous drawing for review.

        Expected Core -> UI payload (REVIEW_DRAWING):
        {
            "drawing_index": int,           # Anonymous order index (#1, #2, ...)
            "total_drawings": int,          # Optional total count for progress display
            "drawing": DrawingPayload,      # Also accepts "drawing_data" or "image"
            "time_limit": int,              # Default 5 seconds
            "remaining_reports": int,       # Quota tracked by Core (1 for 4-5p, 2 for 6-7p)
            "can_report": bool,             # Optional, e.g. False if own drawing
        }
        """
        if local_role == "spy" or payload.get("role") == "spy":
            self.show_spy_waiting()
            return

        self.stop_timer()
        self._waiting_frame.pack_forget()

        drawing_index = int(payload.get("drawing_index", 1))
        total_drawings = payload.get("total_drawings")
        time_limit = max(0, int(payload.get("time_limit", 5)))
        self._remaining_reports = max(0, int(payload.get("remaining_reports", 1)))
        self._can_report_current = bool(payload.get("can_report", True))
        self._current_drawing_index = drawing_index
        self._reported_current = False

        # Accept multiple payload key conventions seamlessly
        drawing_payload = (
            payload.get("drawing") or payload.get("drawing_data") or payload.get("image")
        )

        if total_drawings is not None:
            title = f"畫作審查 — 畫作 #{drawing_index}（{drawing_index} / {int(total_drawings)}）"
        else:
            title = f"畫作審查 — 畫作 #{drawing_index}"

        self._title_label.configure(text=title)
        self.drawing_preview.set_drawing(drawing_payload)
        self._update_quota_and_button()

        if not self._can_report_current:
            self._status_label.configure(text="此張畫作無法檢舉（例如自己的畫作）", fg="#757575")
        elif self._remaining_reports <= 0:
            self._status_label.configure(text="本回合檢舉次數已用完，等待其他玩家……", fg="#757575")
        else:
            self._status_label.configure(text="目前判定：沒違規（預設）", fg="#616161")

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
        self._report_button.configure(state="normal" if can_click else "disabled")

    def _start_countdown(self, seconds: int) -> None:
        self._remaining_seconds = seconds
        self._update_timer_label()
        if seconds > 0:
            self._timer_id = self.after(1000, self._tick)

    def _tick(self) -> None:
        self._timer_id = None
        self._remaining_seconds = max(0, self._remaining_seconds - 1)
        self._update_timer_label()
        if self._remaining_seconds <= 0:
            self._report_button.configure(state="disabled")
            if not self._reported_current:
                self._status_label.configure(
                    text="時間到（視為沒違規），等待下一張……", fg="#2E7D32"
                )
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_label(self) -> None:
        self._timer_label.configure(text=f"剩餘時間：{self._remaining_seconds}s")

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
        self._status_label.configure(text="已檢舉此畫作違規，等待下一張……", fg="#D32F2F")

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
