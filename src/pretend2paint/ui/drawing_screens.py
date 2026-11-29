"""Member B screens: Drawing (DRAWING) and Spy Drawing (SPY_ACTION)."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.canvas_widget import DrawingCanvas, DrawingPreview


class DrawingScreen(tk.Frame):
    """Screen 4 (DRAWING): Civilians draw the answer; Spy waits."""

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
        *,
        auto_submit_on_timeout: bool = True,
    ) -> None:
        super().__init__(master, padx=16, pady=12)
        self._net_queue = net_queue
        self._auto_submit_on_timeout = auto_submit_on_timeout

        self._timer_id: str | None = None
        self._remaining_seconds: int = 0
        self._submitted: bool = False
        self._role: str = "civilian"

        self._build_civilian_view()
        self._build_spy_waiting_view()

    def _build_civilian_view(self) -> None:
        self._civilian_frame = tk.Frame(self)

        header = tk.Frame(self._civilian_frame)
        header.pack(fill="x", pady=(0, 8))

        self._answer_label = tk.Label(
            header,
            text="題目：—",
            font=("TkDefaultFont", 15, "bold"),
        )
        self._answer_label.pack(side="left")

        self._timer_label = tk.Label(
            header,
            text="剩餘時間：--s",
            font=("TkDefaultFont", 13, "bold"),
            fg="#D32F2F",
        )
        self._timer_label.pack(side="right")

        self.drawing_canvas = DrawingCanvas(self._civilian_frame)
        self.drawing_canvas.pack(pady=(0, 10))

        action_bar = tk.Frame(self._civilian_frame)
        action_bar.pack(fill="x")

        self._status_label = tk.Label(action_bar, text="請開始作畫（禁止在畫中寫字）", fg="#424242")
        self._status_label.pack(side="left")

        self._submit_button = tk.Button(
            action_bar,
            text="送出畫作",
            font=("TkDefaultFont", 11, "bold"),
            bg="#1E88E5",
            fg="#FFFFFF",
            padx=16,
            pady=6,
            command=self.submit_drawing,
        )
        self._submit_button.pack(side="right")

    def _build_spy_waiting_view(self) -> None:
        self._waiting_frame = tk.Frame(self, pady=60)

        tk.Label(
            self._waiting_frame,
            text="身分：間諜",
            font=("TkDefaultFont", 16, "bold"),
            fg="#8E24AA",
        ).pack(pady=(0, 10))

        self._spy_hint_label = tk.Label(
            self._waiting_frame,
            text="提示：—",
            font=("TkDefaultFont", 14),
        )
        self._spy_hint_label.pack(pady=(0, 16))

        tk.Label(
            self._waiting_frame,
            text="一般玩家正在畫圖，請等待系統分配參考畫作……",
            font=("TkDefaultFont", 12),
            fg="#616161",
        ).pack()

    def start_phase(self, payload: dict[str, Any], *, local_role: str | None = None) -> None:
        """Handle Core -> UI DRAWING_START event.

        Civilian payload: {"answer": str, "time_limit": int}
        Spy payload:      {"hint": str, "waiting": True}
        """
        self.stop_timer()
        self._submitted = False

        is_spy = (
            payload.get("waiting") is True or local_role == "spy" or payload.get("role") == "spy"
        )
        self._role = "spy" if is_spy else "civilian"

        self._civilian_frame.pack_forget()
        self._waiting_frame.pack_forget()

        if self._role == "spy":
            # Secrecy rule (ADR 0005): Spy screen NEVER displays answer.
            hint = str(payload.get("hint", ""))
            self._spy_hint_label.configure(text=f"提示：{hint}" if hint else "請依稍後的提示作畫")
            self._waiting_frame.pack(fill="both", expand=True)
            return

        answer = str(payload.get("answer", ""))
        time_limit = max(0, int(payload.get("time_limit", 60)))

        self._answer_label.configure(text=f"題目：{answer}")
        self._status_label.configure(text="請開始作畫（禁止在畫中寫字）", fg="#424242")
        self._submit_button.configure(state="normal", text="送出畫作")
        self.drawing_canvas.reset()
        self._civilian_frame.pack(fill="both", expand=True)

        self._start_countdown(time_limit)

    def _start_countdown(self, seconds: int) -> None:
        self._remaining_seconds = seconds
        self._update_timer_label()
        if seconds > 0:
            self._timer_id = self.after(1000, self._tick)

    def _tick(self) -> None:
        self._timer_id = None
        if self._submitted:
            return
        self._remaining_seconds = max(0, self._remaining_seconds - 1)
        self._update_timer_label()
        if self._remaining_seconds <= 0:
            if self._auto_submit_on_timeout:
                self.submit_drawing(timed_out=True)
            else:
                self.drawing_canvas.lock()
                self._submit_button.configure(state="disabled")
                self._status_label.configure(text="作畫時間結束", fg="#D32F2F")
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_label(self) -> None:
        self._timer_label.configure(text=f"剩餘時間：{self._remaining_seconds}s")

    def submit_drawing(self, *, timed_out: bool = False) -> None:
        """Lock canvas and send SUBMIT_DRAWING event to net_queue."""
        if self._submitted or self._role != "civilian":
            return
        self._submitted = True
        self.stop_timer()
        self.drawing_canvas.lock()
        self._submit_button.configure(state="disabled", text="已送出")

        drawing_data = self.drawing_canvas.export_drawing()
        self._net_queue.put(
            {
                "event": "SUBMIT_DRAWING",
                "payload": {"drawing_data": drawing_data},
            }
        )

        msg = "時間到，已自動送出，等待其他玩家……" if timed_out else "已送出，等待其他玩家……"
        self._status_label.configure(text=msg, fg="#2E7D32")

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()


class SpyDrawingScreen(tk.Frame):
    """Screen 6 (SPY_ACTION): Spy views system-picked reference drawing and draws; Civilians wait."""

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
        *,
        auto_submit_on_timeout: bool = True,
    ) -> None:
        super().__init__(master, padx=16, pady=12)
        self._net_queue = net_queue
        self._auto_submit_on_timeout = auto_submit_on_timeout

        self._timer_id: str | None = None
        self._remaining_seconds: int = 0
        self._submitted: bool = False
        self._is_spy_active: bool = False

        self._build_spy_view()
        self._build_civilian_waiting_view()

    def _build_spy_view(self) -> None:
        self._spy_frame = tk.Frame(self)

        header = tk.Frame(self._spy_frame)
        header.pack(fill="x", pady=(0, 8))

        self._hint_label = tk.Label(
            header,
            text="提示：—",
            font=("TkDefaultFont", 15, "bold"),
            fg="#8E24AA",
        )
        self._hint_label.pack(side="left")

        self._timer_label = tk.Label(
            header,
            text="剩餘時間：--s",
            font=("TkDefaultFont", 13, "bold"),
            fg="#D32F2F",
        )
        self._timer_label.pack(side="right")

        workspace = tk.Frame(self._spy_frame)
        workspace.pack(fill="both", expand=True, pady=(0, 10))

        # Left: read-only reference drawing (no author, no answer)
        self.reference_preview = DrawingPreview(
            workspace,
            title="系統分配的參考畫作（唯讀）",
        )
        self.reference_preview.pack(side="left", padx=(0, 16), anchor="n")

        # Right: Spy's drawing canvas
        draw_container = tk.Frame(workspace)
        draw_container.pack(side="left", anchor="n")
        tk.Label(
            draw_container,
            text="你的畫布",
            font=("TkDefaultFont", 11, "bold"),
        ).pack(pady=(0, 4))
        self.drawing_canvas = DrawingCanvas(draw_container)
        self.drawing_canvas.pack()

        action_bar = tk.Frame(self._spy_frame)
        action_bar.pack(fill="x")

        self._status_label = tk.Label(
            action_bar,
            text="請參考左側畫作與提示完成你的畫作（禁止寫字）",
            fg="#424242",
        )
        self._status_label.pack(side="left")

        self._submit_button = tk.Button(
            action_bar,
            text="送出畫作",
            font=("TkDefaultFont", 11, "bold"),
            bg="#8E24AA",
            fg="#FFFFFF",
            padx=16,
            pady=6,
            command=self.submit_drawing,
        )
        self._submit_button.pack(side="right")

    def _build_civilian_waiting_view(self) -> None:
        self._waiting_frame = tk.Frame(self, pady=60)

        tk.Label(
            self._waiting_frame,
            text="間諜行動階段",
            font=("TkDefaultFont", 16, "bold"),
        ).pack(pady=(0, 12))

        tk.Label(
            self._waiting_frame,
            text="間諜正在觀看系統隨機抽選的參考畫作並作畫，請稍候……",
            font=("TkDefaultFont", 12),
            fg="#616161",
        ).pack()

    def start_spy_drawing(self, payload: dict[str, Any]) -> None:
        """Handle Core -> UI SPY_REFERENCE_RECEIVED event for the Spy.

        Expected payload:
        {
            "hint": str,
            "reference_id": str,
            "reference_drawing": DrawingPayload,
            "time_limit": int,
        }
        """
        self.stop_timer()
        self._submitted = False
        self._is_spy_active = True

        self._waiting_frame.pack_forget()

        hint = str(payload.get("hint", ""))
        time_limit = max(0, int(payload.get("time_limit", 60)))
        reference_drawing = payload.get("reference_drawing")

        self._hint_label.configure(text=f"提示：{hint}")
        self.reference_preview.set_drawing(reference_drawing)
        self.drawing_canvas.reset()
        self._submit_button.configure(state="normal", text="送出畫作")
        self._status_label.configure(
            text="請參考左側畫作與提示完成你的畫作（禁止寫字）",
            fg="#424242",
        )

        self._spy_frame.pack(fill="both", expand=True)
        self._start_countdown(time_limit)

    def show_waiting(self) -> None:
        """Display waiting view for Civilians during SPY_ACTION."""
        self.stop_timer()
        self._is_spy_active = False
        self._spy_frame.pack_forget()
        self._waiting_frame.pack(fill="both", expand=True)

    def _start_countdown(self, seconds: int) -> None:
        self._remaining_seconds = seconds
        self._update_timer_label()
        if seconds > 0:
            self._timer_id = self.after(1000, self._tick)

    def _tick(self) -> None:
        self._timer_id = None
        if self._submitted:
            return
        self._remaining_seconds = max(0, self._remaining_seconds - 1)
        self._update_timer_label()
        if self._remaining_seconds <= 0:
            if self._auto_submit_on_timeout:
                self.submit_drawing(timed_out=True)
            else:
                self.drawing_canvas.lock()
                self._submit_button.configure(state="disabled")
                self._status_label.configure(text="作畫時間結束", fg="#D32F2F")
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_label(self) -> None:
        self._timer_label.configure(text=f"剩餘時間：{self._remaining_seconds}s")

    def submit_drawing(self, *, timed_out: bool = False) -> None:
        """Lock canvas and send Spy's SUBMIT_DRAWING event to net_queue."""
        if self._submitted or not self._is_spy_active:
            return
        self._submitted = True
        self.stop_timer()
        self.drawing_canvas.lock()
        self._submit_button.configure(state="disabled", text="已送出")

        drawing_data = self.drawing_canvas.export_drawing()
        self._net_queue.put(
            {
                "event": "SUBMIT_DRAWING",
                "payload": {"drawing_data": drawing_data},
            }
        )

        msg = (
            "時間到，已自動送出，準備進入審查階段……" if timed_out else "已送出，準備進入審查階段……"
        )
        self._status_label.configure(text=msg, fg="#2E7D32")

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()
