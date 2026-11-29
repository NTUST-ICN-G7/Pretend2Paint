"""成員 D 畫面的預覽：猜答案 → 公布結果 → 下一局（假資料，不連線）。

``FakeCore`` 只在預覽裡假裝是 Core，負責判斷對錯與加減分；正式畫面不做這些事。
"""

import tkinter as tk
from types import SimpleNamespace as NS

from pretend2paint.ui.tk_screens import RoundResultScreen, SpyGuessScreen

ANSWER = "西瓜"
HINT = "兩個字的水果"
GUESS_SECONDS = 15.0
RESULT_DELAY_MS = 1500
TOTAL_ROUNDS = 3
NAMES = {"p1": "Alice", "p2": "Bob", "p3": "Charlie", "p4": "Dave"}
SPY = "p3"
VOTES = {"p1": 0, "p2": 1, "p3": 2, "p4": 0}


class FakeCore:
    """假的 Core：間諜固定是 Charlie、一定被抓，答案固定是「西瓜」。"""

    def __init__(self) -> None:
        self.round_no = 1
        self.totals = dict.fromkeys(NAMES, 0)

    def guess_view(self) -> NS:
        return NS(
            attempt_id=self.round_no,
            phase="spy_guess",
            must_guess=True,
            my_text=HINT,
            seconds_left=GUESS_SECONDS,
        )

    def settle(self, guess: str | None) -> NS:
        """結算並回傳 Round Result 的 view；``None``＝逾時沒猜。"""
        correct = guess == ANSWER
        hit = 5 if correct else 8
        delta = {"p1": hit, "p2": 0, "p3": 1 if correct else -3, "p4": hit}
        for pid, value in delta.items():
            self.totals[pid] += value
        finished = self.round_no >= TOTAL_ROUNDS
        ranked = sorted(self.totals.items(), key=lambda item: -item[1])
        return NS(
            attempt_id=self.round_no,
            phase="round_end",
            players=tuple(NS(id=p, nickname=n, score=self.totals[p]) for p, n in NAMES.items()),
            round_no=self.round_no,
            total_rounds=TOTAL_ROUNDS,
            reveal=NS(
                status="scored",
                outcome="caught",
                guess_correct=correct,
                spy_guess=guess,
                spy=SPY,
                answer=ANSWER,
                hint=HINT,
                items=tuple(
                    NS(
                        label=f"#{number}",
                        author=pid,
                        nickname=name,
                        votes=VOTES[pid],
                        is_spy=pid == SPY,
                        is_reference=pid == "p2",
                        flagged=False,
                    )
                    for number, (pid, name) in enumerate(NAMES.items(), start=1)
                ),
            ),
            last_round=NS(status="scored", total_delta=delta, removed=()),
            can_next_round=not finished,
            game_over="finished" if finished else None,
            # 同分並列
            ranking=tuple(
                (pid, score, 1 + sum(other > score for other in self.totals.values()))
                for pid, score in ranked
            )
            if finished
            else (),
        )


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
