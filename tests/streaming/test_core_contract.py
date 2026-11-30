"""與 Core 的對接契約（Issue #37）：協定版本、操作編號 req、投票／結束欄位、畫廊大小。"""

import unittest

from pretend2paint.streaming import (
    MAX_PAYLOAD_SIZE,
    STREAM_PROTOCOL_VERSION,
    PacketType,
    StreamManager,
    StreamPacket,
)
from pretend2paint.streaming.protocol import (
    GAME_OVER_REASONS,
    REQ_TYPES,
    VOTE_RESULT_STATUSES,
)

GAME = {"match_id": "m1", "attempt_id": 1}
DRAWING = {"strokes": []}
SETTINGS = {"rounds": 3}
ROOM = {"owner": "host", "accepting": True, "players": [], "settings": SETTINGS}

# 玩家 → 伺服器、可以帶 req 的封包，各一份合法的範例
REQ_SAMPLES = {
    PacketType.JOIN_ROOM: {"nickname": "A"},
    PacketType.UPDATE_CONFIG: {"settings": SETTINGS},
    PacketType.START_GAME: {},
    PacketType.NEXT_ROUND: GAME,
    PacketType.CANVAS_SNAPSHOT: GAME | {"drawing": DRAWING},
    PacketType.REVIEW_FLAG: GAME | {"label": "D1"},
    PacketType.VOTE: GAME | {"label": "D1"},
    PacketType.SPY_GUESS: GAME | {"text": "西瓜"},
}
BAD_INTS = (0, -1, True, False, "1", 1.5, None)


class FakePool:
    def __init__(self):
        self.sent = []  # (peers, bytes)
        self.broadcasted = []

    def send_many(self, peer_ids, data):
        self.sent.append((list(peer_ids), data))

    def broadcast(self, data):
        self.broadcasted.append(data)


def decode(data: bytes):
    """回傳 (packet_type, payload)。"""
    from pretend2paint.streaming import StreamPacketDecoder

    decoder = StreamPacketDecoder()
    decoder.feed_data(data)
    (packet,) = decoder.parse_packets()
    return packet


class ReceiveMixin:
    def setUp(self):
        self.pool = FakePool()
        self.manager = StreamManager(self.pool)

    def deliver(self, packet_type, payload, sender="peer"):
        """把封包交給接收端，回傳被分發給 handler 的 payload 清單。

        ``ROOM_STATE`` 會核對 ``owner`` 與實際傳送者，所以那類要用 ``sender="host"``。
        """
        got = []
        manager = StreamManager(self.pool)
        manager.register_handler(packet_type, lambda peer, body: got.append(body))
        manager.handle_incoming_data(sender, StreamPacket.encode(packet_type, payload))
        return got


class TestProtocolVersion(ReceiveMixin, unittest.TestCase):
    def test_constant_is_a_positive_int(self):
        self.assertIs(type(STREAM_PROTOCOL_VERSION), int)
        self.assertGreaterEqual(STREAM_PROTOCOL_VERSION, 1)

    def test_join_room_carries_version_by_default(self):
        self.manager.send_join_room(["host"], "A")
        ((peers, data),) = self.pool.sent
        self.assertEqual(peers, ["host"])
        self.assertEqual(
            decode(data),
            (PacketType.JOIN_ROOM, {"nickname": "A", "protocol_version": STREAM_PROTOCOL_VERSION}),
        )

    def test_version_can_be_overridden_for_mismatch_tests(self):
        self.manager.send_join_room(["host"], "A", protocol_version=99)
        self.assertEqual(decode(self.pool.sent[0][1])[1]["protocol_version"], 99)

    def test_room_state_carries_the_hosts_version(self):
        self.manager.broadcast_room_state("host", True, [], SETTINGS)
        self.assertEqual(
            decode(self.pool.broadcasted[0]),
            (PacketType.ROOM_STATE, ROOM | {"protocol_version": STREAM_PROTOCOL_VERSION}),
        )
        self.manager.broadcast_room_state("host", True, [], SETTINGS, protocol_version=7)
        self.assertEqual(decode(self.pool.broadcasted[1])[1]["protocol_version"], 7)

    def test_missing_version_is_still_delivered_so_core_can_reject_it(self):
        """沒帶版本的 JOIN_ROOM／ROOM_STATE 要交給 Core，Core 才能回「版本不同」。"""
        self.assertEqual(self.deliver(PacketType.JOIN_ROOM, {"nickname": "A"}), [{"nickname": "A"}])
        self.assertEqual(self.deliver(PacketType.ROOM_STATE, ROOM, "host"), [ROOM])

    def test_a_different_version_number_is_still_delivered(self):
        """比對版本是 Core 的工作；streaming 只檢查型別。"""
        payload = {"nickname": "A", "protocol_version": 99}
        self.assertEqual(self.deliver(PacketType.JOIN_ROOM, payload), [payload])

    def test_non_integer_version_is_dropped(self):
        for bad in ("1", True, 1.5, None, [1]):
            with self.subTest(version=bad):
                self.assertEqual(
                    self.deliver(PacketType.JOIN_ROOM, {"nickname": "A", "protocol_version": bad}),
                    [],
                )
                self.assertEqual(
                    self.deliver(PacketType.ROOM_STATE, ROOM | {"protocol_version": bad}, "host"),
                    [],
                )

    def test_other_extra_lobby_fields_are_still_dropped(self):
        self.assertEqual(self.deliver(PacketType.JOIN_ROOM, {"nickname": "A", "role": "spy"}), [])
        self.assertEqual(self.deliver(PacketType.ROOM_STATE, ROOM | {"req": 1}, "host"), [])


