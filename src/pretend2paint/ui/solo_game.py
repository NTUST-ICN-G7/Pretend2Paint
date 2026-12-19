"""單機測試模式的假 runtime：代替網路與 Core，讓主程式能走完一整場（不碰 tkinter）。

真人一位、電腦三位。題庫、選間諜、判斷對錯與計分用 Core B 的規則；
電腦的畫、票與猜題是隨機的。正式遊戲不會用到這個檔案。
"""

import math
import queue
import random
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from pretend2paint.common.app import (
    AppError,
    CreateRoom,
    EnterRoom,
    LeaveRoom,
    RoomEntered,
    RoomLeft,
    RoomListing,
    RoomsUpdated,
)
from pretend2paint.common.types import Drawing, Phase, PlayerId, Role, Stroke
from pretend2paint.core.flow import (
    CastVote,
    GuessWord,
    NextRound,
    PlayerView,
    StartGame,
    SubmitDrawing,
    ViewChanged,
)
from pretend2paint.core.flow.settings import default_phase_seconds
from pretend2paint.core.flow.views import GalleryItem, PlayerInfo, VoteState
from pretend2paint.core.part_b import valid_vote_targets
from pretend2paint.ui.preview_game import PreviewGame

ME: PlayerId = "me"
BOTS: dict[PlayerId, str] = {"b1": "電腦一號", "b2": "電腦二號", "b3": "電腦三號"}
BOT_SECONDS = 4.0
"""輪到電腦時等幾秒。"""
REVEAL_SECONDS = 5.0
AFTER_ACTION_SECONDS = 1.5
BOT_GUESS_CHANCE = 0.4
COLORS = ("#EF4444", "#3B82F6", "#10B981", "#111827")


