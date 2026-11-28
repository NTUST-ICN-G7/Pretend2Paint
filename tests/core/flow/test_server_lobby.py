"""GameServer 大廳：對應 Issue #11 的 US-01（01-01～01-09）。"""

import random
from typing import Any

import pytest

from pretend2paint.common.types import Phase
from pretend2paint.core.flow import (
    MAX_PLAYERS,
    Broadcast,
    GameServer,
    MessageReceived,
    MessageType,
    PeerJoined,
    PeerLeft,
    Rejected,
    RejectReason,
    StartGame,
    clean_nickname,
)
from pretend2paint.core.flow.effects import Effect

OWNER = "p0"


def new_server(seed: int = 1) -> GameServer:
    return GameServer(OWNER, random.Random(seed))


def send(server: GameServer, sender: str, kind: MessageType, **payload: Any) -> list[Effect]:
    return server.handle(MessageReceived(sender, kind, payload))


def join(server: GameServer, sender: str, nickname: str | None = None) -> list[Effect]:
    return send(server, sender, MessageType.JOIN_ROOM, nickname=nickname or sender)


def lobby_with(n: int) -> GameServer:
    """開房者 p0 加上 p1…p(n-1)，共 n 人。"""
    server = new_server()
    for i in range(n):
        join(server, f"p{i}")
    return server


def all_keys(value: object) -> set[str]:
    """payload 裡所有層的 key。"""
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in all_keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in all_keys(v)}
    return set()


def only_rejection(effects: list[Effect]) -> Rejected:
    assert len(effects) == 1 and isinstance(effects[0], Rejected), effects
    return effects[0]


def room_players(effects: list[Effect]) -> list[dict[str, str]]:
    (state,) = [
        e for e in effects if isinstance(e, Broadcast) and e.message_type is MessageType.ROOM_STATE
    ]
    return state.payload["players"]


# ---- 01-01 加入 ----


def test_01_01_join_adds_player_and_syncs_list() -> None:
    server = new_server()
    join(server, OWNER, "Owner")
    effects = join(server, "p1", "Alice")
    assert room_players(effects) == [
        {"id": OWNER, "nickname": "Owner"},
        {"id": "p1", "nickname": "Alice"},
    ]


def test_join_trims_nickname() -> None:
    server = new_server()
    assert room_players(join(server, "p1", "  Bob  ")) == [{"id": "p1", "nickname": "Bob"}]


# ---- 01-02 暱稱重複 ----


def test_01_02_duplicate_nickname_gets_number_and_keeps_ids() -> None:
    server = new_server()
    join(server, "p1", "Alice")
    join(server, "p2", "alice")
    effects = join(server, "p3", "Alice")
    assert room_players(effects) == [
        {"id": "p1", "nickname": "Alice"},
        {"id": "p2", "nickname": "alice (2)"},
        {"id": "p3", "nickname": "Alice (3)"},
    ]


@pytest.mark.parametrize("bad", [None, 123, "", "   ", "x" * 17, "a\nb", "a\x00b"])
def test_bad_nickname_rejected(bad: object) -> None:
    server = new_server()
    rejected = only_rejection(send(server, "p1", MessageType.JOIN_ROOM, nickname=bad))
    assert rejected.reason is RejectReason.BAD_NICKNAME
    assert server.debug_snapshot()["players"] == {}


def test_clean_nickname_allows_chinese_and_16_chars() -> None:
    assert clean_nickname("誰是臥底") == "誰是臥底"
    assert clean_nickname("x" * 16) == "x" * 16


def test_join_twice_rejected() -> None:
    server = new_server()
    join(server, "p1", "Alice")
    assert only_rejection(join(server, "p1", "Bob")).reason is RejectReason.ALREADY_JOINED
    assert server.debug_snapshot()["players"] == {"p1": "Alice"}


# ---- 01-03 / 01-09 開始 ----


