"""預覽用的單機流程：題庫、選間諜、判斷對錯與計分都用 Core B 的規則（不碰 tkinter）。

只有「玩家怎麼投票」是隨機產生的；正式遊戲由 Core 的 GameServer 負責，不會用到這個檔案。
"""

import random
from types import SimpleNamespace

from pretend2paint.common.types import Drawing, Phase, PlayerId, Role
from pretend2paint.core.flow.views import PlayerInfo, PlayerView, RevealItem, RoundSummary
from pretend2paint.core.part_b import (
    GameConfig,
    RoundOutcome,
    WordBank,
    apply_scores,
    choose_spy,
    deal_words,
    is_correct_guess,
    random_pick_index,
    rank_with_ties,
    resolve_vote,
    score_round,
    shuffle_gallery,
    tally_votes,
    valid_vote_targets,
)
from pretend2paint.core.part_b import Phase as RulePhase

NAMES: dict[PlayerId, str] = {"p1": "Alice", "p2": "Bob", "p3": "Charlie", "p4": "Dave"}
ABSTAIN_CHANCE = 0.15


class PreviewGame:
    """一場只有猜答案與結算的假遊戲；畫面固定以間諜的視角顯示。"""

    def __init__(self, rng: random.Random | None = None) -> None:
        self._rng = rng or random.SystemRandom()
        self._words = WordBank.default()
        self._config = GameConfig()
        self._used: set[str] = set()
        self._last_answer: str | None = None
        self._spy_history: dict[PlayerId, int] = {}
        self._totals: dict[PlayerId, int] = dict.fromkeys(NAMES, 0)
        self.round_no = 0
        self.start_round()

    def start_round(self) -> None:
        """抽題、選間諜、抽參考圖、產生投票。"""
        rng, players = self._rng, tuple(NAMES)
        self.round_no += 1
        self.card = self._words.draw(rng, self._used, last_answer=self._last_answer)
        self._last_answer = self.card.answer
        self.spy = choose_spy(players, rng, self._spy_history)
        civilians = [pid for pid in players if pid != self.spy]
        self.reference = civilians[random_pick_index(len(civilians), rng)]
        self._order = shuffle_gallery(players, rng)
        self._text = deal_words(players, self.spy, self.card)[self.spy].text
        self._cast_votes(civilians)

    def _cast_votes(self, civilians: list[PlayerId]) -> None:
        # Core B 目前把「平手但不含間諜」也算平票，與 ui/README 的定義不同；
        # 在 Core 統一之前（#29），預覽不產生這種票型，也不自己改計分。
        while True:
            self.votes = {
                voter: self._rng.choice(
                    sorted(valid_vote_targets(tuple(NAMES), voter, self.reference))
                )
                for voter in civilians
                if self._rng.random() >= ABSTAIN_CHANCE
            }
            self.vote = resolve_vote(tally_votes(self.votes), self.spy)
            if len(self.vote.top) < 2 or self.spy in self.vote.top:
                return

    @property
    def must_guess(self) -> bool:
        """間諜唯一最高、並列最高或沒人投票時要猜；逃脫不用猜。"""
        return not self.vote.top or self.spy in self.vote.top

    @property
    def spy_name(self) -> str:
        return NAMES[self.spy]

    def guess_view(self) -> PlayerView:
        """間諜在 SPY_GUESS 看到的畫面狀態。"""
        return PlayerView(
            phase=Phase.SPY_GUESS,
            attempt_id=self.round_no,
            round_no=self.round_no,
            total_rounds=self._config.rounds,
            seconds_left=self._config.phase_seconds[RulePhase.SPY_GUESS],
            my_role=Role.SPY,
            my_text=self._text,
            must_guess=True,
        )

    def settle(self, guess: str | None) -> PlayerView:
        """結算並回傳 ROUND_END 的畫面狀態；``None``＝逾時或不用猜。"""
        correct = is_correct_guess(guess, self.card) if self.must_guess else None
        delta = score_round(
            RoundOutcome(
                tuple(NAMES), self.spy, self.votes, self.vote, correct, marked=self.reference
            ),
            self._config.score,
        )
        self._totals = apply_scores(self._totals, delta)
        self._spy_history[self.spy] = self._spy_history.get(self.spy, 0) + 1
        finished = self.round_no >= self._config.rounds
        return PlayerView(
            phase=Phase.ROUND_END,
            attempt_id=self.round_no,
            round_no=self.round_no,
            total_rounds=self._config.rounds,
            players=tuple(
                PlayerInfo(pid, name, score=self._totals[pid]) for pid, name in NAMES.items()
            ),
            can_next_round=not finished,
            reveal=self._reveal(guess, correct),
            last_round=RoundSummary("scored", delta, {}, delta),
            game_over="finished" if finished else None,
            ranking=tuple(rank_with_ties(self._totals)) if finished else (),
            snapshot_round=self.round_no,
        )

    def _reveal(self, guess: str | None, correct: bool | None) -> SimpleNamespace:
        # Core 的 RevealInfo 還沒有 outcome / spy_guess / guess_correct，
        # 先用同名欄位的物件代替，等 Core 補上後改回 RevealInfo。
        outcome = "escaped" if not self.must_guess else "caught" if self.vote.caught else "tie"
        tally = tally_votes(self.votes)
        return SimpleNamespace(
            status="scored",
            outcome=outcome,
            spy_guess=guess,
            guess_correct=correct,
            spy=self.spy,
            answer=self.card.answer,
            hint=self.card.hint,
            items=tuple(
                RevealItem(
                    label=f"#{number}",
                    author=pid,
                    nickname=NAMES[pid],
                    drawing=Drawing(),
                    flagged=False,
                    is_spy=pid == self.spy,
                    is_reference=pid == self.reference,
                    votes=tally[pid],
                )
                for number, pid in enumerate(self._order, start=1)
            ),
        )
