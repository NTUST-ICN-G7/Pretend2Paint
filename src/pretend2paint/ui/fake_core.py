"""預覽用的假 Core：判斷對錯與加減分，只給 ``preview.py`` 用（不碰 tkinter，方便測試）。"""

from types import SimpleNamespace as NS

ANSWER = "西瓜"
HINT = "兩個字的水果"
GUESS_SECONDS = 15.0
TOTAL_ROUNDS = 3
NAMES = {"p1": "Alice", "p2": "Bob", "p3": "Charlie", "p4": "Dave"}
SPY = "p3"
REFERENCE = "p2"
# 被標記的參考圖不能被投；間諜不投票、不能投自己，所以 4 人局只有 3 票。
VOTES = {"p1": 0, "p2": 0, "p3": 2, "p4": 1}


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
                        is_reference=pid == REFERENCE,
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