class TestReq(ReceiveMixin, unittest.TestCase):
    def test_every_player_operation_accepts_an_optional_req(self):
        self.assertEqual(set(REQ_SAMPLES), set(REQ_TYPES))
        for packet_type, base in REQ_SAMPLES.items():
            with self.subTest(packet=packet_type.name):
                self.assertEqual(self.deliver(packet_type, base), [base])
                with_req = base | {"req": 3}
                self.assertEqual(self.deliver(packet_type, with_req), [with_req])

    def test_invalid_req_is_dropped(self):
        for packet_type, base in REQ_SAMPLES.items():
            for bad in BAD_INTS:
                with self.subTest(packet=packet_type.name, req=bad):
                    self.assertEqual(self.deliver(packet_type, base | {"req": bad}), [])

    def test_anonymous_packets_still_reject_extra_fields_including_req(self):
        samples = {
            PacketType.SPY_REFERENCE: GAME | {"drawing": DRAWING},
            PacketType.GALLERY: GAME | {"items": [], "safe_label": None, "options": []},
            PacketType.SPY_GALLERY: GAME | {"items": []},
        }
        for packet_type, base in samples.items():
            with self.subTest(packet=packet_type.name):
                self.assertEqual(self.deliver(packet_type, base), [base])
                self.assertEqual(self.deliver(packet_type, base | {"req": 1}), [])

    def test_send_methods_add_req_only_when_given(self):
        m, pool = self.manager, self.pool
        m.send_update_config(["host"], SETTINGS, req=2)
        m.send_start_game(["host"], req=3)
        m.send_next_round(["host"], req=4, **GAME)
        m.send_canvas_snapshot(["host"], DRAWING, req=5, **GAME)
        m.send_review_flag(["host"], "D1", req=6, **GAME)
        m.send_vote(["host"], None, req=7, **GAME)
        m.send_spy_guess(["host"], "西瓜", req=8, **GAME)
        m.send_join_room(["host"], "A", req=9)
        reqs = [decode(data)[1]["req"] for _, data in pool.sent]
        self.assertEqual(reqs, [2, 3, 4, 5, 6, 7, 8, 9])

        pool.sent.clear()
        m.send_start_game(["host"])
        m.send_vote(["host"], "D1", **GAME)
        self.assertEqual(decode(pool.sent[0][1])[1], {})
        self.assertNotIn("req", decode(pool.sent[1][1])[1])

    def test_invalid_req_raises_before_sending(self):
        for bad in BAD_INTS[:-1]:  # None 代表「不帶 req」
            with self.subTest(req=bad), self.assertRaises(ValueError):
                self.manager.send_vote(["host"], "D1", req=bad, **GAME)  # type: ignore[arg-type]
        self.assertEqual(self.pool.sent, [])


class TestVoteResultAndGameOver(ReceiveMixin, unittest.TestCase):
    def test_vote_result_statuses_match_core_b(self):
        self.assertEqual(VOTE_RESULT_STATUSES, ("spy_escaped", "spy_caught", "tie"))

    def test_every_listed_status_is_delivered_and_sent(self):
        for status in VOTE_RESULT_STATUSES:
            with self.subTest(status=status):
                payload = GAME | {"status": status}
                self.assertEqual(self.deliver(PacketType.VOTE_RESULT, payload), [payload])
                self.manager.broadcast_vote_result(status=status, **GAME)
        self.assertEqual(len(self.pool.broadcasted), len(VOTE_RESULT_STATUSES))

    def test_other_statuses_are_dropped_and_not_sent(self):
        # 大寫的舊列舉值與 NO_VOTES 要由 Core 在邊界轉換（沒有有效票 → tie），不能直接送出
        bad_statuses = ("SPY_CAUGHT", "SPY_ESCAPED", "TIE", "NO_VOTES", "no_votes", "done", "", 1)
        for bad in (*bad_statuses, None):
            with self.subTest(status=bad):
                self.assertEqual(self.deliver(PacketType.VOTE_RESULT, GAME | {"status": bad}), [])
                with self.assertRaises(ValueError):
                    self.manager.broadcast_vote_result(status=bad, **GAME)  # type: ignore[arg-type]
        self.assertEqual(self.pool.broadcasted, [])

    def test_game_over_reasons_match_core(self):
        self.assertEqual(GAME_OVER_REASONS, ("finished", "host_left", "not_enough_players"))
        for reason in GAME_OVER_REASONS:
            with self.subTest(reason=reason):
                payload = {"reason": reason, "ranking": [["a", 10, 1]]}
                self.assertEqual(self.deliver(PacketType.GAME_OVER, payload), [payload])
                self.manager.broadcast_game_over(reason=reason, ranking=[["a", 10, 1]])

    def test_game_over_rejects_unknown_reason_or_bad_ranking(self):
        for payload in (
            {"reason": "quit", "ranking": []},
            {"reason": "FINISHED", "ranking": []},
            {"reason": 1, "ranking": []},
            {"reason": "finished", "ranking": "a"},
            {"reason": "finished", "ranking": {"a": 1}},
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.deliver(PacketType.GAME_OVER, payload), [])
        with self.assertRaises(ValueError):
            self.manager.broadcast_game_over(reason="quit", ranking=[])


