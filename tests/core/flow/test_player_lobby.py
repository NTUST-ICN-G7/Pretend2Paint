"""PlayerEngine 大廳，以及和 GameServer 接起來的整合測試。"""

from collections.abc import Callable
from typing import Any

import pytest

from pretend2paint.common.types import Drawing, Phase
from pretend2paint.core.flow import (
    CastVote,
    Effect,
    GameOver,
    GameOverReason,
    JoinRoom,
    MessageReceived,
    MessageType,
    PeerLeft,
    PlayerEngine,
    RejectReason,
    StartGame,
    SubmitDrawing,
    Unicast,
    UpdateConfig,
    ViewChanged,
)
from pretend2paint.core.flow.player import (
    ERR_ALREADY_JOINED,
    ERR_GAME_OVER,
    ERR_NOT_ENOUGH,
    ERR_NOT_JOINED,
    ERR_NOT_OWNER,
    ERR_WRONG_PHASE,
)

SERVER = "p0"


def room_state(owner: str = SERVER, players: list[str] | None = None) -> MessageReceived:
    ids = players if players is not None else [SERVER, "p1"]
    return MessageReceived(
        SERVER,
        MessageType.ROOM_STATE,
        {
            "owner": owner,
            "accepting": True,
            "players": [{"id": i, "nickname": i.upper()} for i in ids],
            "settings": {"rounds": 5},
        },
    )


def round_state(match_id: str = "m1", attempt_id: int = 1, phase: str = "deal") -> MessageReceived:
    payload: dict[str, Any] = {
        "match_id": match_id,
        "attempt_id": attempt_id,
        "phase": phase,
        "round_no": 1,
        "total_rounds": 5,
        "seconds_left": 5.0,
    }
    return MessageReceived(SERVER, MessageType.ROUND_STATE_SYNC, payload)


def errors_of(effects: list[Any]) -> tuple[str, ...]:
    (changed,) = effects
    assert isinstance(changed, ViewChanged)
    return changed.view.errors


@pytest.mark.parametrize(
    "first, latest, reverse",
    [(True, False, False), (True, False, True), (False, True, False), (True, True, False)],
)
def test_canvas_receipt_tracks_acceptance_separately_from_latest_submission(
    first: bool, latest: bool, reverse: bool
) -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(room_state())

    def enter_drawing(attempt: int) -> None:
        engine.handle(round_state(attempt_id=attempt))
        engine.handle(
            MessageReceived(
                SERVER,
                MessageType.DEAL_WORD,
                {"match_id": "m1", "attempt_id": attempt, "role": "civilian", "text": "cat"},
            )
        )
        engine.handle(round_state(attempt_id=attempt, phase="drawing"))

    def submit(req: int, attempt: int) -> None:
        changed, sent = engine.handle(SubmitDrawing(Drawing()))
        assert changed == ViewChanged(engine.view())
        assert engine.view().drawing_pending == req
        assert engine.view().drawing_result is None
        assert sent == Unicast(
            SERVER,
            MessageType.CANVAS_SNAPSHOT,
            {"drawing": {"strokes": []}, "match_id": "m1", "attempt_id": attempt, "req": req},
        )

    def result(req: int, *, sender: str = SERVER, **fields: Any) -> list[Effect]:
        return engine.handle(
            MessageReceived(
                sender,
                MessageType.ACTION_RESULT,
                {
                    "action": "canvas_snapshot",
                    "req": req,
                    "attempt_id": 1,
                    "accepted": True,
                    "reason": None,
                    **fields,
                },
            )
        )

    enter_drawing(1)
    assert not result(1)  # No pending operation.
    submit(1, 1)
    assert not engine.view().my_submitted
    assert not result(1, sender="other-player")
    assert not result(1, action="vote")
    assert not result(1, attempt_id=2)
    assert not result(1, accepted=False, reason="unknown_reason")
    assert not result(True)
    assert not result(3)
    submit(2, 1)
    deliveries = [(1, first), (2, latest)]
    if reverse:
        deliveries.reverse()
    accepted_so_far = False
    expected_pending, expected_result = 2, None
    for req, accepted in deliveries:
        fields = {"accepted": accepted, "reason": None if accepted else "bad_payload"}
        result(req, **fields)
        accepted_so_far |= accepted
        if req == 2:
            expected_pending, expected_result = None, (2, latest)
        assert engine.view().my_submitted is accepted_so_far
        assert engine.view().drawing_pending == expected_pending
        assert engine.view().drawing_result == expected_result
        assert bool(engine.view().errors) is (expected_result is not None and not latest)
        recorded = engine.view()
        assert not result(req, **fields)
        assert engine.view() is recorded

    submit(3, 1)
    assert not result(2)
    engine.handle(round_state(phase="spy_action"))
    assert not result(3)
    assert engine.view().my_submitted
    assert engine.view().drawing_pending is None
    assert engine.view().drawing_result is None
    enter_drawing(2)
    submit(4, 2)
    assert not result(3, attempt_id=2)
    assert not result(4)  # Req matches the pending operation, but the attempt differs.
    assert not engine.view().my_submitted
    assert result(4, attempt_id=2) == [ViewChanged(engine.view())]
    assert engine.view().my_submitted


