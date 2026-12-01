"""Core A's referee API, committed accounting, and current Streaming boundary."""

from random import Random
from unittest.mock import Mock

import pytest

from pretend2paint.common.types import BLANK_DRAWING, Drawing, Role, Stroke
from pretend2paint.core import rules
from pretend2paint.core.part_b import AuthorRecord, ReviewerRecord, RoundStatus
from pretend2paint.streaming import PacketType, StreamManager


@pytest.mark.parametrize("size", [4, 7, 10])
def test_private_deal_and_disconnect_use_current_streaming_contract(size):
    people = tuple(f"p{i}" for i in range(size))
    rng = Random(12)
    used = set()
    bank = rules.WordBank.from_records(
        [{"answer": "pear", "hint": "a fruit"}, {"answer": "kiwi", "hint": "brown skin"}]
    )
    card = bank.draw(rng, used)
    spy = rules.choose_spy(people, rng)
    deals = rules.deal_words(people, spy, card)
    pool = Mock()
    stream = StreamManager(pool)
    reader = StreamManager(Mock())
    receive = Mock()
    reader.register_handler(PacketType.DEAL_WORD, receive)
    for pid, deal in deals.items():
        stream.send_deal_word([pid], deal.text, role=deal.role, match_id="game", attempt_id=1)
    assert pool.send_many.call_count == size
    for pid, request in zip(people, pool.send_many.call_args_list, strict=True):
        target, frame = request.args
        assert target == [pid]
        reader.handle_incoming_data("host", frame)
        receive.assert_called_with(
            "host",
            {
                "match_id": "game",
                "attempt_id": 1,
                "role": Role.SPY.value if pid == spy else Role.CIVILIAN.value,
                "text": card.hint if pid == spy else card.answer,
            },
        )
    pool.broadcast.assert_not_called()
    scored = dict.fromkeys(people, 2)
    result = rules.settle_void_disconnect(
        progress=rules.RoundProgress(2).begin_attempt(),
        attempt_id=1,
        players=people,
        spy_history={},
        ledger=rules.ModerationLedger(),
    )
    assert result.status is RoundStatus.VOID_DISCONNECT
    assert result.total_delta == dict.fromkeys(people, 0)
    receive.reset_mock()
    reader.register_handler(PacketType.ROUND_RESULT, receive)
    stream.broadcast_round_result(
        None,
        None,
        rules.apply_scores(scored, result.total_delta),
        match_id="game",
        attempt_id=result.attempt_id,
        outcome="void",
        void_reason="disconnect",
        completed_rounds=result.progress.completed_rounds,
        deltas=dict(result.total_delta),
    )
    reader.handle_incoming_data("host", pool.broadcast.call_args.args[0])
    receive.assert_called_once_with(
        "host",
        {
            "match_id": "game",
            "attempt_id": 1,
            "outcome": "void",
            "void_reason": "disconnect",
            "scores": scored,
            "deltas": dict.fromkeys(people, 0),
            "completed_rounds": 0,
            "violations": [],
            "removed_players": [],
        },
    )
    assert bank.draw(rng, used, last_answer=card.answer) != card


def test_closed_and_stale_attempts_cannot_change_the_next_round():
    history = {"former": 2}
    authors = {"former": AuthorRecord(1, 0)}
    reviewers = {"b": ReviewerRecord(1, 0)}
    progress = rules.RoundProgress(1).begin_attempt()

    def disconnect(p, attempt):
        return rules.settle_void_disconnect(
            progress=p,
            attempt_id=attempt,
            players=("a", "b", "c", "d"),
            spy_history=history,
            ledger=rules.ModerationLedger(authors, reviewers),
        )

    result = disconnect(progress, 1)
    authors.clear()
    history.clear()
    reviewers.clear()
    assert result.ledger.authors["former"].confirmed_violations == 1
    assert result.ledger.reviewers["b"].failure_streak == 1
    assert result.spy_history == {"former": 2}
    for mapping in (
        result.normal_delta,
        result.disciplinary_delta,
        result.total_delta,
        result.ledger.authors,
        result.ledger.reviewers,
        result.spy_history,
    ):
        with pytest.raises(TypeError):
            mapping["a"] = 9
    with pytest.raises(rules.RuleError):
        result.progress.finish_attempt(attempt_id=1, scored=True)
    scored = progress.finish_attempt(attempt_id=1, scored=True)
    assert scored.finished
    with pytest.raises(rules.RuleError):
        disconnect(scored, 1)
    retry = result.progress.begin_attempt()
    for stale in (True, 1, 3, "2"):
        with pytest.raises(rules.RuleError):
            disconnect(retry, stale)
    assert retry.current_attempt_id == 2 and not retry.finished


def test_drawing_adapter_and_final_ranking_expect_active_scoreboard():
    ink = Drawing((Stroke("#123456", 0.1, ((0.2, 0.3),)),))
    assert rules.complete_drawings(("x", "y"), {"y": ink}) == {"x": BLANK_DRAWING, "y": ink}
    with pytest.raises(rules.RuleError):
        rules.complete_drawings(("x", "y"), {"gone": ink})
    with pytest.raises(rules.RuleError):
        rules.complete_drawings(("x",), {"x": {}})
    assert rules.rank_with_ties({"b": 8, "a": 8, "c": 4}) == [("a", 8, 1), ("b", 8, 1), ("c", 4, 3)]
    assert rules.winners({"b": 8, "a": 8, "c": 4}) == ("a", "b")
