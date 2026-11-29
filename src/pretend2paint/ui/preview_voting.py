"""成員 C 畫面的預覽：公開 → 投票 → 已投票 → 下一局（假資料，不連線）。"""

import tkinter as tk
from collections.abc import Callable

from pretend2paint.ui.fake_voting import FakeVotingCore
from pretend2paint.ui.tk_voting import VotingScreen

REVEAL_MS = 2500
"""公開狀態停留的時間，之後自動進入投票。"""

NEXT_ROUND_MS = 2000
"""送出投票後停留的時間，之後換下一局。"""


class Preview:
    """假的主程式：在公開與投票兩種狀態之間切換。"""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.core = FakeVotingCore()
        self._pending: str | None = None
        self.screen = VotingScreen(root, on_vote=self._on_vote, on_abstain=self._on_abstain)
        self.screen.pack(fill="both", expand=True)
        self._start_round()

    def _start_round(self) -> None:
        self.screen.show(self.core.reveal_view())
        self._schedule(REVEAL_MS, self._show_voting)

    def _show_voting(self) -> None:
        self.screen.show(self.core.voting_view())

    def _on_vote(self, label: str) -> None:
        self.screen.show(self.core.vote(label))
        self._schedule(NEXT_ROUND_MS, self._next_round)

    def _on_abstain(self) -> None:
        self.screen.show(self.core.abstain())
        self._schedule(NEXT_ROUND_MS, self._next_round)

    def _next_round(self) -> None:
        self.core.votes.clear()
        self.core.round_no += 1
        self._start_round()

    def _schedule(self, delay_ms: int, callback: Callable[[], None]) -> None:
        if self._pending is not None:
            self.root.after_cancel(self._pending)
        self._pending = self.root.after(delay_ms, callback)


def main() -> None:
    root = tk.Tk()
    root.title("成員 C 畫面預覽：Reveal & Voting")
    Preview(root)
    root.mainloop()


if __name__ == "__main__":
    main()
