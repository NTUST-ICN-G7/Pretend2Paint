"""大廳封包、結算驗證，以及房主的本機／TCP 收發。"""

import asyncio
from unittest.mock import Mock

import pytest

from pretend2paint.p2p import ConnectionPool, PeerNotConnectedError
from pretend2paint.streaming import STREAM_PROTOCOL_VERSION, StreamManager, StreamPacket
from pretend2paint.streaming import PacketType as T

PLAYERS = [{"id": "host", "nickname": "房主"}]
SETTINGS = {"rounds": 5, "phase_seconds": {"deal": 5, "review": 5.0}}
VERSION = {"protocol_version": STREAM_PROTOCOL_VERSION}
ROOM = {"owner": "host", "accepting": True, "players": PLAYERS, "settings": SETTINGS} | VERSION
GAME = {"match_id": "m", "attempt_id": 1}
DEAL = GAME | {"text": "水果", "role": "spy"}
ROUND = {
    "phase": "deal",
    "match_id": "m",
    "attempt_id": 1,
    "round_no": 1,
    "total_rounds": 5,
    "seconds_left": 5.0,
}


@pytest.mark.parametrize(
    "method,args",
    [
        ("send_join_room", ("A",)),
        ("send_update_config", (SETTINGS,)),
        ("send_start_game", ()),
    ],
)
def test_lobby_commands_require_one_server(method, args):
    pool = Mock()
    send = getattr(StreamManager(pool), method)
    for targets in ([], ["one", "two"]):
        with pytest.raises(ValueError):
            send(targets, *args)
    pool.send_many.assert_not_called()


@pytest.mark.parametrize(
    "packet,valid,invalid",
    [
        (T.JOIN_ROOM, {"nickname": "A"}, {"nickname": 1}),
        (T.UPDATE_CONFIG, {"settings": {}}, {"settings": {"rounds": True}}),
        (T.START_GAME, {}, {"target": "bob"}),
        (T.ROOM_STATE, ROOM, ROOM | {"players": [PLAYERS[0] | {"role": "spy"}]}),
        (T.ROOM_STATE, ROOM, ROOM | {"settings": SETTINGS | {"answer": "秘密"}}),
        (T.ROOM_STATE, ROOM, ROOM | {"settings": {"phase_seconds": {"hint": 10}}}),
        (T.ROOM_STATE, ROOM, ROOM | {"accepting": 1}),
        (T.ROUND_STATE_SYNC, ROUND, ROUND | {"state": "drawing"}),
        (T.ROUND_STATE_SYNC, ROUND, ROUND | {"seconds_left": True}),
        (T.ROUND_STATE_SYNC, ROUND, {"phase": "deal"}),
        (T.DEAL_WORD, DEAL, DEAL | {"role": "invalid"}),
    ],
)
def test_receiver_drops_bad_payload_then_delivers_good(packet, valid, invalid):
    manager = StreamManager(Mock())
    handler = Mock()
    manager.register_handler(packet, handler)
    manager.handle_incoming_data(
        "host", StreamPacket.encode(packet, invalid) + StreamPacket.encode(packet, valid)
    )
    handler.assert_called_once_with("host", valid)


def test_room_announcement_checks_sender_and_refuses_private_fields():
    pool = Mock()
    manager = StreamManager(pool)
    handler = Mock()
    manager.register_handler(T.ROOM_STATE, handler)
    manager.handle_incoming_data("other", StreamPacket.encode(T.ROOM_STATE, ROOM))
    handler.assert_not_called()
    with pytest.raises(ValueError):
        manager.broadcast_room_state(**(ROOM | {"settings": {"hint": "secret"}}))
    pool.broadcast.assert_not_called()