# ---- 單元：UI 操作 → 訊息 ----


def test_join_sends_clean_nickname_to_server() -> None:
    engine = PlayerEngine("p1", SERVER)
    (sent,) = engine.handle(JoinRoom("  Alice "))
    assert sent == Unicast(SERVER, MessageType.JOIN_ROOM, {"nickname": "Alice"})


def test_join_twice_shows_error() -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(JoinRoom("Alice"))
    assert errors_of(engine.handle(JoinRoom("Alice"))) == (ERR_ALREADY_JOINED,)


def test_bad_nickname_shows_error_and_sends_nothing() -> None:
    engine = PlayerEngine("p1", SERVER)
    assert errors_of(engine.handle(JoinRoom("   "))) == ("暱稱不可空白",)
    (sent,) = engine.handle(JoinRoom("Bob"))  # 修正後還能再送
    assert isinstance(sent, Unicast)


def test_start_before_joining_shows_error() -> None:
    assert errors_of(PlayerEngine(SERVER, SERVER).handle(StartGame())) == (ERR_NOT_JOINED,)


# ---- 單元：伺服器訊息 → PlayerView ----


def test_owner_is_decided_by_room_state() -> None:
    owner, other = PlayerEngine(SERVER, SERVER), PlayerEngine("p1", SERVER)
    owner.handle(room_state())
    other.handle(room_state())
    assert owner.view().is_owner and not other.view().is_owner
    assert [p.nickname for p in other.view().players] == ["P0", "P1"]


@pytest.mark.parametrize(("n", "can"), [(3, False), (4, True), (10, True)])
def test_can_start_needs_4_to_10_players(n: int, can: bool) -> None:
    engine = PlayerEngine(SERVER, SERVER)
    engine.handle(room_state(players=[f"p{i}" for i in range(n)]))
    assert engine.view().can_start is can


def test_non_owner_cannot_start_or_configure() -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(room_state(players=[f"p{i}" for i in range(4)]))
    assert engine.view().can_start is False
    assert errors_of(engine.handle(StartGame())) == (ERR_NOT_OWNER,)
    assert errors_of(engine.handle(UpdateConfig({"rounds": 2}))) == (ERR_NOT_OWNER,)


def test_owner_start_with_too_few_players_shows_error() -> None:
    engine = PlayerEngine(SERVER, SERVER)
    engine.handle(room_state(players=[SERVER, "p1"]))
    assert errors_of(engine.handle(StartGame())) == (ERR_NOT_ENOUGH,)


def test_new_server_state_clears_old_error() -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(room_state())
    engine.handle(StartGame())
    assert engine.view().errors
    engine.handle(room_state())
    assert engine.view().errors == ()


