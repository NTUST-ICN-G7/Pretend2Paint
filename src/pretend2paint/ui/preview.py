"""成員 D 畫面的預覽：猜答案 → 公布結果 → 下一局（單機，不連線）。"""

import tkinter as tk

from pretend2paint.ui.preview_game import PreviewGame
from pretend2paint.ui.tk_screens import RoundResultScreen, SpyGuessScreen

RESULT_DELAY_MS = 1500


class Preview:
    """假的主程式：在兩個畫面之間切換。"""

    def __init__(self, root: tk.Tk, game: PreviewGame | None = None) -> None:
        self.root = root
        self.game = game or PreviewGame()
        self._pending: str | None = None
        self.guess = SpyGuessScreen(root, on_guess=self._on_guess)
        self.result = RoundResultScreen(
            root, on_leave=root.destroy, on_next_round=self._on_next_round
        )
        self._show_round()

    def _show_round(self) -> None:
        self.root.title(f"成員 D 畫面預覽（本局間諜：{self.game.spy_name}）")
        if not self.game.must_guess:  # 間諜逃脫，不用猜
            self._show_result(None)
            return
        view = self.game.guess_view()
        self.result.pack_forget()
        self.guess.pack(fill="both", expand=True)
        self.guess.show(view)
        self._schedule(int((view.seconds_left or 0) * 1000), None)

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
        self.result.show(self.game.settle(guess))

    def _on_next_round(self) -> None:
        print("NextRound")
        self.game.start_round()
        self._show_round()


def main() -> None:
    root = tk.Tk()
    Preview(root)
    root.mainloop()


if __name__ == "__main__":
    main()