@pytest.mark.parametrize(
    "changes",
    [
        {"scores": {"bob": True}},
        {"scores": []},
        {"removed_players": [7]},
        {"violations": [None]},
        {"violations": [{"player_id": "a", "name": "A", "strikes": True, "penalty": -15}]},
        {"drawings": [{}]},
        {"drawings": [{"drawing_index": 1, "author_name": "A", "votes": False}]},
    ],
)
def test_round_result_types_checked_before_sending_and_dispatch(changes):
    payload = (
        dict(
            spy="bob",
            answer="西瓜",
            scores={},
            outcome="caught",
            hint="水果",
            spy_guess=None,
            guess_correct=None,
            drawings=[],
            violations=[],
            removed_players=[],
        )
        | changes
    )
    pool, handler = Mock(), Mock()
    manager = StreamManager(pool)
    manager.register_handler(T.ROUND_RESULT, handler)
    with pytest.raises(ValueError):
        manager.broadcast_round_result(**payload)
    manager.handle_incoming_data("host", StreamPacket.encode(T.ROUND_RESULT, payload))
    handler.assert_not_called()
    pool.broadcast.assert_not_called()


def test_legacy_results_validate_fields_as_well():
    pool = Mock()
    manager = StreamManager(pool)
    handler = Mock()
    manager.register_handler(T.ROUND_RESULT, handler)
    with pytest.raises(ValueError):
        manager.broadcast_round_result("spy", 1, {})
    manager.handle_incoming_data(
        "host", StreamPacket.encode(T.ROUND_RESULT, {"spy": 1, "answer": "x", "scores": {}})
    )
    handler.assert_not_called()
    pool.broadcast.assert_not_called()


def test_lobby_over_tcp_and_local_delivery():
    async def scenario():
        ids = ["host", "p2", "p3", "p4"]
        pools = [ConnectionPool(pid, host="127.0.0.1", discovery=False) for pid in ids]
        managers = [StreamManager(pool, local_peer_id=pool.peer_id) for pool in pools]
        host = managers[0]
        inbox = [asyncio.Queue() for _ in ids]
        for pool, manager, queue in zip(pools, managers, inbox, strict=True):
            pool.add_data_handler(manager.handle_incoming_data)
            pool.add_peer_left_handler(manager.remove_peer)
            for kind in (
                T.JOIN_ROOM,
                T.ROOM_STATE,
                T.UPDATE_CONFIG,
                T.START_GAME,
                T.ROUND_STATE_SYNC,
                T.DEAL_WORD,
                T.VOTE,
            ):
                manager.register_handler(
                    kind, lambda peer, body, k=kind, q=queue: q.put_nowait((k, peer, body))
                )
        try:
            for pool in pools:
                await pool.start()
            for pool in pools[1:]:
                await pool.connect("127.0.0.1", pools[0].listen_port)
            for pid, manager in zip(ids, managers, strict=True):
                manager.send_join_room(["host"], pid)
                assert await inbox[0].get() == (T.JOIN_ROOM, pid, {"nickname": pid} | VERSION)
            roster = [{"id": pid, "nickname": pid} for pid in ids]
            host.send_update_config(["host"], SETTINGS)
            assert await inbox[0].get() == (T.UPDATE_CONFIG, "host", {"settings": SETTINGS})
            host.broadcast_room_state("host", True, roster, SETTINGS)
            for queue in inbox:
                assert await queue.get() == (T.ROOM_STATE, "host", ROOM | {"players": roster})
            host.send_start_game(["host"])
            assert await inbox[0].get() == (T.START_GAME, "host", {})
            host.broadcast_round_progress(**ROUND)
            for queue in inbox:
                assert await queue.get() == (T.ROUND_STATE_SYNC, "host", ROUND | {"state": "deal"})
            host.send_deal_word(["host"], "水果", role="spy", **GAME)
            assert inbox[0].empty()  # local handler runs after the sending call returns
            assert await inbox[0].get() == (T.DEAL_WORD, "host", DEAL)
            with pytest.raises(PeerNotConnectedError):
                host.send_vote(["host", "missing"], "D2", **GAME)
            await asyncio.sleep(0)
            assert all(queue.empty() for queue in inbox)
        finally:
            for pool in pools:
                await pool.stop()

    asyncio.run(asyncio.wait_for(scenario(), timeout=5))
