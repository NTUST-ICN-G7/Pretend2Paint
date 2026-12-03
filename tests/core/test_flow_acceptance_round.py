"""Drive the referee's event queue across the commit boundary using blank fixtures."""

from random import Random

import pytest

from pretend2paint.common.types import Drawing, Phase, Stroke
from pretend2paint.core import rules
from pretend2paint.core.flow import (
    Broadcast,
    CancelTimer,
    GameServer,
    MessageReceived,
    MessageType,
    PeerLeft,
    Rejected,
    RejectReason,
    StartTimer,
    TimerFired,
    Unicast,
    drawing_to_payload,
)


def sample_server(monkeypatch):
    words = rules.WordBank([rules.WordCard("cat", "animal"), rules.WordCard("pine", "plant")])
    server = GameServer("host", Random(123), words=words, protocol_version=1)
    assert isinstance(
        server.handle(
            MessageReceived(
                "bad", MessageType.JOIN_ROOM, {"nickname": "bad", "protocol_version": 2}
            )
        )[0],
        Rejected,
    )
    for pid in ("host", "a", "b", "c", "d"):
        server.handle(
            MessageReceived(pid, MessageType.JOIN_ROOM, {"nickname": pid, "protocol_version": 1})
        )
    server.handle(MessageReceived("host", MessageType.START_GAME, {}))
    monkeypatch.setattr(
        server, "_gallery_permitted", lambda: all(d == Drawing() for d in server._drawings.values())
    )
    return server


def tick(server):
    return server.handle(TimerFired(server._timer))


def submit(server, sender, kind, **payload):
    return server.handle(MessageReceived(sender, kind, {**server._identity(), **payload}))


@pytest.mark.parametrize(
    "phase", [Phase.DEAL, Phase.DRAWING, Phase.SPY_ACTION, Phase.VOTING, Phase.SPY_GUESS]
)
def test_disconnect_before_commit_voids_once_and_retries_same_display_round(phase, monkeypatch):
    server = sample_server(monkeypatch)
    while server._phase != phase:
        tick(server)
    old_timer = server._timer
    old_word = server._card.answer
    effects = server.handle(PeerLeft("b"))
    (result,) = [
        e
        for e in effects
        if isinstance(e, Broadcast) and e.message_type == MessageType.ROUND_RESULT
    ]
    assert result.payload["outcome"] == "void" and result.payload["void_reason"] == "disconnect"
    assert set(result.payload["deltas"].values()) == {0}
    assert not {"hint", "drawings", "spy_guess", "guess_correct"} & result.payload.keys()
    assert result.payload["spy"] is None and result.payload["answer"] is None
    snapshot = server._state
    assert not server.handle(TimerFired(old_timer)) and not server.handle(PeerLeft("b"))
    assert server._state is snapshot and snapshot.progress.attempts_settled == 1
    tick(server)
    assert isinstance(submit(server, "a", MessageType.NEXT_ROUND)[0], Rejected)
    submit(server, "host", MessageType.NEXT_ROUND)
    assert server._round_no == 1 and server._attempt_id == 2 and server._card.answer != old_word
    for bad in (1, True):
        assert (
            submit(server, "host", MessageType.CANVAS_SNAPSHOT, attempt_id=bad, req=1, drawing={})
            == []
        )
    assert (
        not server._drawings and server._state.spy_history == {} and server._state.scores["b"] == 0
    )


def test_canvas_receipts_are_scoped_to_sender_and_current_attempt(monkeypatch):
    server = sample_server(monkeypatch)
    tick(server)
    spy = server._spy
    pid = next(pid for pid in server._players if pid != spy)
    kind = MessageType.CANVAS_SNAPSHOT
    drawing = Drawing((Stroke("#123456", 0.1, ((0.2, 0.3),)),))
    encoded = drawing_to_payload(drawing)

    (not_joined,) = submit(server, "outsider", kind, drawing=encoded, req=2, player_id=pid)
    assert isinstance(not_joined, Rejected) and not_joined.reason is RejectReason.NOT_JOINED
    for invalid in (None, 0, -1, True, "2"):
        assert submit(server, pid, kind, drawing=encoded, req=invalid) == []
    assert submit(server, pid, kind, drawing=encoded) == []
    assert submit(server, pid, kind, drawing=encoded, req=99, match_id="older") == []
    assert submit(server, pid, kind, drawing=encoded, req=99, attempt_id=0) == []
    assert server._drawings == {}

    def receipt(sender, req, reason=None):
        return Unicast(
            sender,
            MessageType.ACTION_RESULT,
            {
                "req": req,
                "action": kind.value,
                "accepted": reason is None,
                "reason": reason,
                "attempt_id": 1,
            },
        )

    assert submit(server, spy, kind, drawing=encoded, req=2) == [
        receipt(spy, 2, RejectReason.WRONG_PHASE.value)
    ]
    assert submit(server, pid, kind, drawing=encoded, req=2) == [receipt(pid, 2)]
    stored = server._drawings[pid]
    assert stored == drawing
    assert submit(server, pid, kind, drawing={"strokes": []}, req=2) == [receipt(pid, 2)]
    assert server._drawings[pid] is stored
    bad = receipt(pid, 3, RejectReason.BAD_PAYLOAD.value)
    assert submit(server, pid, kind, drawing=None, req=3) == [bad]
    assert submit(server, pid, kind, drawing=encoded, req=3) == [bad]
    assert submit(server, pid, kind, drawing=encoded, req=2) == []
    assert server._drawings == {pid: drawing}

    tick(server)
    assert submit(server, pid, kind, drawing=encoded, req=3) == [bad]
    assert submit(server, pid, kind, drawing=encoded, req=4) == [
        receipt(pid, 4, RejectReason.WRONG_PHASE.value)
    ]
    assert server._drawings[pid] is stored
    old_timer = server._timer
    first, cancel, start = submit(server, spy, kind, drawing=encoded, req=3)
    # 該交的人都交了：倒數縮短成寬限秒數（試玩）
    assert first == receipt(spy, 3)
    assert cancel == CancelTimer(old_timer)
    assert start == StartTimer(server._timer, server._settings.submit_grace_seconds)
    assert server._timer != old_timer