def test_12_08_message_from_non_server_is_ignored() -> None:
    engine = PlayerEngine("p1", SERVER)
    fake = MessageReceived("p2", MessageType.ROUND_STATE_SYNC, round_state().payload)
    assert engine.handle(fake) == []
    assert engine.view().phase is Phase.LOBBY


def test_server_bound_message_is_ignored() -> None:
    engine = PlayerEngine("p1", SERVER)
    assert engine.handle(MessageReceived(SERVER, MessageType.VOTE, {"label": "D1"})) == []


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"owner": 1, "players": [], "settings": {}},
        {"owner": SERVER, "players": [{"id": "p1"}], "settings": {}},
        {"owner": SERVER, "players": "p1", "settings": {}},
    ],
)
def test_bad_room_state_is_ignored(payload: dict[str, Any]) -> None:
    engine = PlayerEngine("p1", SERVER)
    assert engine.handle(MessageReceived(SERVER, MessageType.ROOM_STATE, payload)) == []
    assert engine.view().players == ()


def test_round_state_enters_deal() -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(round_state())
    view = engine.view()
    assert (view.phase, view.attempt_id, view.round_no, view.total_rounds) == (Phase.DEAL, 1, 1, 5)
    assert view.seconds_left == 5.0


def test_cannot_jump_from_lobby_to_later_phase() -> None:
    engine = PlayerEngine("p1", SERVER)
    assert engine.handle(round_state(phase="reveal")) == []
    assert engine.view().phase is Phase.LOBBY


def test_q06_only_newer_attempt_can_start_new_round() -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(round_state(attempt_id=2))
    assert engine.handle(round_state(attempt_id=1)) == []  # 舊的
    assert engine.handle(round_state(attempt_id=3, phase="voting")) == []  # 不是新局開始
    engine.handle(round_state(attempt_id=3))
    assert engine.view().attempt_id == 3
    engine.handle(round_state(attempt_id=3, phase="drawing"))  # 同一局推進
    assert engine.view().phase is Phase.DRAWING


def test_q06_other_match_ignored_unless_new_deal() -> None:
    engine = PlayerEngine("p1", SERVER)
    engine.handle(round_state(match_id="m1", attempt_id=4))
    assert engine.handle(round_state(match_id="m2", attempt_id=1, phase="drawing")) == []
    engine.handle(round_state(match_id="m2", attempt_id=1))
    assert engine.view().attempt_id == 1


@pytest.mark.parametrize(("late_attempt", "late_phase"), [(1, "deal"), (9, "deal"), (1, "drawing")])
def test_q06_retired_match_never_comes_back(late_attempt: int, late_phase: str) -> None:
    """A → B → 延遲的 A：A 已經被 B 取代，之後的 A 一律不收（#23 B 的審查）。"""
    engine = PlayerEngine("p1", SERVER)
    engine.handle(round_state(match_id="A", attempt_id=1))
    engine.handle(round_state(match_id="B", attempt_id=1))
    assert engine.handle(round_state(match_id="A", attempt_id=late_attempt, phase=late_phase)) == []
    engine.handle(round_state(match_id="B", attempt_id=1, phase="drawing"))
    assert engine.view().phase is Phase.DRAWING  # 仍停在 B，而且 B 可以正常推進


@pytest.mark.parametrize(
    "bad",
    [
        {"round_no": "1"},
        {"total_rounds": None},
        {"seconds_left": "soon"},
        {"seconds_left": True},
        {"phase": "nope"},
    ],
)
def test_invalid_sync_from_new_match_changes_nothing(bad: dict[str, Any]) -> None:
    """無效的 B 不能寫入任何狀態，之後 A 的訊息照樣接受（#23 B 的審查）。"""
    engine = PlayerEngine("p1", SERVER)
    engine.handle(round_state(match_id="A", attempt_id=1))
    before = engine.view()
    broken = {**round_state(match_id="B", attempt_id=1).payload, **bad}
    assert engine.handle(MessageReceived(SERVER, MessageType.ROUND_STATE_SYNC, broken)) == []
    assert engine.view() == before
    engine.handle(round_state(match_id="A", attempt_id=1, phase="drawing"))
    assert engine.view().phase is Phase.DRAWING
    # B 沒有被當成舊 match：之後合法的 B 新局仍可開始
    engine.handle(round_state(match_id="B", attempt_id=1))
    assert engine.view().phase is Phase.DEAL


