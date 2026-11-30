"""Core B integration checks against the merged lobby and Streaming modules."""

import asyncio
from collections import Counter
from random import Random
from unittest.mock import Mock

import pytest

from pretend2paint.common.types import BLANK_DRAWING, Drawing, Phase, Stroke
from pretend2paint.core import flow
from pretend2paint.core.part_b import RoundProgress, WordCard, deal_words
from pretend2paint.core.part_b.v53 import complete_drawings
from pretend2paint.core.part_b.v53.demo_rounds import settle_void_disconnect
from pretend2paint.p2p import ConnectionPool
from pretend2paint.streaming import PacketType, StreamManager, StreamPacket

IDS = ("host", "p2", "p3", "p4")
HOST = IDS[0]
CLIENT_ACTIONS = {"JOIN_ROOM", "UPDATE_CONFIG", "START_GAME"}
SERVER_UPDATES = {"ROOM_STATE", "ROUND_STATE_SYNC"}


async def _run_lobby_and_private_deal(player_count, host_is_spy):
    player_ids = (HOST, *(f"p{number}" for number in range(2, player_count + 1)))
    server = flow.GameServer(HOST, Random(14))
    engines = {pid: flow.PlayerEngine(pid, server_id=HOST) for pid in player_ids}
    pools = {pid: ConnectionPool(pid, host="127.0.0.1", discovery=False) for pid in player_ids}
    streams = {pid: StreamManager(pool, local_peer_id=pid) for pid, pool in pools.items()}
    traffic = asyncio.Queue()
    deliveries = Counter()
    deals = {}
    round_sync = {}
    rejections = []

    def dispatch(pid, effects):
        stream = streams[pid]
        for effect in effects:
            if isinstance(effect, flow.Unicast):
                destinations = [effect.to]
                match effect.message_type:
                    case flow.MessageType.JOIN_ROOM:
                        stream.send_join_room(destinations, effect.payload["nickname"])
                    case flow.MessageType.UPDATE_CONFIG:
                        stream.send_update_config(destinations, effect.payload["settings"])
                    case flow.MessageType.START_GAME:
                        stream.send_start_game(destinations)
                    case _:
                        raise AssertionError(effect)
            elif isinstance(effect, flow.Broadcast):
                assert pid == HOST
                match effect.message_type:
                    case flow.MessageType.ROOM_STATE:
                        stream.broadcast_room_state(**effect.payload)
                    case flow.MessageType.ROUND_STATE_SYNC:
                        stream.broadcast_round_progress(**effect.payload)
                    case _:
                        raise AssertionError(effect)
            elif isinstance(effect, flow.Rejected):
                assert pid == HOST
                rejections.append(effect)

    async def pump_until(predicate):
        while not predicate():
            destination, kind, sender, body = await traffic.get()
            deliveries[destination, kind, sender] += 1
            if kind == "DEAL_WORD":
                assert destination not in deals
                deals[destination] = body
                continue
            if kind == "ROUND_STATE_SYNC":
                round_sync.update(body)
            event = flow.MessageReceived(sender, flow.MessageType[kind], body)
            if kind in CLIENT_ACTIONS:
                assert destination == HOST
                dispatch(HOST, server.handle(event))
            else:
                assert sender == HOST
                dispatch(destination, engines[destination].handle(event))

    try:
        for pid, pool in pools.items():
            manager = streams[pid]
            pool.add_data_handler(manager.handle_incoming_data)
            pool.add_peer_left_handler(manager.remove_peer)
            for name in CLIENT_ACTIONS | SERVER_UPDATES | {"DEAL_WORD"}:
                manager.register_handler(
                    PacketType[name],
                    lambda sender, body, pid=pid, name=name: traffic.put_nowait(
                        (pid, name, sender, body)
                    ),
                )
            await pool.start()
        for pid in player_ids[1:]:
            await pools[pid].connect("127.0.0.1", pools[HOST].listen_port)

        for size, pid in enumerate(player_ids, 1):
            dispatch(pid, engines[pid].handle(flow.JoinRoom("同名")))
            await pump_until(
                lambda size=size: all(
                    len(engine.view().players) == size for engine in engines.values()
                )
            )
        expected_names = ["同名", *(f"同名 ({number})" for number in range(2, player_count + 1))]
        for engine in engines.values():
            assert [player.nickname for player in engine.view().players] == expected_names

        dispatch(HOST, engines[HOST].handle(flow.UpdateConfig({"rounds": 3})))
        await pump_until(
            lambda: all(engine.view().settings["rounds"] == 3 for engine in engines.values())
        )
        dispatch(HOST, engines[HOST].handle(flow.StartGame()))
        await pump_until(
            lambda: all(engine.view().phase is Phase.DEAL for engine in engines.values())
        )
        for engine in engines.values():
            assert (
                engine.view().attempt_id,
                engine.view().round_no,
                engine.view().total_rounds,
            ) == (1, 1, 3)
        assert all(deliveries[HOST, "JOIN_ROOM", player] == 1 for player in player_ids)
        assert deliveries[HOST, "UPDATE_CONFIG", HOST] == 1
        assert deliveries[HOST, "START_GAME", HOST] == 1
        assert all(deliveries[pid, "ROUND_STATE_SYNC", HOST] == 1 for pid in player_ids)
        assert not rejections

        # Exercise a retry over the host loopback even if the UI would suppress it.
        streams[HOST].send_start_game([HOST])
        await pump_until(lambda: bool(rejections))
        assert [effect.reason for effect in rejections] == [flow.RejectReason.WRONG_PHASE]
        assert deliveries[HOST, "START_GAME", HOST] == 2

        # Core A's current flow.GameServer ends at phase sync. Exercise the separate
        # Core B deal-to-Streaming port without pretending that A calls it yet.
        spy_id = HOST if host_is_spy else player_ids[-1]
        expected_deals = deal_words(player_ids, spy_id, WordCard("西瓜", "兩字水果"))
        identity = {"match_id": round_sync["match_id"], "attempt_id": round_sync["attempt_id"]}
        for pid, deal in expected_deals.items():
            streams[HOST].send_deal_word([pid], deal.text, role=deal.role, **identity)
        # A follow-up sync acts as a FIFO barrier after each private send.
        round_sync.pop("state")
        streams[HOST].broadcast_round_progress(**round_sync)
        await pump_until(
            lambda: all(deliveries[pid, "ROUND_STATE_SYNC", HOST] == 2 for pid in player_ids)
        )
        assert deals == {
            pid: {**identity, "text": deal.text, "role": deal.role.value}
            for pid, deal in expected_deals.items()
        }
        assert deals[spy_id] == {**identity, "text": "兩字水果", "role": "spy"}
        assert all(
            deal == {**identity, "text": "西瓜", "role": "civilian"}
            for pid, deal in deals.items()
            if pid != spy_id
        )
        assert all(deliveries[pid, "DEAL_WORD", HOST] == 1 for pid in player_ids)
        assert [effect.reason for effect in rejections] == [flow.RejectReason.WRONG_PHASE]
        assert traffic.empty()
    finally:
        for pool in pools.values():
            await pool.stop()


