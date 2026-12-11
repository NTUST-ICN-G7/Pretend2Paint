"""Authoritative vote confirmation should return only to its own voter."""

from random import Random

import pytest

from pretend2paint.common.types import Phase, Role
from pretend2paint.core import rules
from pretend2paint.core.flow import (
    Broadcast,
    CastVote,
    GameServer,
    MessageReceived,
    MessageType,
    PlayerEngine,
    TimerFired,
    Unicast,
)
from pretend2paint.core.flow.views import VoteState

HOST = "host"
ACTION = MessageType.ACTION_RESULT


@pytest.fixture
def room():
    """Four peers, but only synthetic draws, with no I/O and the fixture gallery allowed."""
    players = (HOST, "a", "b", "c")
    engines = {pid: PlayerEngine(pid, HOST) for pid in players}
    server = GameServer(
        HOST, Random(2), words=rules.WordBank([rules.WordCard("cat", "animal")]), galleries=True
    )

    def deliver(effects):
        for effect in effects:
            if isinstance(effect, (Unicast, Broadcast)):
                targets = engines if isinstance(effect, Broadcast) else (effect.to,)
                for pid in targets:
                    engines[pid].handle(MessageReceived(HOST, effect.message_type, effect.payload))
        return effects

    for pid in players:
        deliver(server.handle(MessageReceived(pid, MessageType.JOIN_ROOM, {"nickname": pid})))
    deliver(server.handle(MessageReceived(HOST, MessageType.START_GAME, {})))
    while server._phase != Phase.VOTING:
        deliver(server.handle(TimerFired(server._timer)))
    voters = [pid for pid in players if engines[pid].view().my_role is Role.CIVILIAN]
    assert len(voters) == 3
    return server, engines, voters, deliver


def _request(pid, engine, label):
    (effect,) = engine.handle(CastVote(label))
    assert isinstance(effect, Unicast) and effect.to == HOST
    assert engine.view().vote_state is VoteState.OPEN
    return MessageReceived(pid, effect.message_type, effect.payload)


def _acks(effects):
    return [e for e in effects if isinstance(e, Unicast) and e.message_type is ACTION]


@pytest.mark.parametrize(
    ("abstained", "state"), [(True, VoteState.ABSTAINED), (False, VoteState.VOTED)]
)
def test_receipt_changes_only_submitters_view_and_repeats_idempotently(room, abstained, state):
    server, engines, voters, deliver = room
    pid = voters[0]
    player = engines[pid]
    label = None if abstained else min(player.view().vote_options)
    request = _request(pid, player, label)
    effects = server.handle(request)
    (ack,) = _acks(effects)
    assert ack.to == pid
    assert ack.payload == {
        "req": 1,
        "action": "vote",
        "accepted": True,
        "reason": None,
        "attempt_id": 1,
    }
    assert server.handle(request) == [ack]
    assert len(server._ballots) == 1
    deliver(effects)
    assert player.view().vote_state is state and player.view().my_vote == label
    assert all(engines[p].view().vote_state is VoteState.OPEN for p in voters if p != pid)
    assert player.handle(MessageReceived(HOST, ACTION, ack.payload)) == []
    replay_gallery = {
        **server._identity(),
        "items": server._gallery_items(),
        "options": list(server._options(pid)),
        "safe_label": server._ids.drawing_labels[server._safe],
    }
    assert player.handle(MessageReceived(HOST, MessageType.GALLERY, replay_gallery)) == []
    assert player.view().vote_state is state


def test_rejected_vote_can_retry_and_old_rejection_cannot_reopen(room):
    server, engines, voters, deliver = room
    pid = voters[0]
    engine = engines[pid]
    good = _request(pid, engine, min(engine.view().vote_options))
    illegal = MessageReceived(pid, MessageType.VOTE, {**good.payload, "label": "not-a-label"})
    (bad_ack,) = _acks(deliver(server.handle(illegal)))
    assert bad_ack.to == pid and bad_ack.payload["accepted"] is False
    assert not server._ballots and engine.view().vote_state is VoteState.OPEN
    assert engine.view().errors
    assert _acks(server.handle(illegal)) == [bad_ack]
    valid = _request(pid, engine, min(engine.view().vote_options))
    deliver(server.handle(valid))
    assert len(server._ballots) == 1 and engine.view().vote_state is VoteState.VOTED
    assert engine.handle(MessageReceived(HOST, ACTION, bad_ack.payload)) == []
    assert engine.view().vote_state is VoteState.VOTED and not engine.view().errors


def test_receipt_requires_current_attempt_owner_and_outstanding_request(room):
    server, engines, voters, _ = room
    pid = voters[0]
    engine = engines[pid]
    request = _request(pid, engine, None)
    (ack,) = _acks(server.handle(request))
    for sender, payload in (
        ("different-peer", ack.payload),
        (HOST, {**ack.payload, "attempt_id": 2}),
        (HOST, {**ack.payload, "req": 2}),
        (HOST, {**ack.payload, "action": "canvas_snapshot"}),
    ):
        assert engine.handle(MessageReceived(sender, ACTION, payload)) == []
        assert engine.view().vote_state is VoteState.OPEN
    engine.handle(MessageReceived(HOST, ACTION, ack.payload))
    assert engine.view().vote_state is VoteState.ABSTAINED


def test_final_ballot_ack_precedes_phase_change_and_does_not_leak_choice(room):
    server, engines, voters, deliver = room
    for pid in voters[:-1]:
        deliver(server.handle(_request(pid, engines[pid], None)))
    pid = voters[-1]
    request = _request(pid, engines[pid], None)
    effects = server.handle(request)
    assert effects[0] == _acks(effects)[0] and effects[0].to == pid
    assert isinstance(effects[1], Broadcast)
    assert all(
        effect.message_type is not ACTION for effect in effects if isinstance(effect, Broadcast)
    )
    assert server.handle(request) == _acks(effects)
    deliver(effects)
    assert server._phase is Phase.SPY_GUESS
    assert len(server._ballots) == 3


def test_same_request_number_cannot_be_replayed_for_a_different_action(room):
    server, engines, voters, _ = room
    pid = voters[0]
    request = _request(pid, engines[pid], None)
    (ack,) = _acks(server.handle(request))
    snapshot = MessageReceived(pid, MessageType.CANVAS_SNAPSHOT, request.payload)
    assert server.handle(snapshot) == []
    assert server.handle(request) == [ack] and len(server._ballots) == 1


def test_legacy_vote_without_request_still_counts_without_receipt(room):
    server, _, voters, _ = room
    pid = voters[0]
    assert (
        server.handle(MessageReceived(pid, MessageType.VOTE, {**server._identity(), "label": None}))
        == []
    )
    assert pid in server._ballots and server._ballots[pid] is None


def test_first_confirmed_ballot_wins_even_with_a_newer_rejected_click(room):
    server, engines, voters, _ = room
    pid = voters[0]
    engine = engines[pid]
    converted = min(engine.view().vote_options)
    accepted = _request(pid, engine, converted)
    second = _request(pid, engine, None)
    (ack,) = _acks(server.handle(accepted))
    (retry,) = _acks(server.handle(second))
    assert retry.payload["accepted"] is False
    engine.handle(MessageReceived(HOST, ACTION, retry.payload))
    assert engine.view().vote_state is VoteState.OPEN
    engine.handle(MessageReceived(HOST, ACTION, ack.payload))
    assert engine.view().vote_state is VoteState.VOTED
    assert engine.view().my_vote == converted and not engine.view().errors
    assert len(server._ballots) == 1