@pytest.mark.parametrize("n", [4, 7, 10])
def test_01_03_01_09_owner_starts_with_4_to_10_players(n: int) -> None:
    server = lobby_with(n)
    effects = send(server, OWNER, MessageType.START_GAME)

    snap = server.debug_snapshot()
    assert snap["phase"] is Phase.DEAL
    assert snap["attempt_id"] == 1 and snap["round_no"] == 1
    assert isinstance(snap["match_id"], str) and len(snap["match_id"]) == 16

    sync = [
        e
        for e in effects
        if isinstance(e, Broadcast) and e.message_type is MessageType.ROUND_STATE_SYNC
    ]
    assert len(sync) == 1
    assert sync[0].payload["phase"] == "deal"
    assert sync[0].payload["match_id"] == snap["match_id"]
    assert sync[0].payload["total_rounds"] == 5


def test_match_id_is_reproducible_with_same_seed() -> None:
    a, b = lobby_with(4), lobby_with(4)
    send(a, OWNER, MessageType.START_GAME)
    send(b, OWNER, MessageType.START_GAME)
    assert a.debug_snapshot()["match_id"] == b.debug_snapshot()["match_id"]


def test_start_broadcast_contains_no_secret() -> None:
    server = lobby_with(4)
    for effect in send(server, OWNER, MessageType.START_GAME):
        assert isinstance(effect, Broadcast)
        assert not (all_keys(effect.payload) & {"spy", "role", "answer", "hint", "text"})


# ---- 01-04 人數不足 ----


def test_01_04_three_players_cannot_start() -> None:
    server = lobby_with(3)
    rejected = only_rejection(send(server, OWNER, MessageType.START_GAME))
    assert rejected.reason is RejectReason.NOT_ENOUGH_PLAYERS
    assert server.debug_snapshot()["phase"] is Phase.LOBBY


# ---- 01-05 人數上限 ----


def test_01_05_eleventh_player_rejected() -> None:
    server = lobby_with(MAX_PLAYERS)
    rejected = only_rejection(join(server, "p10"))
    assert rejected.reason is RejectReason.ROOM_FULL
    assert len(server.debug_snapshot()["players"]) == MAX_PLAYERS


def test_room_state_stops_accepting_when_full() -> None:
    server = lobby_with(MAX_PLAYERS - 1)
    (state,) = join(server, "p9")
    assert isinstance(state, Broadcast) and state.payload["accepting"] is False


# ---- 01-06 非開房者 ----


def test_01_06_non_owner_cannot_start() -> None:
    server = lobby_with(4)
    assert (
        only_rejection(send(server, "p1", MessageType.START_GAME)).reason is RejectReason.NOT_OWNER
    )
    assert server.debug_snapshot()["phase"] is Phase.LOBBY


def test_01_06_non_owner_cannot_update_config() -> None:
    server = lobby_with(4)
    rejected = only_rejection(send(server, "p1", MessageType.UPDATE_CONFIG, settings={"rounds": 2}))
    assert rejected.reason is RejectReason.NOT_OWNER
    assert server.debug_snapshot()["settings"].rounds == 5


# ---- 01-07 設定 ----


def test_owner_updates_config_and_everyone_sees_it() -> None:
    server = lobby_with(4)
    (state,) = send(
        server,
        OWNER,
        MessageType.UPDATE_CONFIG,
        settings={"rounds": 2, "phase_seconds": {"drawing": 45}},
    )
    assert isinstance(state, Broadcast) and state.message_type is MessageType.ROOM_STATE
    assert state.payload["settings"]["rounds"] == 2
    assert state.payload["settings"]["phase_seconds"]["drawing"] == 45.0
    assert state.payload["settings"]["phase_seconds"]["voting"] == 30.0  # 沒改的保留


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {"rounds": 0},
        {"rounds": 11},
        {"rounds": True},
        {"rounds": "5"},
        {"max_players": 20},
        {"phase_seconds": {"drawing": 0}},
        {"phase_seconds": {"drawing": 999}},
        {"phase_seconds": {"round_end": 10}},
        {"phase_seconds": {"lobby": 10}},
        {"phase_seconds": {"nope": 10}},
        {"rounds": 3, "phase_seconds": {"drawing": -1}},
    ],
)
def test_01_07_bad_config_rejected_and_unchanged(bad: object) -> None:
    server = lobby_with(4)
    before = server.debug_snapshot()["settings"]
    rejected = only_rejection(send(server, OWNER, MessageType.UPDATE_CONFIG, settings=bad))
    assert rejected.reason is RejectReason.BAD_SETTINGS
    assert server.debug_snapshot()["settings"] == before