@pytest.mark.parametrize("player_count", [4, 7, 10])
@pytest.mark.parametrize("host_is_spy", [True, False], ids=["host-spy", "remote-spy"])
def test_lobby_and_private_deal_over_localhost_connections(player_count, host_is_spy):
    asyncio.run(
        asyncio.wait_for(_run_lobby_and_private_deal(player_count, host_is_spy), timeout=10)
    )


def test_core_a_codec_and_core_b_drawing_completion_share_one_model():
    source = Drawing((Stroke("#123456", 0.01, ((0.0, 0.0), (1.0, 1.0))),))
    decoded = flow.drawing_from_payload(flow.drawing_to_payload(source))
    drawings = complete_drawings(IDS, {IDS[0]: decoded})
    assert drawings[IDS[0]] == source
    assert all(drawings[pid] is BLANK_DRAWING for pid in IDS[1:])


def test_ten_full_size_drawings_fit_in_one_gallery_packet():
    # Use long decimal encodings with the current Core codec's limits of
    # 500 strokes and 5,000 points per drawing.
    coordinate = 1.2345678901234567e-307
    stroke = Stroke("#123456", coordinate, ((coordinate, coordinate),) * 10)
    source = Drawing((stroke,) * 500)
    drawing = flow.drawing_to_payload(source)
    assert flow.drawing_from_payload(drawing) == source
    labels = [f"D{number}" for number in range(1, 11)]
    payload = {
        "match_id": "demo-gallery",
        "attempt_id": 1,
        "items": [{"label": label, "drawing": drawing} for label in labels],
        "safe_label": labels[1],
        "options": labels[2:],
    }
    stream = StreamManager(Mock())
    gallery = Mock()
    stream.register_handler(PacketType.GALLERY, gallery)

    packet = StreamPacket.encode(PacketType.GALLERY, payload)
    stream.handle_incoming_data(HOST, packet)

    gallery.assert_called_once_with(HOST, payload)


def test_current_streaming_accepts_lobby_and_demo_disconnect_result():
    stream = StreamManager(Mock())
    lobby = Mock()
    settlement = Mock()
    stream.register_handler(PacketType.START_GAME, lobby)
    stream.register_handler(PacketType.ROUND_RESULT, settlement)

    result = settle_void_disconnect(
        progress=RoundProgress(3).begin_attempt(), players=IDS, spy_history={}
    )
    payload = {
        "match_id": "demo",
        "attempt_id": 1,
        "outcome": "void",
        "void_reason": "disconnect",
        "scores": dict.fromkeys(IDS, 2),
        "deltas": dict(result.delta),
        "completed_rounds": result.progress.completed_rounds,
        "violations": [],
        "removed_players": [],
    }
    stream.handle_incoming_data("host", StreamPacket.encode(PacketType.START_GAME, {}))
    stream.handle_incoming_data("host", StreamPacket.encode(PacketType.ROUND_RESULT, payload))
    lobby.assert_called_once_with("host", {})
    settlement.assert_called_once_with("host", payload)