class SoloGame:
    """收主程式的指令、把事件放進 ui_queue；``tick()`` 要定時呼叫。"""

    def __init__(
        self,
        ui_queue: queue.Queue[Any],
        rng: random.Random | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ui = ui_queue
        self._rng = rng or random.SystemRandom()
        self._clock = clock
        self._deadline: float | None = None
        self._next: Callable[[], None] | None = None
        self._reset()
        self._list_rooms()

    def _reset(self) -> None:
        self.view = PlayerView()
        self.game: PreviewGame | None = None
        self.in_room = self._owner = False
        self._names: dict[PlayerId, str] = {}
        self._vote: PlayerId | None = None
        self._guess: str | None = None
        self._cancel()

    def _list_rooms(self) -> None:
        self._ui.put(RoomsUpdated((RoomListing("b1", "電腦的房間", True, 3, "127.0.0.1"),)))

    # ---------------------------------------------------------------- 計時

    def _cancel(self) -> None:
        self._deadline = self._next = None

    def _after(self, seconds: float, action: Callable[[], None]) -> None:
        self._deadline, self._next = self._clock() + seconds, action

    def tick(self) -> None:
        """時間到就進下一步。"""
        if self._deadline is not None and self._clock() >= self._deadline:
            action = self._next
            self._cancel()
            if action is not None:
                action()

    # ---------------------------------------------------------------- 指令

    def handle(self, command: Any) -> None:
        """處理主程式放進 net_queue 的一個指令。"""
        match command:
            case CreateRoom(nickname=name):
                self._enter(name, owner=True)
            case EnterRoom(nickname=name):
                self._enter(name, owner=False)
            case LeaveRoom():
                self._reset()
                self._ui.put(RoomLeft())
                self._list_rooms()
            case StartGame() if self.view.phase is Phase.LOBBY and self._owner:
                self._start_game()
            case NextRound() if self.view.can_next_round:
                self._start_round()
            case SubmitDrawing(drawing=drawing) if self._my_turn_to_draw():
                assert self.game is not None
                self.game.drawings[ME] = drawing
                self._emit(my_submitted=True)
                self._soon()
            case CastVote(label=label) if self.view.vote_state is VoteState.OPEN:
                self._cast(label)
            case GuessWord(text=text) if self.view.must_guess and self._guess is None:
                self._guess = text
                self._soon()
            case _:
                self._ui.put(AppError("現在不能這樣做"))

    def _soon(self) -> None:
        """玩家做完了，不用等時間到。"""
        if self._next is not None:
            self._after(AFTER_ACTION_SECONDS, self._next)

    def _my_turn_to_draw(self) -> bool:
        wanted = {Role.CIVILIAN: Phase.DRAWING, Role.SPY: Phase.SPY_ACTION}
        return self.game is not None and wanted.get(self.view.my_role) is self.view.phase

    # ---------------------------------------------------------------- 流程

    def _emit(self, **changes: Any) -> None:
        self.view = replace(self.view, **changes)
        self._ui.put(ViewChanged(self.view))

    def _enter(self, nickname: str, *, owner: bool) -> None:
        self._reset()
        self.in_room, self._owner = True, owner
        self._names = {ME: nickname, **BOTS}
        host = ME if owner else "b1"
        self._ui.put(RoomEntered(host, ME, owner, ()))
        self._emit(
            players=tuple(PlayerInfo(pid, name) for pid, name in self._names.items()),
            is_owner=owner,
            can_start=owner,
        )
        if not owner:
            self._after(BOT_SECONDS, self._start_game)

    def _start_game(self) -> None:
        self.game = PreviewGame(self._rng, self._names)
        self._deal()

    def _start_round(self) -> None:
        assert self.game is not None
        self.game.start_round()
        self._deal()

    def _phase(
        self, phase: Phase, next_step: Callable[[], None], *, mine: bool, **changes: Any
    ) -> None:
        """進入一個階段：輪到真人用正式秒數，輪到電腦只等幾秒。"""
        seconds = default_phase_seconds()[phase] if mine else BOT_SECONDS
        self._emit(phase=phase, seconds_left=seconds, waiting=not mine, **changes)
        self._after(seconds, next_step)

    def _deal(self) -> None:
        assert self.game is not None
        game, deal = self.game, self.game.deals[ME]
        self._vote = self._guess = None
        self.view = PlayerView(
            players=self.view.players,
            is_owner=self._owner,
            attempt_id=game.round_no,
            round_no=game.round_no,
            total_rounds=game.total_rounds,
            my_role=deal.role,
            my_text=deal.text,
        )
        self._phase(Phase.DEAL, self._drawing, mine=True)

    def _drawing(self) -> None:
        self._phase(Phase.DRAWING, self._spy_action, mine=self.view.my_role is Role.CIVILIAN)

    def _spy_action(self) -> None:
        assert self.game is not None
        self._bots_draw(civilians=True)
        mine = self.view.my_role is Role.SPY
        reference = self.game.drawings.get(self.game.reference, Drawing()) if mine else None
        self._phase(
            Phase.SPY_ACTION, self._voting, mine=mine, my_submitted=False, reference=reference
        )

    def _bots_draw(self, *, civilians: bool) -> None:
        assert self.game is not None
        for pid in BOTS:
            if (pid != self.game.spy) is civilians:
                self.game.drawings[pid] = _scribble(self._rng)

    def _labels(self) -> dict[str, PlayerId]:
        assert self.game is not None
        return {f"D{number}": pid for number, pid in enumerate(self.game.order, start=1)}

    def _voting(self) -> None:
        assert self.game is not None
        game = self.game
        self._bots_draw(civilians=False)
        if self.view.my_role is Role.SPY:  # 間諜不投票，也看不到畫廊
            self._phase(Phase.VOTING, self._count, mine=False)
            return
        targets = valid_vote_targets(tuple(self._names), ME, game.reference)
        labels = self._labels()
        self._phase(
            Phase.VOTING,
            self._count,
            mine=True,
            gallery=tuple(
                GalleryItem(label, game.drawings.get(pid, Drawing()))
                for label, pid in labels.items()
            ),
            safe_label=next(label for label, pid in labels.items() if pid == game.reference),
            vote_options=frozenset(label for label, pid in labels.items() if pid in targets),
            vote_state=VoteState.OPEN,
        )

    def _cast(self, label: str | None) -> None:
        if label is None:
            self._emit(vote_state=VoteState.ABSTAINED)
        elif label in self.view.vote_options:
            self._vote = self._labels()[label]
            self._emit(vote_state=VoteState.VOTED, my_vote=label)
        else:
            self._ui.put(AppError("不能投這張畫"))
            return
        self._soon()

    def _count(self) -> None:
        assert self.game is not None
        game = self.game
        game.cast_votes({} if game.spy == ME else {ME: self._vote})
        if not game.must_guess:
            self._reveal(None)
            return
        mine = game.spy == ME
        self._phase(
            Phase.SPY_GUESS,
            self._end_guess,
            mine=mine,
            must_guess=mine,
            vote_state=VoteState.NOT_ELIGIBLE,
        )

    def _end_guess(self) -> None:
        assert self.game is not None
        if self.game.spy == ME:
            self._reveal(self._guess)
        else:
            right = self._rng.random() < BOT_GUESS_CHANCE
            self._reveal(self.game.card.answer if right else "不知道")

    def _reveal(self, guess: str | None) -> None:
        assert self.game is not None
        result = self.game.settle(guess)
        can_next = result.can_next_round
        self.view = replace(
            result,
            phase=Phase.REVEAL,
            is_owner=self._owner,
            can_next_round=False,
            my_role=self.view.my_role,
            game_over=None,
        )
        self._emit(seconds_left=REVEAL_SECONDS)
        self._after(REVEAL_SECONDS, lambda: self._round_end(result, can_next))

    def _round_end(self, result: PlayerView, can_next: bool) -> None:
        self._emit(
            phase=Phase.ROUND_END,
            seconds_left=None,
            can_next_round=can_next and self._owner,
            game_over=result.game_over,
            players=result.players,
        )
        if can_next and not self._owner:
            self._after(BOT_SECONDS, self._start_round)


def _scribble(rng: random.Random) -> Drawing:
    """電腦隨手畫的圖：一個圓加幾條線。"""
    cx, cy, radius = rng.uniform(0.35, 0.65), rng.uniform(0.35, 0.65), rng.uniform(0.15, 0.3)
    circle = tuple(
        (cx + radius * math.cos(i * math.pi / 12), cy + radius * math.sin(i * math.pi / 12))
        for i in range(25)
    )
    strokes = [Stroke(rng.choice(COLORS), 0.015, circle)]
    for _ in range(rng.randint(1, 4)):
        line = tuple((rng.uniform(0.2, 0.8), rng.uniform(0.2, 0.8)) for _ in range(3))
        strokes.append(Stroke(rng.choice(COLORS), 0.012, line))
    return Drawing(tuple(strokes))
