"""成員 D 畫面的預覽：猜答案 → 公布結果 → 下一局（假資料，不連線）。"""

import tkinter as tk

from pretend2paint.ui.fake_core import GUESS_SECONDS, FakeCore
from pretend2paint.ui.tk_screens import RoundResultScreen, SpyGuessScreen

RESULT_DELAY_MS = 1500


class Preview:
    """假的主程式：在兩個畫面之間切換。"""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.core = FakeCore()
        self._pending: str | None = None
        self.guess = SpyGuessScreen(root, on_guess=self._on_guess)
        self.result = RoundResultScreen(
            root, on_leave=root.destroy, on_next_round=self._on_next_round
        )
        self._start_round()

    def _start_round(self) -> None:
        self.result.pack_forget()
        self.guess.pack(fill="both", expand=True)
        self.guess.show(self.core.guess_view())
        self._schedule(int(GUESS_SECONDS * 1000), None)

    def _schedule(self, delay_ms: int, guess: str | None) -> None:
        if self._pending is not None:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(delay_ms, self._show_result, guess)

    def _on_guess(self, text: str) -> None:
        print("GuessWord:", text)
        self._schedule(RESULT_DELAY_MS, text)

    def _show_result(self, guess: str | None) -> None:
        self._pending = None
        self.guess.pack_forget()
        self.result.pack(fill="both", expand=True)
        self.result.show(self.core.settle(guess))

    def _on_next_round(self) -> None:
        print("NextRound")
        self.core.round_no += 1
        self._start_round()


def main() -> None:
    root = tk.Tk()
    root.title("成員 D 畫面預覽")
    Preview(root)
    root.mainloop()


if __name__ == "__main__":
    main()
