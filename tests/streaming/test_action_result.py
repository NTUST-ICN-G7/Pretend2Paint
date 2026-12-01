"""ACTION_RESULT（DESIGN.md 7.3 / Q-12，待核准）：房主單播給送出者的操作回執。"""

import unittest

from pretend2paint.streaming import PacketType, StreamManager, StreamPacket, StreamPacketDecoder
from pretend2paint.streaming.protocol import BROADCAST_TYPES, payload_error

OK = {"req": 3, "action": "vote", "accepted": True, "reason": None, "attempt_id": 2}
REJECTED = {
    "req": 4,
    "action": "join_room",
    "accepted": False,
    "reason": "room_full",
    "attempt_id": None,
}


class FakePool:
    def __init__(self):
        self.sent = []
        self.broadcasted = []

    def send_many(self, peer_ids, data):
        self.sent.append((list(peer_ids), data))

    def broadcast(self, data):
        self.broadcasted.append(data)


def decode(data):
    decoder = StreamPacketDecoder()
    decoder.feed_data(data)
    (packet,) = decoder.parse_packets()
    return packet


class TestActionResult(unittest.TestCase):
    def setUp(self):
        self.pool = FakePool()
        self.manager = StreamManager(self.pool)

    def deliver(self, payload):
        got = []
        manager = StreamManager(self.pool)
        manager.register_handler(PacketType.ACTION_RESULT, lambda peer, body: got.append(body))
        manager.handle_incoming_data("host", StreamPacket.encode(PacketType.ACTION_RESULT, payload))
        return got

    def test_packet_number_is_next_free(self):
        self.assertEqual(PacketType.ACTION_RESULT, 0x15)

    def test_unicast_only_and_single_recipient(self):
        self.assertNotIn(PacketType.ACTION_RESULT, BROADCAST_TYPES)
        with self.assertRaises(ValueError):
            self.manager.send_action_result(["a", "b"], **OK)
        with self.assertRaises(ValueError):
            self.manager.send_action_result([], **OK)
        self.assertEqual(self.pool.sent, [])

    def test_accepted_and_rejected_round_trip(self):
        self.manager.send_action_result(["p1"], **OK)
        self.manager.send_action_result(["p2"], **REJECTED)
        (peers1, data1), (peers2, data2) = self.pool.sent
        self.assertEqual((peers1, peers2), (["p1"], ["p2"]))
        self.assertEqual(decode(data1), (PacketType.ACTION_RESULT, OK))
        self.assertEqual(decode(data2), (PacketType.ACTION_RESULT, REJECTED))
        self.assertEqual(self.deliver(OK), [OK])
        self.assertEqual(self.deliver(REJECTED), [REJECTED])

    def test_lobby_operations_have_null_attempt_id(self):
        self.manager.send_action_result(["p1"], req=1, action="join_room", accepted=True)
        self.assertIsNone(decode(self.pool.sent[0][1])[1]["attempt_id"])

    def test_bad_payloads_are_dropped_and_not_sent(self):
        bad = [
            OK | {"req": 0},
            OK | {"req": True},
            OK | {"req": "3"},
            OK | {"action": ""},
            OK | {"action": 1},
            OK | {"accepted": 1},
            OK | {"accepted": True, "reason": "room_full"},  # 接受時不能有原因
            REJECTED | {"reason": None},  # 拒絕時一定要有原因
            REJECTED | {"reason": ""},
            REJECTED | {"reason": 5},
            OK | {"attempt_id": "2"},
            OK | {"attempt_id": True},
            OK | {"match_id": "m1"},  # DESIGN 7.3 沒有這個欄位
            {k: v for k, v in OK.items() if k != "reason"},
        ]
        for payload in bad:
            with self.subTest(payload=payload):
                self.assertIsNotNone(payload_error(PacketType.ACTION_RESULT, payload))
                self.assertEqual(self.deliver(payload), [])
        with self.assertRaises(ValueError):
            self.manager.send_action_result(["p1"], req=0, action="vote", accepted=True)
        with self.assertRaises(ValueError):
            self.manager.send_action_result(["p1"], req=1, action="vote", accepted=False)
        self.assertEqual(self.pool.sent, [])


if __name__ == "__main__":
    unittest.main()
