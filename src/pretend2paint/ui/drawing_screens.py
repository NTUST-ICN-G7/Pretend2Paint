"""Drawing screens: Civilian DrawingScreen (DRAWING) and SpyDrawingScreen (SPY_ACTION)."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.core.flow import PlayerView
from pretend2paint.ui.canvas_widget import (
    THEME,
    CountdownBar,
    DrawingCanvas,
    DrawingPreview,
    FlatButton,
    bind_hover,
    make_card,
    ui_font,
)
from pretend2paint.ui.theme import PillButton, rounded_rect

CANVAS_W, CANVAS_H = 576, 432
"""畫布大小；送出時會一起附上寬高，換算成 0～1 座標，改大小不影響別人看到的畫。"""
SIDE_W = 210
HEADER_H = 60


def _build_header(
    parent: tk.Misc, title: str, color: str, soft: str, text: str
) -> tuple[tk.Frame, tk.Label, CountdownBar]:
    """圓角色塊標題列（左：標題；右：倒數膠囊），下面一條倒數進度條。"""
    bar = tk.Canvas(parent, height=HEADER_H, bg=THEME["bg"], highlightthickness=0, bd=0)
    bar.pack(fill="x")
    title_label = tk.Label(bar, text=title, font=ui_font(19, "bold"), bg=color, fg="#FFFFFF")
    pill = tk.Frame(bar, bg=soft, padx=14, pady=4)
    timer = tk.Label(pill, text="⏱ 60", font=ui_font(16, "bold"), bg=soft, fg=text)
    timer.pack()
    title_item = bar.create_window(22, HEADER_H / 2, window=title_label, anchor="w")
    pill_item = bar.create_window(0, HEADER_H / 2, window=pill, anchor="e")

    def draw(_event: object = None) -> None:
        bar.delete("shape")
        w = bar.winfo_width()
        rounded_rect(bar, 0, 0, w, HEADER_H, 20, fill=color, outline="", tags="shape")
        bar.tag_lower("shape")
        bar.coords(title_item, 22, HEADER_H / 2)
        bar.coords(pill_item, w - 16, HEADER_H / 2)

    bar.bind("<Configure>", draw)
    progress = CountdownBar(parent, accent_color=color, height=8)
    progress.pack(fill="x", pady=(8, 0))
    return pill, timer, progress


class _DrawingSubmissionScreen(tk.Frame):
    _net_queue: queue.Queue[dict[str, Any]]
    _active_frame: tk.Frame
    _waiting_frame: tk.Frame
    _submit_btn: PillButton
    drawing_canvas: DrawingCanvas
    _submit_text: str
    _submit_color: str
    _accepted_title: str
    _accepted_message: str
    _authoritative: bool

    def _reset_submission(self, seconds: int) -> None:
        self._queued = False
        self._deadline_sent = False
        self._drawing_open = seconds > 0
        self._pending: int | None = None
        self._result: tuple[int, bool] | None = None
        self._accepted = False
        self._render_submission()

    def update_submission(self, view: PlayerView, *, drawing_open: bool) -> None:
        """Render the receipt state for the current drawing screen."""
        if (view.drawing_pending, view.drawing_result) != (self._pending, self._result):
            self._queued = False
        self._pending = view.drawing_pending
        self._result = view.drawing_result
        if self._result is not None:
            self._accepted = self._result[1]
        elif self._pending is None and view.my_submitted:
            self._queued = False  # Solo supplies acceptance directly in its PlayerView.
            self._accepted = True
        else:
            self._accepted = False
        self._drawing_open = drawing_open and not self._deadline_sent
        self._render_submission()

    def _render_submission(self) -> None:
        pending = self._queued or self._pending is not None
        accepted = self._accepted and not pending
        enabled = self._drawing_open and not (pending or accepted)
        self.drawing_canvas.set_enabled(enabled)
        if accepted:
            self.show_waiting(title=self._accepted_title, message=self._accepted_message)
            return
        self._waiting_frame.pack_forget()
        self._active_frame.pack(fill="both", expand=True)
        text = self._submit_text if self._drawing_open else "時間到，等待切換……"
        if pending:
            text = "送出中，等待房主確認……"
        elif self._result is not None:
            text = "畫作提交被拒絕，重試" if enabled else "畫作提交被拒絕"
        self._submit_btn.configure(state="normal" if enabled else "disabled", text=text)

    def submit_drawing(self) -> None:
        """Queue a manual submission during the drawing period."""
        if self._drawing_open:
            self._submit()
            self._render_submission()

    def submit_at_deadline(self) -> None:
        """Lock editing and allow one automatic submission at the deadline."""
        if self._deadline_sent:
            return
        self._deadline_sent = True
        self._drawing_open = False
        self._submit()
        self._render_submission()

    def _submit(self) -> None:
        if self._queued or self._pending is not None or self._accepted:
            return
        drawing_data = self.drawing_canvas.export_drawing_data()
        self._net_queue.put({"event": "SUBMIT_DRAWING", "payload": {"drawing_data": drawing_data}})
        if self._authoritative:
            self._queued = True
        else:
            self._accepted = True  # Standalone widget demo echoes the queue only.


class DrawingScreen(_DrawingSubmissionScreen):
    """Civilian drawing phase screen (DRAWING)."""

    _submit_text = "✔  完成！"
    _submit_color = "secondary"
    _accepted_title = "畫作已送出！"
    _accepted_message = "正在等待其他玩家完成作畫，請稍候……"

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
        *,
        authoritative: bool = False,
    ) -> None:
        super().__init__(master, bg=THEME["bg"], padx=16, pady=14)
        self._net_queue = net_queue

        self._timer_id: str | None = None
        self._total_seconds: int = 60
        self._remaining_seconds: int = 0
        self._authoritative = authoritative

        self._build_active_view()
        self._build_waiting_view()

    def _build_active_view(self) -> None:
        self._active_frame = tk.Frame(self, bg=THEME["bg"])
        self._timer_pill, self._timer_label, self._progress_bar = _build_header(
            self._active_frame,
            "🎨  畫圖時間！",
            THEME["primary"],
            THEME["primary_soft"],
            THEME["primary_text"],
        )

        self.drawing_canvas = DrawingCanvas(
            self._active_frame,
            width=CANVAS_W,
            height=CANVAS_H,
            accent_color=THEME["primary"],
            on_change=self._on_stroke_change,
        )
        self.drawing_canvas.pack(anchor="n", pady=(10, 0))

        prompt = make_card(self.drawing_canvas.side_top, padx=14, pady=12)
        prompt.pack(fill="x")
        tk.Label(
            prompt,
            text="你的題目",
            font=ui_font(10, "bold"),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
        ).pack(anchor="w")
        self._prompt_label = tk.Label(
            prompt,
            text="—",
            font=ui_font(22, "bold"),
            bg=THEME["surface"],
            fg=THEME["primary_text"],
            wraplength=SIDE_W - 30,
            justify="left",
        )
        self._prompt_label.pack(anchor="w", pady=(2, 6))
        tk.Label(
            prompt,
            text="🚫 不能寫字或畫文字提示",
            font=ui_font(9),
            bg=THEME["surface"],
            fg=THEME["text_muted"],
        ).pack(anchor="w")

        side = self.drawing_canvas.side
        self._stroke_status_label = tk.Label(
            side,
            text="",
            font=ui_font(9),
            bg=THEME["bg"],
            fg=THEME["text_muted"],
            wraplength=SIDE_W,
            justify="left",
        )
        self._stroke_status_label.pack(anchor="w", pady=(12, 6))
        self._submit_btn = PillButton(
            side, self._submit_text, self.submit_drawing, variant="secondary", width=SIDE_W
        )
        self._submit_btn.pack()

    def _build_waiting_view(self) -> None:
        self._waiting_frame = tk.Frame(self, bg=THEME["bg"])

        card = make_card(self._waiting_frame, padx=40, pady=44)
        card.pack(expand=True, pady=40)

        badge = tk.Label(
            card,
            text="✅",
            font=ui_font(28),
            bg=THEME["success_soft"],
            fg=THEME["success"],
            padx=18,
            pady=8,
        )
        badge.pack(pady=(0, 14))

        self._waiting_title = tk.Label(
            card,
            text="畫作已送出！",
            font=ui_font(17, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
        )
        self._waiting_title.pack(pady=(0, 8))

        self._waiting_desc = tk.Label(
            card,
            text="正在等待其他玩家完成作畫，請稍候……",
            font=ui_font(11),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            justify="center",
        )
        self._waiting_desc.pack(pady=(0, 14))

        self._waiting_timer_label = tk.Label(
            card,
            text="",
            font=ui_font(10, "bold"),
            bg=THEME["surface_alt"],
            fg=THEME["text_secondary"],
            padx=12,
            pady=4,
        )
        self._waiting_timer_label.pack()

    def _on_stroke_change(self, count: int) -> None:
        if count == 0:
            self._stroke_status_label.configure(
                text="在畫布上拖曳滑鼠開始畫",
                fg=THEME["text_muted"],
            )
        else:
            self._stroke_status_label.configure(
                text=f"目前筆畫數：{count} 筆",
                fg=THEME["text_secondary"],
            )

    def start(self, payload: dict[str, Any]) -> None:
        """Start Civilian drawing round with hint and countdown."""
        self.stop_timer()

        hint = str(payload.get("hint") or payload.get("topic") or "（未提供題目）")
        time_limit = max(0, int(payload.get("time_limit", 60)))

        self._prompt_label.configure(text=hint)
        self.drawing_canvas.reset_for_new_round()
        self._on_stroke_change(0)

        self._start_countdown(time_limit)
        self._reset_submission(time_limit)

    def show_waiting(
        self,
        title: str = "畫作已送出！",
        message: str = "正在等待其他玩家完成作畫，請稍候……",
    ) -> None:
        """Switch to waiting card (e.g., after submission or for Spy during DRAWING)."""
        self._active_frame.pack_forget()
        self._waiting_title.configure(text=title)
        self._waiting_desc.configure(text=message)
        self._update_waiting_timer_text()
        self._waiting_frame.pack(fill="both", expand=True)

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
            self._drawing_open = False
            self._render_submission()
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_ui(self) -> None:
        sec = self._remaining_seconds
        self._timer_label.configure(text=f"⏱ {sec}")
        self._progress_bar.set_progress(sec, self._total_seconds)
        self._update_waiting_timer_text()

        if sec <= 10:
            pill_bg, pill_fg = THEME["danger_soft"], THEME["danger_text"]
        elif sec <= 20:
            pill_bg, pill_fg = THEME["warning_soft"], THEME["warning_text"]
        else:
            pill_bg, pill_fg = THEME["primary_soft"], THEME["primary_text"]
        self._timer_pill.configure(bg=pill_bg)
        self._timer_label.configure(bg=pill_bg, fg=pill_fg)

    def _update_waiting_timer_text(self) -> None:
        if self._remaining_seconds > 0:
            self._waiting_timer_label.configure(text=f"本階段剩餘時間：{self._remaining_seconds}s")
        else:
            self._waiting_timer_label.configure(text="等待房主進入下一階段……")

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()


class SpyDrawingScreen(_DrawingSubmissionScreen):
    """Spy drawing phase screen (SPY_ACTION) with read-only Civilian references.

    Strict secrecy rule: never renders any hint/topic/answer text.
    """

    _submit_text = "✔  送出偽裝"
    _submit_color = "accent"
    _accepted_title = "偽裝畫作已送出！"
    _accepted_message = "正在等待進入下一階段，請保持鎮定……"

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
        *,
        authoritative: bool = False,
    ) -> None:
        super().__init__(master, bg=THEME["bg"], padx=16, pady=14)
        self._net_queue = net_queue

        self._timer_id: str | None = None
        self._total_seconds: int = 60
        self._remaining_seconds: int = 0
        self._authoritative = authoritative
        self._reference_drawings: list[Any] = []
        self._ref_index: int = 0

        self._build_active_view()
        self._build_waiting_view()

    def _build_active_view(self) -> None:
        self._active_frame = tk.Frame(self, bg=THEME["bg"])
        self._timer_pill, self._timer_label, self._progress_bar = _build_header(
            self._active_frame,
            "🕵️  間諜作畫：看參考圖，混進去！",
            THEME["spy"],
            THEME["spy_soft"],
            THEME["spy_text"],
        )

        self.drawing_canvas = DrawingCanvas(
            self._active_frame,
            width=CANVAS_W,
            height=CANVAS_H,
            accent_color=THEME["spy"],
            on_change=self._on_stroke_change,
        )
        self.drawing_canvas.pack(anchor="n", pady=(10, 0))

        ref_card = make_card(self.drawing_canvas.side_top, padx=10, pady=10)
        ref_card.pack(fill="x")
        ref_head = tk.Frame(ref_card, bg=THEME["surface"])
        ref_head.pack(fill="x", pady=(0, 6))
        tk.Label(
            ref_head,
            text="👀 參考畫作",
            font=ui_font(10, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
        ).pack(side="left")
        self._ref_badge = tk.Label(
            ref_head,
            text="0 / 0",
            font=ui_font(9, "bold"),
            bg=THEME["spy_soft"],
            fg=THEME["spy_text"],
            padx=8,
            pady=2,
        )
        self._ref_badge.pack(side="right")

        preview_w = 168
        self.reference_preview = DrawingPreview(
            ref_card, width=preview_w, height=preview_w * 3 // 4
        )
        self.reference_preview.pack(anchor="center")

        nav_bar = tk.Frame(ref_card, bg=THEME["surface"])
        nav_bar.pack(fill="x", pady=(6, 0))
        self._prev_btn = self._nav_button(nav_bar, "◀", self.prev_reference)
        self._prev_btn.pack(side="left")
        self._next_btn = self._nav_button(nav_bar, "▶", self.next_reference)
        self._next_btn.pack(side="right")

        side = self.drawing_canvas.side
        self._stroke_label = tk.Label(
            side,
            text="尚未下筆",
            font=ui_font(9),
            bg=THEME["bg"],
            fg=THEME["text_muted"],
        )
        self._stroke_label.pack(anchor="w", pady=(12, 6))
        self._submit_btn = PillButton(
            side, self._submit_text, self.submit_drawing, variant="accent", width=SIDE_W
        )
        self._submit_btn.pack()

    @staticmethod
    def _nav_button(master: tk.Misc, text: str, command: Any) -> FlatButton:
        button = FlatButton(
            master,
            text=text,
            command=command,
            font=ui_font(10, "bold"),
            bg=THEME["surface_alt"],
            fg=THEME["text"],
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=14,
            pady=3,
            disabled_bg=THEME["surface"],
        )
        bind_hover(button, THEME["surface_alt"], THEME["border_light"])
        return button

    def _build_waiting_view(self) -> None:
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

        self._waiting_title = tk.Label(
            card,
            text="等待間諜行動……",
            font=ui_font(17, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
        )
        self._waiting_title.pack(pady=(0, 8))

        self._waiting_desc = tk.Label(
            card,
            text="間諜正在觀察畫作並完成偽裝，請稍候……",
            font=ui_font(11),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            justify="center",
        )
        self._waiting_desc.pack()

    def _on_stroke_change(self, count: int) -> None:
        self._stroke_label.configure(text="尚未下筆" if count == 0 else f"目前筆畫數：{count} 筆")

    def start(self, payload: dict[str, Any]) -> None:
        """Start Spy drawing phase with reference drawings (never displays answer/hint)."""
        self.stop_timer()

        raw_refs = payload.get("drawings") or payload.get("reference_drawings") or []
        self._reference_drawings = list(raw_refs) if isinstance(raw_refs, list) else []
        self._ref_index = 0
        self._refresh_reference_view()

        self.drawing_canvas.reset_for_new_round()
        self._on_stroke_change(0)
        time_limit = max(0, int(payload.get("time_limit", 60)))
        self._start_countdown(time_limit)
        self._reset_submission(time_limit)

    def show_waiting(
        self,
        title: str = "等待間諜完成作畫",
        message: str = "間諜正在觀察平民畫作並完成偽裝畫作，請稍候……",
    ) -> None:
        self._active_frame.pack_forget()
        self._waiting_title.configure(text=title)
        self._waiting_desc.configure(text=message)
        self._waiting_frame.pack(fill="both", expand=True)

    def _refresh_reference_view(self) -> None:
        total = len(self._reference_drawings)
        if total == 0:
            self._ref_badge.configure(text="尚無參考圖")
            self.reference_preview.clear("目前尚未收到平民畫作")
            self._prev_btn.configure(state="disabled")
            self._next_btn.configure(state="disabled")
            return

        self._ref_index = max(0, min(total - 1, self._ref_index))
        self._ref_badge.configure(text=f"畫作 {self._ref_index + 1} / {total}")
        self.reference_preview.set_drawing(self._reference_drawings[self._ref_index])
        self._prev_btn.configure(state="normal" if self._ref_index > 0 else "disabled")
        self._next_btn.configure(state="normal" if self._ref_index < total - 1 else "disabled")

    def prev_reference(self) -> None:
        if self._ref_index > 0:
            self._ref_index -= 1
            self._refresh_reference_view()

    def next_reference(self) -> None:
        if self._ref_index < len(self._reference_drawings) - 1:
            self._ref_index += 1
            self._refresh_reference_view()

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
            self._drawing_open = False
            self._render_submission()
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_ui(self) -> None:
        sec = self._remaining_seconds
        self._timer_label.configure(text=f"⏱ {sec}")
        self._progress_bar.set_progress(sec, self._total_seconds)

        if sec <= 10:
            pill_bg, pill_fg = THEME["danger_soft"], THEME["danger_text"]
        elif sec <= 20:
            pill_bg, pill_fg = THEME["warning_soft"], THEME["warning_text"]
        else:
            pill_bg, pill_fg = THEME["spy_soft"], THEME["spy_text"]
        self._timer_pill.configure(bg=pill_bg)
        self._timer_label.configure(bg=pill_bg, fg=pill_fg)

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()