def test_locked_vote_postcommit_leave_and_timeout(monkeypatch):
    server = sample_server(monkeypatch)
    tick(server)
    spy = server._spy
    pid = next(pid for pid in server._players if pid != spy)
    tick(server)
    assert set(server._drawings.values()) == {Drawing()}
    tick(server)
    assert len(server._drawings) == 5 and server._phase is Phase.VOTING
    own = server._ids.drawing_labels[pid]
    safe = server._ids.drawing_labels[server._safe]
    for voter, label in ((pid, own), (pid, safe), (spy, None), (pid, "D99")):
        assert isinstance(submit(server, voter, MessageType.VOTE, label=label)[0], Rejected)
    assert submit(server, pid, MessageType.VOTE, label=None) == []
    assert isinstance(
        submit(server, pid, MessageType.VOTE, label=server._ids.drawing_labels[spy])[0], Rejected
    )
    tick(server)
    assert server._phase is Phase.SPY_GUESS and server._vote.all_abstained
    assert isinstance(submit(server, pid, MessageType.SPY_GUESS, text="cat")[0], Rejected)
    timer = server._timer
    effects = tick(server)
    (result,) = [
        e
        for e in effects
        if isinstance(e, Broadcast) and e.message_type == MessageType.ROUND_RESULT
    ]
    assert (
        result.payload["outcome"] == "tie"
        and result.payload["guess_correct"] is False
        and result.payload["spy_guess"] is None
    )
    settled = server._state
    assert server.handle(TimerFired(timer)) == []
    assert isinstance(submit(server, spy, MessageType.SPY_GUESS, text="cat")[0], Rejected)
    assert all(
        e.message_type != MessageType.ROUND_RESULT
        for e in server.handle(PeerLeft("b"))
        if isinstance(e, Broadcast)
    )
    assert server._state is settled and settled.progress.completed_rounds == 1
    tick(server)
    submit(server, "host", MessageType.NEXT_ROUND)
    assert server._attempt_id == 2 and server._round_no == 2
    assert "b" not in server._state.players and "b" in server._state.scores


def test_ten_full_size_canvases_fit_real_gallery_and_result_codec():
    from pretend2paint.core.flow.drawing_codec import MAX_POINTS, MAX_STROKES
    from pretend2paint.streaming import (
        MAX_PAYLOAD_SIZE,
        PacketType,
        StreamPacket,
        StreamPacketDecoder,
    )

    points = [[2.2250738585072014e-308, 1.2345678901234567e-230]] * (MAX_POINTS // MAX_STROKES)
    drawing = {
        "strokes": [
            {"color": "#abcdef", "width": 0.012345678901234567, "points": points}
            for _ in range(MAX_STROKES)
        ]
    }
    items = [{"label": f"D{i}", "drawing": drawing} for i in range(1, 11)]
    common = {"match_id": "sprint", "attempt_id": 1}
    board = {f"p{i}": 0 for i in range(10)}
    result = {
        **common,
        "scores": board,
        "deltas": board,
        "completed_rounds": 1,
        "outcome": "tie",
        "void_reason": None,
        "spy": "p1",
        "answer": "cat",
        "hint": "animal",
        "spy_guess": None,
        "guess_correct": False,
        "violations": [],
        "removed_players": [],
        "drawings": [
            {
                "drawing_index": i,
                "author_name": f"p{i - 1}",
                "votes": 0,
                "drawing": drawing,
                "flagged": False,
                "marked": i == 1,
            }
            for i in range(1, 11)
        ],
    }
    for kind, payload in (
        (PacketType.GALLERY, {**common, "items": items, "safe_label": "D1", "options": ["D2"]}),
        (PacketType.SPY_GALLERY, {**common, "items": items}),
        (PacketType.ROUND_RESULT, result),
    ):
        frame = StreamPacket.encode(kind, payload)
        assert len(frame) - 7 <= MAX_PAYLOAD_SIZE
        decoder = StreamPacketDecoder()
        for pos in range(0, len(frame), 65536):
            decoder.feed_data(frame[pos : pos + 65536])
        assert decoder.parse_packets() == [(kind, payload)]
        print(f"{kind.name}: {len(frame) - 7} payload bytes")
