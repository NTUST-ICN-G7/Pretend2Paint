"""Standalone interactive demo for Member B (Drawing, Spy Drawing) & Review screens."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.canvas_widget import (
    DEFAULT_CANVAS_HEIGHT,
    DEFAULT_CANVAS_WIDTH,
    THEME,
    bind_hover,
    render_strokes_to_png_base64,
    ui_font,
)
from pretend2paint.ui.drawing_screens import DrawingScreen, SpyDrawingScreen
from pretend2paint.ui.review_screen import ReviewScreen


def _build_sample_watermelon() -> dict[str, Any]:
    """Build a cute sample watermelon drawing for immediate Spy/Review preview."""
    strokes: list[dict[str, Any]] = [
        {
            "color": "#22C55E",
            "width": 16,
            "points": [
                (120, 220),
                (155, 275),
                (240, 300),
                (325, 275),
                (360, 220),
            ],
        },
        {
            "color": "#EF4444",
            "width": 14,
            "points": [
                (135, 212),
                (240, 100),
                (345, 212),
                (305, 255),
                (240, 278),
                (175, 255),
                (135, 212),
            ],
        },
        {
            "color": "#EF4444",
            "width": 18,
            "points": [(175, 215), (240, 150), (305, 215), (240, 245), (175, 215)],
        },
        {"color": "#111827", "width": 8, "points": [(215, 195)]},
        {"color": "#111827", "width": 8, "points": [(265, 195)]},
        {"color": "#111827", "width": 8, "points": [(240, 225)]},
        {"color": "#111827", "width": 8, "points": [(195, 232)]},
        {"color": "#111827", "width": 8, "points": [(285, 232)]},
    ]
    return {
        "image": render_strokes_to_png_base64(strokes, DEFAULT_CANVAS_WIDTH, DEFAULT_CANVAS_HEIGHT),
        "width": DEFAULT_CANVAS_WIDTH,
        "height": DEFAULT_CANVAS_HEIGHT,
        "strokes": strokes,
    }


class MemberBDemoApp:
    """Interactive showcase window for testing Member B and Review flows."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Pretend2Paint — 成員 B & 審查畫面預覽")
        self.root.configure(bg=THEME["bg"])

        self.net_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._captured_drawings: list[dict[str, Any]] = [_build_sample_watermelon()]
        self._remaining_reports: int = 1
        self._nav_buttons: dict[str, tk.Button] = {}

        self._build_top_demo_bar()

        self._container = tk.Frame(self.root, bg=THEME["bg"])
        self._container.pack(fill="both", expand=True)

        self.drawing_screen = DrawingScreen(self._container, self.net_queue)
        self.spy_drawing_screen = SpyDrawingScreen(self._container, self.net_queue)
        self.review_screen = ReviewScreen(self._container, self.net_queue)

        self._show_drawing()
        self._poll_queues()

    def _build_top_demo_bar(self) -> None:
        bar = tk.Frame(self.root, bg=THEME["dark_bar"], padx=14, pady=9)
        bar.pack(fill="x")

        tk.Label(
            bar,
            text="DEMO 預覽切換",
            font=ui_font(9, "bold"),
            bg=THEME["dark_bar"],
            fg="#94A3B8",
        ).pack(side="left", padx=(0, 10))

        scenarios = [
            ("draw", "1. 一般畫圖", self._show_drawing),
            ("draw_wait", "2. 畫圖等待", self._show_drawing_waiting),
            ("spy", "3. 間諜畫圖", self._show_spy_drawing),
            ("spy_wait", "4. 間諜等待", self._show_spy_waiting),
            ("rev", "5. 審查他人", self._show_review_civilian),
            ("rev_own", "6. 略過自己", self._show_review_own_skipped),
            ("rev_spy", "7. 審查(間諜)", self._show_review_spy),
        ]

        for key, label, cmd in scenarios:
            btn = tk.Button(
                bar,
                text=label,
                font=ui_font(9, "bold"),
                bg=THEME["dark_btn"],
                fg="#E2E8F0",
                activebackground=THEME["primary"],
                activeforeground="#FFFFFF",
                relief="flat",
                bd=0,
                padx=10,
                pady=4,
                cursor="hand2",
                command=cmd,
            )
            btn.pack(side="left", padx=3)
            bind_hover(btn, THEME["dark_btn"], THEME["dark_btn_hover"])
            self._nav_buttons[key] = btn

    def _set_active_nav(self, active_key: str) -> None:
        for key, btn in self._nav_buttons.items():
            if key == active_key:
                btn.configure(bg=THEME["primary"], fg="#FFFFFF")
            else:
                btn.configure(bg=THEME["dark_btn"], fg="#E2E8F0")

    def _hide_all(self) -> None:
        for screen in (
            self.drawing_screen,
            self.spy_drawing_screen,
            self.review_screen,
        ):
            screen.stop_timer()
            screen.pack_forget()

    def _show_drawing(self) -> None:
        self._hide_all()
        self._set_active_nav("draw")
        self.drawing_screen.pack(fill="both", expand=True)
        self.drawing_screen.start({"hint": "西瓜", "time_limit": 60})

    def _show_drawing_waiting(self) -> None:
        self._hide_all()
        self._set_active_nav("draw_wait")
        self.drawing_screen.pack(fill="both", expand=True)
        self.drawing_screen.show_waiting(
            title="畫作已送出！",
            message="正在等待其他平民完成作畫，完成後將進入間諜行動階段……",
        )

    def _show_spy_drawing(self) -> None:
        self._hide_all()
        self._set_active_nav("spy")
        self.spy_drawing_screen.pack(fill="both", expand=True)
        self.spy_drawing_screen.start(
            {
                "drawings": self._captured_drawings,
                "time_limit": 60,
            }
        )

    def _show_spy_waiting(self) -> None:
        self._hide_all()
        self._set_active_nav("spy_wait")
        self.spy_drawing_screen.pack(fill="both", expand=True)
        self.spy_drawing_screen.show_waiting()

    def _show_review_civilian(self) -> None:
        self._hide_all()
        self._set_active_nav("rev")
        self.review_screen.pack(fill="both", expand=True)
        self.review_screen.show_drawing(
            {
                "drawing_index": 1,
                "total_drawings": max(3, len(self._captured_drawings) + 2),
                "drawing": self._captured_drawings[-1],
                "time_limit": 5,
                "remaining_reports": self._remaining_reports,
            },
            local_role="civilian",
        )

    def _show_review_own_skipped(self) -> None:
        self._hide_all()
        self._set_active_nav("rev_own")
        self.review_screen.pack(fill="both", expand=True)
        self.review_screen.show_drawing(
            {
                "drawing_index": 2,
                "total_drawings": max(3, len(self._captured_drawings) + 2),
                "time_limit": 5,
                "remaining_reports": self._remaining_reports,
                "is_own_drawing": True,
            },
            local_role="civilian",
        )

    def _show_review_spy(self) -> None:
        self._hide_all()
        self._set_active_nav("rev_spy")
        self.review_screen.pack(fill="both", expand=True)
        self.review_screen.show_spy_waiting()

    def _poll_queues(self) -> None:
        while not self.net_queue.empty():
            msg = self.net_queue.get_nowait()
            event = msg["event"]
            payload = msg["payload"]
            if event == "SUBMIT_DRAWING":
                data = payload["drawing_data"]
                self._captured_drawings.append(data)
                img_len = len(data.get("image", ""))
                print(
                    f"[UI -> Core] SUBMIT_DRAWING "
                    f"(strokes={len(data.get('strokes', []))}, base64_len={img_len})"
                )
            elif event == "SUBMIT_REVIEW":
                self._remaining_reports = max(0, self._remaining_reports - 1)
                print(f"[UI -> Core] SUBMIT_REVIEW: {payload}")
            else:
                print(f"[UI -> Core] {event}: {payload}")

        self.root.after(100, self._poll_queues)


def main() -> None:
    root = tk.Tk()
    MemberBDemoApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
