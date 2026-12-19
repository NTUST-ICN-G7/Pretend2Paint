import queue
import random

from pretend2paint.common.app import (
    AppError,
    CreateRoom,
    EnterRoom,
    LeaveRoom,
)
from pretend2paint.common.types import Drawing, Phase, Role, Stroke
from pretend2paint.core.flow import (
    CastVote,
    GuessWord,
    NextRound,
    StartGame,
    SubmitDrawing,
    ViewChanged,
)
from pretend2paint.ui.app_logic import AppState, Screen
from pretend2paint.ui.round_result import round_result_model
from pretend2paint.ui.solo_game import ME, SoloGame

MINE = Drawing((Stroke("#000000", 0.01, ((0.1, 0.1), (0.2, 0.2))),))


class Player:
    """假時鐘＋主程式狀態，照收到的畫面操作。"""

    def __init__(self, seed: int, *, act: bool = True, owner: bool = True) -> None:
        self.now = 0.0
        self.ui = queue.Queue()
        self.game = SoloGame(self.ui, random.Random(seed), lambda: self.now)
        self.state = AppState()
        self.act = act
        self.screens: list[Screen] = []
        self.errors: list[str] = []
        self.views = []
        self.send(CreateRoom("r", "小明") if owner else EnterRoom("小明", room_id="b1"))

    def send(self, command) -> None:
        self.game.handle(command)
        self.drain()

    def drain(self) -> None:
        while not self.ui.empty():
            event = self.ui.get()
            self.state.apply(event)
            if isinstance(event, AppError):
                self.errors.append(event.message)
            if isinstance(event, ViewChanged):
                self.views.append(event.view)
            if not self.screens or self.screens[-1] is not self.state.screen:
                self.screens.append(self.state.screen)

    def play_round(self) -> None:
        done = set()
        while self.state.view.phase is not Phase.ROUND_END:
            view, screen = self.state.view, self.state.screen
            if self.act and (screen, view.phase) not in done:
                done.add((screen, view.phase))
                if screen in (Screen.DRAWING, Screen.SPY_DRAWING):
                    self.send(SubmitDrawing(MINE))
                elif screen is Screen.VOTING and view.vote_options:
                    self.send(CastVote(min(view.vote_options)))
                elif screen is Screen.SPY_GUESS and view.must_guess:
                    self.send(GuessWord(self.game.game.card.answer))
            self.now += 0.5
            self.game.tick()
            self.drain()


def test_full_game_both_roles_without_errors() -> None:
    seen, roles = set(), set()
    for seed in range(12):
        player = Player(seed, act=seed % 3 != 0)
        player.send(StartGame())
        for number in range(1, 6):
            roles.add(player.state.view.my_role)
            player.play_round()
            view = player.state.view
            assert view.round_no == number
            model = round_result_model(view)
            assert model.drawings and model.scores
            assert model.can_next_round is (number < 5)
            if number < 5:
                player.send(NextRound())
        assert model.is_game_over and model.ranking
        assert player.errors == []
        seen |= set(player.screens)
    assert roles == {Role.CIVILIAN, Role.SPY}
    assert seen == set(Screen)


def test_player_never_sees_what_the_role_should_not() -> None:
    for seed in range(12):
        player = Player(seed)
        player.send(StartGame())
        player.play_round()
        game = player.game.game
        for view in player.views:
            if view.phase in (Phase.LOBBY, Phase.REVEAL, Phase.ROUND_END):
                continue
            assert view.reveal is None
            if view.my_role is Role.SPY:
                assert view.my_text == game.card.hint
                assert view.gallery == ()
            else:
                assert view.reference is None


def test_marked_and_own_drawings_cannot_be_voted() -> None:
    checked = 0
    for seed in range(12):
        player = Player(seed)
        player.send(StartGame())
        player.play_round()
        game = player.game.game
        marked = [
            row for row in round_result_model(player.state.view).drawings if "參考圖" in row.note
        ]
        assert [row.votes for row in marked] == [0]
        for view in player.views:
            if view.vote_options:
                labels = {f"D{n}": pid for n, pid in enumerate(game.order, 1)}
                authors = {labels[label] for label in view.vote_options}
                assert ME not in authors and game.reference not in authors
                assert len(authors) == (3 if game.reference == ME else 2)
                checked += 1
    assert checked


def test_my_vote_is_counted_and_marked_vote_is_rejected() -> None:
    player = next(p for p in map(Player, range(20)) if _start_as(p, Role.CIVILIAN))
    while player.state.view.phase is not Phase.VOTING:
        player.now += 0.5
        player.game.tick()
        player.drain()
    player.send(CastVote(player.state.view.safe_label))
    assert player.errors == ["不能投這張畫"]
    label = min(player.state.view.vote_options)
    player.send(CastVote(label))
    player.send(CastVote(label))  # 第二次不算
    assert player.errors[1:] == ["現在不能這樣做"]
    player.play_round()
    assert player.game.game.votes[ME] == player.game._labels()[label]


def _start_as(player: Player, role: Role) -> bool:
    player.send(StartGame())
    return player.state.view.my_role is role


def test_joining_a_bot_room_runs_by_itself() -> None:
    player = Player(3, owner=False)
    assert not player.state.view.is_owner
    player.play_round()
    assert not player.state.view.can_next_round
    player.now += 10
    player.game.tick()
    player.drain()
    assert (player.state.view.phase, player.state.view.round_no) == (Phase.DEAL, 2)


def test_leave_stops_the_game() -> None:
    player = Player(1)
    player.send(StartGame())
    player.send(LeaveRoom())
    assert player.state.screen is Screen.LANDING
    player.now += 999
    player.game.tick()
    player.drain()
    assert player.state.screen is Screen.LANDING
