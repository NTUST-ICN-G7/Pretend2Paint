"""Standalone interactive preview for Member B screens + Review screen."""

from __future__ import annotations

import queue
import tkinter as tk
from typing import Any

from pretend2paint.ui.drawing_screens import DrawingScreen, SpyDrawingScreen
from pretend2paint.ui.review_screen import ReviewScreen


class MemberBDemoApp:
    """Simulated Core harness polling ui_queue/net_queue via root.after()."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Pretend2Paint — 成員 B & 審查機制測試")
        self.root.geometry("1040x620")

        self.ui_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self.net_queue: queue.Queue[dict[str, Any]] = queue.Queue()
        self._captured_drawings: list[dict[str, Any]] = []
        self._review_index = 0
        self._remaining_reports = 1

        # Top control strip to switch test scenarios manually
        bar = tk.Frame(root, bg="#ECEFF1", padx=8, pady=6)
        bar.pack(fill="x")
        tk.Label(bar, text="測試情境切換：", bg="#ECEFF1").pack(side="left")
        tk.Button(bar, text="1. Drawing (一般玩家)", command=self._demo_drawing_civilian).pack(
            side="left", padx=4
        )
        tk.Button(bar, text="2. Drawing (間諜等待)", command=self._demo_drawing_spy).pack(
            side="left", padx=4
        )
        tk.Button(bar, text="3. Spy Drawing (間諜)", command=self._demo_spy_drawing).pack(
            side="left", padx=4
        )
        tk.Button(bar, text="4. Spy Action (一般等待)", command=self._demo_spy_waiting).pack(
            side="left", padx=4
        )
        tk.Button(bar, text="5. Review (逐張審查)", command=self._demo_review_civilian).pack(
            side="left", padx=4
        )
        tk.Button(bar, text="6. Review (間諜等待)", command=self._demo_review_spy).pack(
            side="left", padx=4
        )

        self.container = tk.Frame(root)
        self.container.pack(fill="both", expand=True)

        self.drawing_screen = DrawingScreen(self.container, self.net_queue)
        self.spy_drawing_screen = SpyDrawingScreen(self.container, self.net_queue)
        self.review_screen = ReviewScreen(self.container, self.net_queue)
        self._current_screen: tk.Frame | None = None

        self._demo_drawing_civilian()
        self.root.after(100, self._poll_queues)

    def _switch_to(self, screen: tk.Frame) -> None:
        if self._current_screen is not None:
            self._current_screen.pack_forget()
        self._current_screen = screen
        screen.pack(fill="both", expand=True)

    def _demo_drawing_civilian(self) -> None:
        self.ui_queue.put(
            {
                "event": "DRAWING_START",
                "payload": {"answer": "西瓜", "time_limit": 60, "role": "civilian"},
            }
        )

    def _demo_drawing_spy(self) -> None:
        self.ui_queue.put(
            {
                "event": "DRAWING_START",
                "payload": {"hint": "兩個字的水果", "waiting": True, "role": "spy"},
            }
        )

    def _demo_spy_drawing(self) -> None:
        ref = self._captured_drawings[0] if self._captured_drawings else None
        self.ui_queue.put(
            {
                "event": "SPY_REFERENCE_RECEIVED",
                "payload": {
                    "hint": "兩個字的水果",
                    "reference_id": "ref-1",
                    "reference_drawing": ref,
                    "time_limit": 60,
                },
            }
        )

    def _demo_spy_waiting(self) -> None:
        self._switch_to(self.spy_drawing_screen)
        self.spy_drawing_screen.show_waiting()

    def _demo_review_civilian(self) -> None:
        self._review_index = 0
        self._remaining_reports = 1
        self._push_next_review()

    def _demo_review_spy(self) -> None:
        self._switch_to(self.review_screen)
        self.review_screen.show_spy_waiting()

    def _push_next_review(self) -> None:
        drawings = self._captured_drawings or [None, None]
        if self._review_index >= len(drawings):
            print("[Demo Core] 所有畫作審查完畢！")
            return
        idx = self._review_index + 1
        self.ui_queue.put(
            {
                "event": "REVIEW_DRAWING",
                "payload": {
                    "drawing_index": idx,
                    "total_drawings": len(drawings),
                    "drawing": drawings[self._review_index],
                    "time_limit": 5,
                    "remaining_reports": self._remaining_reports,
                    "can_report": True,
                },
            }
        )
        self._review_index += 1
        if self._review_index < len(drawings):
            self.root.after(5500, self._push_next_review)

    def _poll_queues(self) -> None:
        while not self.ui_queue.empty():
            msg = self.ui_queue.get_nowait()
            event = msg["event"]
            payload = msg["payload"]
            if event == "DRAWING_START":
                self._switch_to(self.drawing_screen)
                self.drawing_screen.start_phase(payload)
            elif event == "SPY_REFERENCE_RECEIVED":
                self._switch_to(self.spy_drawing_screen)
                self.spy_drawing_screen.start_spy_drawing(payload)
            elif event == "REVIEW_DRAWING":
                self._switch_to(self.review_screen)
                self.review_screen.show_drawing(payload, local_role="civilian")

        while not self.net_queue.empty():
            msg = self.net_queue.get_nowait()
            event = msg["event"]
            payload = msg["payload"]
            if event == "SUBMIT_DRAWING":
                data = payload["drawing_data"]
                self._captured_drawings.append(data)
                img_len = len(data.get("image", ""))
                print(
                    f"[UI -> Core] SUBMIT_DRAWING (strokes={len(data.get('strokes', []))}, "
                    f"base64_len={img_len})"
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