class TestGalleryOptions(ReceiveMixin, unittest.TestCase):
    ITEMS = [{"label": "D1", "drawing": DRAWING}, {"label": "D2", "drawing": DRAWING}]

    def gallery(self, **changes):
        return GAME | {"items": self.ITEMS, "safe_label": None, "options": ["D2"]} | changes

    def test_options_are_unique_item_labels(self):
        for options in ([], ["D1"], ["D2", "D1"]):
            with self.subTest(options=options):
                payload = self.gallery(options=options)
                self.assertEqual(self.deliver(PacketType.GALLERY, payload), [payload])

    def test_bad_options_are_dropped(self):
        for options in (["D3"], ["D1", "D1"], [1], [None], "D1", {"D1": 1}, ["D1", "D9"]):
            with self.subTest(options=options):
                payload = self.gallery(options=options)
                self.assertEqual(self.deliver(PacketType.GALLERY, payload), [])

    def test_bad_options_raise_when_sending(self):
        with self.assertRaises(ValueError):
            self.manager.send_gallery(["p"], self.ITEMS, safe_label=None, options=["D9"], **GAME)
        self.assertEqual(self.pool.sent, [])

    def test_duplicate_item_labels_are_dropped(self):
        dup = [{"label": "D1", "drawing": DRAWING}, {"label": "D1", "drawing": DRAWING}]
        self.assertEqual(self.deliver(PacketType.GALLERY, self.gallery(items=dup, options=[])), [])
        spy = GAME | {"items": dup}
        self.assertEqual(self.deliver(PacketType.SPY_GALLERY, spy), [])
        ok = GAME | {"items": self.ITEMS}
        self.assertEqual(self.deliver(PacketType.SPY_GALLERY, ok), [ok])


def _worst_case_drawing():
    """Core 的 drawing_codec 上限：500 筆畫、合計 5000 點；用最長的浮點數表示法。"""
    tiny = 1.1102230246251565e-16  # repr 有 22 個字元，是 0～1 之間最長的那一類
    stroke = {"color": "#ABCDEF", "width": tiny, "points": [[tiny, tiny]] * 10}
    return {"strokes": [dict(stroke) for _ in range(500)]}


class TestPayloadSize(unittest.TestCase):
    """10 人的完整畫廊要能放進單一封包（Core B 實測 2.94 MB；上限 4 MiB）。"""

    LIMIT = 0.75  # 超過上限的 75% 就代表 Core 的畫作上限變大了，要重新評估拆包

    def test_worst_case_gallery_fits_in_one_packet(self):
        items = [{"label": f"D{i}", "drawing": _worst_case_drawing()} for i in range(1, 11)]
        options = [item["label"] for item in items]
        payload = GAME | {"items": items, "safe_label": None, "options": options}
        size = len(StreamPacket.encode(PacketType.GALLERY, payload)) - 7
        self.assertLess(size, MAX_PAYLOAD_SIZE)
        self.assertLess(size, MAX_PAYLOAD_SIZE * self.LIMIT, f"{size} bytes")

    def test_worst_case_round_result_fits_in_one_packet(self):
        players = [f"p{i}" for i in range(10)]
        payload = {
            "outcome": "caught",
            "spy": "p0",
            "answer": "西瓜",
            "hint": "兩個字的水果",
            "spy_guess": None,
            "guess_correct": None,
            "drawings": [
                {
                    "drawing_index": i,
                    "author_name": players[i],
                    "votes": 0,
                    "drawing": _worst_case_drawing(),
                    "flagged": False,
                }
                for i in range(10)
            ],
            "scores": dict.fromkeys(players, 0),
            "violations": [],
            "removed_players": [],
            "void_reason": None,
            "deltas": dict.fromkeys(players, 0),
            "completed_rounds": 1,
        } | GAME
        size = len(StreamPacket.encode(PacketType.ROUND_RESULT, payload)) - 7
        self.assertLess(size, MAX_PAYLOAD_SIZE * self.LIMIT, f"{size} bytes")


if __name__ == "__main__":
    unittest.main()