def test_config_cannot_change_after_start() -> None:
    server = lobby_with(4)
    send(server, OWNER, MessageType.START_GAME)
    rejected = only_rejection(
        send(server, OWNER, MessageType.UPDATE_CONFIG, settings={"rounds": 2})
    )
    assert rejected.reason is RejectReason.WRONG_PHASE


# ---- 01-08 遊戲中加入 ----


def test_01_08_join_after_start_rejected() -> None:
    server = lobby_with(4)
    send(server, OWNER, MessageType.START_GAME)
    assert only_rejection(join(server, "late")).reason is RejectReason.GAME_STARTED
    assert "late" not in server.debug_snapshot()["players"]


def test_start_twice_rejected() -> None:
    server = lobby_with(4)
    send(server, OWNER, MessageType.START_GAME)
    match_id = server.debug_snapshot()["match_id"]
    assert (
        only_rejection(send(server, OWNER, MessageType.START_GAME)).reason
        is RejectReason.WRONG_PHASE
    )
    assert server.debug_snapshot()["match_id"] == match_id


# ---- 11-01 大廳斷線 ----


def test_11_01_peer_left_in_lobby_removes_player() -> None:
    server = lobby_with(4)
    effects = server.handle(PeerLeft("p2"))
    assert [p["id"] for p in room_players(effects)] == [OWNER, "p1", "p3"]


def test_unknown_peer_left_is_ignored() -> None:
    server = lobby_with(4)
    assert server.handle(PeerLeft("stranger")) == []
    assert len(server.debug_snapshot()["players"]) == 4


# ---- 12-xx 事件驗證 ----


def test_peer_joined_alone_does_not_add_player() -> None:
    server = new_server()
    assert server.handle(PeerJoined("p1")) == []
    assert server.debug_snapshot()["players"] == {}


def test_12_05_not_joined_sender_rejected() -> None:
    server = lobby_with(4)
    rejected = only_rejection(send(server, "stranger", MessageType.START_GAME))
    assert rejected.reason is RejectReason.NOT_JOINED


def test_12_08_server_to_player_message_rejected() -> None:
    server = lobby_with(4)
    rejected = only_rejection(send(server, "p1", MessageType.ROUND_STATE_SYNC, phase="reveal"))
    assert rejected.reason is RejectReason.WRONG_DIRECTION
    assert server.debug_snapshot()["phase"] is Phase.LOBBY


def test_game_action_in_lobby_rejected() -> None:
    server = lobby_with(4)
    rejected = only_rejection(send(server, "p1", MessageType.VOTE, label="D1"))
    assert rejected.reason is RejectReason.WRONG_PHASE


def test_12_10_owner_without_join_cannot_start() -> None:
    """開房者也要先 JOIN_ROOM，和其他玩家走同一套驗證。"""
    server = new_server()
    for i in range(1, 5):
        join(server, f"p{i}")
    assert (
        only_rejection(send(server, OWNER, MessageType.START_GAME)).reason
        is RejectReason.NOT_JOINED
    )


def test_server_refuses_ui_commands() -> None:
    with pytest.raises(TypeError):
        new_server().handle(StartGame())
