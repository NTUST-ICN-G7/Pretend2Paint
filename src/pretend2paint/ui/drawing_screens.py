"""Drawing screens: Civilian DrawingScreen (DRAWING) and SpyDrawingScreen (SPY_ACTION)."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.canvas_widget import (
    THEME,
    CountdownBar,
    DrawingCanvas,
    DrawingPreview,
    bind_hover,
    make_card,
    ui_font,
)


class DrawingScreen(tk.Frame):
    """Civilian drawing phase screen (DRAWING)."""

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
    ) -> None:
        super().__init__(master, bg=THEME["bg"], padx=20, pady=14)
        self._net_queue = net_queue

        self._timer_id: str | None = None
        self._total_seconds: int = 60
        self._remaining_seconds: int = 0
        self._submitted: bool = False

        self._build_active_view()
        self._build_waiting_view()

    def _build_active_view(self) -> None:
        self._active_frame = tk.Frame(self, bg=THEME["bg"])

        # Top header card
        header_card = make_card(self._active_frame, padx=16, pady=12)
        header_card.pack(fill="x", pady=(0, 12))

        top_row = tk.Frame(header_card, bg=THEME["surface"])
        top_row.pack(fill="x")

        # Prompt pill badge
        prompt_pill = tk.Frame(top_row, bg=THEME["primary_soft"], padx=12, pady=5)
        prompt_pill.pack(side="left")

        self._prompt_label = tk.Label(
            prompt_pill,
            text="🎨 題目：—",
            font=ui_font(14, "bold"),
            bg=THEME["primary_soft"],
            fg=THEME["primary_text"],
        )
        self._prompt_label.pack()

        # Timer pill badge
        self._timer_pill = tk.Frame(top_row, bg=THEME["danger_soft"], padx=12, pady=5)
        self._timer_pill.pack(side="right")

        self._timer_label = tk.Label(
            self._timer_pill,
            text="⏱ 60s",
            font=ui_font(12, "bold"),
            bg=THEME["danger_soft"],
            fg=THEME["danger_text"],
        )
        self._timer_label.pack()

        # Visual countdown bar
        self._progress_bar = CountdownBar(header_card, accent_color=THEME["primary"], height=7)
        self._progress_bar.pack(fill="x", pady=(10, 6))

        # Subtle rule reminder strip
        tk.Label(
            header_card,
            text="🚫 請依題目自由發揮，禁止在畫布中直接寫字或標記文字提示。",
            font=ui_font(9),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            anchor="w",
        ).pack(fill="x")

        # Main studio card
        studio_card = make_card(self._active_frame, padx=16, pady=14)
        studio_card.pack(fill="both", expand=True)

        self.drawing_canvas = DrawingCanvas(
            studio_card,
            accent_color=THEME["primary"],
            on_change=self._on_stroke_change,
        )
        self.drawing_canvas.pack(anchor="center")

        # Bottom action footer
        footer = tk.Frame(studio_card, bg=THEME["surface"])
        footer.pack(fill="x", pady=(12, 0))

        self._stroke_status_label = tk.Label(
            footer,
            text="尚未下筆，在畫布上拖曳滑鼠即可開始繪圖",
            font=ui_font(9),
            bg=THEME["surface"],
            fg=THEME["text_muted"],
        )
        self._stroke_status_label.pack(side="left")

        self._submit_btn = tk.Button(
            footer,
            text="送出畫作  ➔",
            font=ui_font(11, "bold"),
            bg=THEME["primary"],
            fg="#FFFFFF",
            activebackground=THEME["primary_hover"],
            activeforeground="#FFFFFF",
            disabledforeground=THEME["disabled_fg"],
            relief="flat",
            bd=0,
            padx=22,
            pady=9,
            cursor="hand2",
            command=self.submit_drawing,
        )
        self._submit_btn.pack(side="right")
        bind_hover(self._submit_btn, THEME["primary"], THEME["primary_hover"])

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
                text="尚未下筆，在畫布上拖曳滑鼠即可開始繪圖",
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
        self._submitted = False

        hint = str(payload.get("hint") or payload.get("topic") or "（未提供題目）")
        time_limit = max(0, int(payload.get("time_limit", 60)))

        self._prompt_label.configure(text=f"🎨 題目：{hint}")
        self.drawing_canvas.reset_for_new_round()
        self._on_stroke_change(0)

        self._submit_btn.configure(
            state="normal",
            bg=THEME["primary"],
            text="送出畫作  ➔",
        )

        self._waiting_frame.pack_forget()
        self._active_frame.pack(fill="both", expand=True)
        self._start_countdown(time_limit)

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
            if not self._submitted:
                self.drawing_canvas.set_enabled(False)
                self._submit_btn.configure(
                    state="disabled",
                    bg=THEME["disabled_bg"],
                    text="時間到，等待切換……",
                )
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_ui(self) -> None:
        sec = self._remaining_seconds
        self._timer_label.configure(text=f"⏱ {sec}s")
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

    def submit_drawing(self) -> None:
        """Export base64 PNG drawing and send SUBMIT_DRAWING to Core via queue."""
        if self._submitted:
            return
        self._submitted = True
        self.drawing_canvas.set_enabled(False)
        self._submit_btn.configure(state="disabled", bg=THEME["disabled_bg"])

        drawing_data = self.drawing_canvas.export_drawing_data()
        self._net_queue.put(
            {
                "event": "SUBMIT_DRAWING",
                "payload": {"drawing_data": drawing_data},
            }
        )
        self.show_waiting()

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()


class SpyDrawingScreen(tk.Frame):
    """Spy drawing phase screen (SPY_ACTION) with read-only Civilian references.

    Strict secrecy rule: never renders any hint/topic/answer text.
    """

    def __init__(
        self,
        master: tk.Misc,
        net_queue: queue.Queue[dict[str, Any]],
    ) -> None:
        super().__init__(master, bg=THEME["bg"], padx=18, pady=14)
        self._net_queue = net_queue

        self._timer_id: str | None = None
        self._total_seconds: int = 60
        self._remaining_seconds: int = 0
        self._submitted: bool = False
        self._reference_drawings: list[Any] = []
        self._ref_index: int = 0

        self._build_active_view()
        self._build_waiting_view()

    def _build_active_view(self) -> None:
        self._active_frame = tk.Frame(self, bg=THEME["bg"])

        # Top header card (Spy violet theme)
        header_card = make_card(self._active_frame, padx=16, pady=12)
        header_card.pack(fill="x", pady=(0, 12))

        top_row = tk.Frame(header_card, bg=THEME["surface"])
        top_row.pack(fill="x")

        spy_pill = tk.Frame(top_row, bg=THEME["spy_soft"], padx=12, pady=5)
        spy_pill.pack(side="left")

        tk.Label(
            spy_pill,
            text="🕵️ 間諜作畫階段 — 觀察並偽裝",
            font=ui_font(13, "bold"),
            bg=THEME["spy_soft"],
            fg=THEME["spy_text"],
        ).pack()

        self._timer_pill = tk.Frame(top_row, bg=THEME["spy_soft"], padx=12, pady=5)
        self._timer_pill.pack(side="right")

        self._timer_label = tk.Label(
            self._timer_pill,
            text="⏱ 60s",
            font=ui_font(12, "bold"),
            bg=THEME["spy_soft"],
            fg=THEME["spy_text"],
        )
        self._timer_label.pack()

        self._progress_bar = CountdownBar(header_card, accent_color=THEME["spy"], height=7)
        self._progress_bar.pack(fill="x", pady=(10, 6))

        tk.Label(
            header_card,
            text="觀察左側平民畫作推測題目，並在右側畫出最能混入其中的偽裝畫作（同樣禁止寫字）。",
            font=ui_font(9),
            bg=THEME["surface"],
            fg=THEME["text_secondary"],
            anchor="w",
        ).pack(fill="x")

        # Split two-column workspace
        body = tk.Frame(self._active_frame, bg=THEME["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=1)
        body.columnconfigure(1, weight=1)

        # Left card: Read-only Civilian reference gallery
        ref_card = make_card(body, padx=14, pady=12)
        ref_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        ref_head = tk.Frame(ref_card, bg=THEME["surface"])
        ref_head.pack(fill="x", pady=(0, 10))

        tk.Label(
            ref_head,
            text="👀 平民參考畫作（唯讀）",
            font=ui_font(11, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
        ).pack(side="left")

        self._ref_badge = tk.Label(
            ref_head,
            text="0 / 0",
            font=ui_font(9, "bold"),
            bg=THEME["surface_alt"],
            fg=THEME["text_secondary"],
            padx=10,
            pady=3,
        )
        self._ref_badge.pack(side="right")

        self.reference_preview = DrawingPreview(ref_card, width=440, height=330)
        self.reference_preview.pack(anchor="center", pady=(4, 12))

        nav_bar = tk.Frame(ref_card, bg=THEME["surface"])
        nav_bar.pack(fill="x")

        self._prev_btn = tk.Button(
            nav_bar,
            text="◀ 上一張",
            font=ui_font(10, "bold"),
            bg=THEME["surface_alt"],
            fg=THEME["text"],
            relief="flat",
            bd=0,
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.prev_reference,
        )
        self._prev_btn.pack(side="left")
        bind_hover(self._prev_btn, THEME["surface_alt"], THEME["border_light"])

        self._next_btn = tk.Button(
            nav_bar,
            text="下一張 ▶",
            font=ui_font(10, "bold"),
            bg=THEME["surface_alt"],
            fg=THEME["text"],
            relief="flat",
            bd=0,
            highlightbackground=THEME["border"],
            highlightthickness=1,
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.next_reference,
        )
        self._next_btn.pack(side="right")
        bind_hover(self._next_btn, THEME["surface_alt"], THEME["border_light"])

        # Right card: Spy drawing studio
        draw_card = make_card(body, padx=14, pady=12)
        draw_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        tk.Label(
            draw_card,
            text="🎨 你的偽裝畫布",
            font=ui_font(11, "bold"),
            bg=THEME["surface"],
            fg=THEME["text"],
            anchor="w",
        ).pack(fill="x", pady=(0, 8))

        self.drawing_canvas = DrawingCanvas(
            draw_card,
            width=440,
            height=330,
            accent_color=THEME["spy"],
            on_change=self._on_stroke_change,
        )
        self.drawing_canvas.pack(anchor="center")

        footer = tk.Frame(draw_card, bg=THEME["surface"])
        footer.pack(fill="x", pady=(10, 0))

        self._stroke_label = tk.Label(
            footer,
            text="尚未下筆",
            font=ui_font(9),
            bg=THEME["surface"],
            fg=THEME["text_muted"],
        )
        self._stroke_label.pack(side="left")

        self._submit_btn = tk.Button(
            footer,
            text="送出偽裝畫作  ➔",
            font=ui_font(11, "bold"),
            bg=THEME["spy"],
            fg="#FFFFFF",
            activebackground=THEME["spy_hover"],
            activeforeground="#FFFFFF",
            disabledforeground=THEME["disabled_fg"],
            relief="flat",
            bd=0,
            padx=20,
            pady=8,
            cursor="hand2",
            command=self.submit_drawing,
        )
        self._submit_btn.pack(side="right")
        bind_hover(self._submit_btn, THEME["spy"], THEME["spy_hover"])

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
        self._submitted = False

        raw_refs = payload.get("drawings") or payload.get("reference_drawings") or []
        self._reference_drawings = list(raw_refs) if isinstance(raw_refs, list) else []
        self._ref_index = 0
        self._refresh_reference_view()

        self.drawing_canvas.reset_for_new_round()
        self._on_stroke_change(0)
        self._submit_btn.configure(
            state="normal",
            bg=THEME["spy"],
            text="送出偽裝畫作  ➔",
        )

        self._waiting_frame.pack_forget()
        self._active_frame.pack(fill="both", expand=True)

        time_limit = max(0, int(payload.get("time_limit", 60)))
        self._start_countdown(time_limit)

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
            if not self._submitted:
                self.drawing_canvas.set_enabled(False)
                self._submit_btn.configure(
                    state="disabled",
                    bg=THEME["disabled_bg"],
                    text="時間到，等待切換……",
                )
            return
        self._timer_id = self.after(1000, self._tick)

    def _update_timer_ui(self) -> None:
        sec = self._remaining_seconds
        self._timer_label.configure(text=f"⏱ {sec}s")
        self._progress_bar.set_progress(sec, self._total_seconds)

        if sec <= 10:
            pill_bg, pill_fg = THEME["danger_soft"], THEME["danger_text"]
        elif sec <= 20:
            pill_bg, pill_fg = THEME["warning_soft"], THEME["warning_text"]
        else:
            pill_bg, pill_fg = THEME["spy_soft"], THEME["spy_text"]
        self._timer_pill.configure(bg=pill_bg)
        self._timer_label.configure(bg=pill_bg, fg=pill_fg)

    def submit_drawing(self) -> None:
        if self._submitted:
            return
        self._submitted = True
        self.drawing_canvas.set_enabled(False)
        self._submit_btn.configure(state="disabled", bg=THEME["disabled_bg"])

        drawing_data = self.drawing_canvas.export_drawing_data()
        self._net_queue.put(
            {
                "event": "SUBMIT_DRAWING",
                "payload": {"drawing_data": drawing_data},
            }
        )
        self.show_waiting(
            title="偽裝畫作已送出！",
            message="正在等待進入下一階段，請保持鎮定……",
        )

    def stop_timer(self) -> None:
        if self._timer_id is not None:
            self.after_cancel(self._timer_id)
            self._timer_id = None

    def destroy(self) -> None:
        self.stop_timer()
        super().destroy()