def test_11_09_server_left_ends_game_without_scores() -> None:
    engine = PlayerEngine("p1", SERVER)
    effects = engine.handle(PeerLeft(SERVER))
    assert GameOver(GameOverReason.HOST_LEFT) in effects
    view = engine.view()
    assert view.game_over == "host_left"
    assert view.ranking == () and view.snapshot_round is None
    assert errors_of(engine.handle(CastVote(None))) == (ERR_GAME_OVER,)
    assert engine.handle(room_state()) == []  # 結束後不再更新


def test_other_peer_left_is_ignored_by_player() -> None:
    assert PlayerEngine("p1", SERVER).handle(PeerLeft("p2")) == []


def test_game_action_in_lobby_shows_error() -> None:
    engine = PlayerEngine("p1", SERVER)
    assert errors_of(engine.handle(CastVote("D1"))) == (ERR_WRONG_PHASE,)


# ---- 整合：GameServer + PlayerEngine，透過假網路 ----


type MakeNet = Callable[..., Any]


def build_room(make_net: MakeNet, n: int) -> Any:
    net = make_net(owner="p0")
    for i in range(1, n):
        net.add_player(f"p{i}")
    for pid in net.players:
        net.ui(pid, JoinRoom(f"Player{pid[1:]}"))
    return net


@pytest.mark.parametrize("n", [4, 7, 10])
def test_full_lobby_flow_reaches_deal(make_net: MakeNet, n: int) -> None:
    net = build_room(make_net, n)
    owner_view = net.players["p0"].view()
    assert owner_view.is_owner and owner_view.can_start
    assert len(owner_view.players) == n

    net.ui("p0", UpdateConfig({"rounds": 2}))
    assert all(p.view().settings["rounds"] == 2 for p in net.players.values())

    net.ui("p0", StartGame())
    for engine in net.players.values():
        view = engine.view()
        assert view.phase is Phase.DEAL and view.attempt_id == 1 and view.total_rounds == 2
        assert view.can_start is False
    assert net.rejections == []


def test_everyone_sees_same_deduplicated_names(make_net: MakeNet) -> None:
    net = make_net(owner="p0")
    for pid in ("p1", "p2"):
        net.add_player(pid)
    for pid in net.players:
        net.ui(pid, JoinRoom("Alice"))
    names = [p.nickname for p in net.players["p2"].view().players]
    assert names == ["Alice", "Alice (2)", "Alice (3)"]


def test_owner_actions_go_through_server_validation(make_net: MakeNet) -> None:
    """開房者沒有捷徑：本機 PlayerEngine 擋不到的，伺服器仍會拒絕。"""
    net = build_room(make_net, 4)
    net.ui("p0", UpdateConfig({"rounds": 99}))
    assert [r.reason for r in net.rejections] == [RejectReason.BAD_SETTINGS]
    assert net.players["p1"].view().settings["rounds"] == 5


def test_lobby_never_broadcasts_secret_messages(make_net: MakeNet) -> None:
    net = build_room(make_net, 4)
    net.ui("p0", StartGame())
    kinds = {msg.message_type for _, msg in net.sent}
    assert kinds <= {
        MessageType.JOIN_ROOM,
        MessageType.UPDATE_CONFIG,
        MessageType.START_GAME,
        MessageType.ROOM_STATE,
        MessageType.ROUND_STATE_SYNC,
    }
