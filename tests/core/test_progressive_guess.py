"""Independent endpoint, privacy and settlement tests for staged guessing."""

from dataclasses import asdict, replace
from itertools import product
from random import Random

import pytest

from pretend2paint.core.part_b import ModerationLedger, RoundProgress, RuleError, WordCard
from pretend2paint.core.part_b.v53 import CommittedState, RoundStatus
from pretend2paint.core.part_b.v53.revision_two.adaptation import Mark
from pretend2paint.core.part_b.v53.revision_two.economy import EconomyPolicy, ReportReward
from pretend2paint.core.part_b.v53.revision_two.progressive_guess import (
    Disclosure,
    GuessPolicy,
    Model,
    Result,
    open_guess,
    relative_improvements,
    settle,
)
from pretend2paint.core.part_b.v53.revision_two.review import ReviewPolicy
from pretend2paint.core.part_b.v53.revision_two.settlement import (
    SettlementPolicy,
    Snapshot,
    begin,
    disconnect,
)

ID = {"match_id": "test", "attempt_id": 1}
CARD = WordCard("西瓜", "夏季水果", ("Watermelon",))
NO_ECONOMY = SettlementPolicy()


def prepare(n, flagged=(), suspicion=False):
    players = tuple(f"p{i}" for i in range(n))
    state = Snapshot(
        CommittedState("test", RoundProgress(5), dict.fromkeys(players, 0), {}, ModerationLedger())
    ).begin_attempt()
    draws = {f"d{i}": p for i, p in enumerate(players)}
    attempt = begin(
        state=state,
        players=players,
        spy="p0",
        authors=draws,
        rng=Random(17),
        review_policy=ReviewPolicy(allow_suspicion=True, batch_size=2),
        now_ms=0,
    )
    review = attempt.review
    threshold = review.clock.plan.threshold
    voters = tuple(review.quotas)[:threshold]
    assert all(len(flagged) <= review.quotas[p] for p in voters)
    for step, batch in enumerate(review.clock.batches):
        for d in batch:
            for p in voters:
                if d in flagged or suspicion:
                    review = review.set_mark(
                        **ID,
                        step=step,
                        now_ms=review.clock.opened_at_ms,
                        player=p,
                        drawing=d,
                        mark=Mark.REPORT if d in flagged else Mark.SUSPECT,
                        sequence=review.sequences.get(p, 0) + 1,
                    )
        review = review.lock(**ID, step=step, now_ms=review.clock.closes_at_ms)
    return state, replace(attempt, review=review)


def start(state, attempt, model, ballots, **kwargs):
    return open_guess(
        state,
        attempt,
        **ID,
        reference="d1",
        ballots=ballots,
        card=CARD,
        policy=GuessPolicy(model, **kwargs),
        now_ms=60_000,
    )


def send(session, answer, stage=1, request_id=None, **overrides):
    return session.submit(
        **{
            **ID,
            "stage": stage,
            "player": "p0",
            "now_ms": session.opened_ms,
            "request_id": request_id or f"guess-{stage}",
            "answer": answer,
            **overrides,
        }
    )


@pytest.mark.parametrize("n,model", list(product(range(4, 11), Model)))
@pytest.mark.parametrize(
    "ballots,escaped",
    [
        ({"p1": "p2"}, True),
        ({"p1": "p0", "p2": "p3", "p3": "p2"}, False),
        ({"p1": "p0", "p2": "p0"}, False),
        ({}, False),
    ],
)
def test_first_correct_or_historical_escape(n, model, ballots, escaped):
    state, attempt = prepare(n)
    started = start(state, attempt, model, ballots)
    if model is Model.TG0 and escaped:
        assert started.result is Result.SKIPPED
        final = started
    else:
        assert started.result is None
        final = send(started, "  ＷＡＴＥＲ　ｍｅｌｏｎ  ")
        assert final.result is Result.FIRST
        assert final.view_for("p0") is None
    actual = settle(state, final, NO_ECONOMY)
    assert actual.status is RoundStatus.SCORED
    assert actual.state.game.progress.completed_rounds == 1
    assert actual.state.game.spy_history == {"p0": 1}
    with pytest.raises(RuleError, match="Stale"):
        settle(actual.state, final, NO_ECONOMY)


@pytest.mark.parametrize(
    "first_time,second_result", list(product((False, True), ("correct", "wrong", "timeout")))
)
def test_second_stage_deadline_retry_and_privacy(first_time, second_result):
    state, attempt = prepare(6, ("d2", "d3"), suspicion=True)
    opened = start(state, attempt, Model.TG3, {"p1": "p0"})
    first_view = opened.view_for("p0")
    assert tuple(sorted(first_view.drawing_labels)) == ("d0", "d1", "d4", "d5")
    assert not first_view.confirmed_labels
    assert opened.view_for("p1") is None
    assert set(asdict(first_view)) == {
        "stage",
        "deadline_ms",
        "drawing_labels",
        "confirmed_labels",
        "extra_hint",
    }
    with pytest.raises(RuleError):
        send(opened, "西瓜", now_ms=opened.deadline_ms)
    with pytest.raises(RuleError):
        send(opened, " ", player="p0")
    with pytest.raises(RuleError):
        send(opened, "西瓜", player="p1")
    second = (
        opened.timeout(**ID, stage=1, now_ms=opened.deadline_ms)
        if first_time
        else send(opened, "芒果")
    )
    if first_time:
        assert second.timeout(**ID, stage=1, now_ms=opened.deadline_ms) is second
    else:
        assert send(second, "芒果") is second
        with pytest.raises(RuleError):
            send(second, "西瓜", stage=2, request_id="guess-1")
    with pytest.raises(RuleError):
        send(second, "西瓜", stage=1, request_id="new")
    view = second.view_for("p0")
    assert set(view.drawing_labels) == set(attempt.review.clock.plan.order)
    assert view.confirmed_labels == {"d2", "d3"}
    assert second.deadline_ms - second.opened_ms == 8000
    if second_result == "timeout":
        final = second.timeout(**ID, stage=2, now_ms=second.deadline_ms)
    else:
        final = send(second, "西瓜" if second_result == "correct" else "梨子", stage=2)
    assert final.result is (Result.SECOND if second_result == "correct" else Result.MISS)
    assert final.view_for("p0") is None
    assert settle(state, final, NO_ECONOMY).state.game.progress.completed_rounds == 1


def test_no_flags_hint_time_only_and_noncompetitive_boards():
    state, attempt = prepare(4, suspicion=True)
    ballots = {}
    original = start(state, attempt, Model.TG2, ballots)
    assert send(original, "wrong").result is Result.MISS
    tg7_state, tg7_attempt = prepare(4, ("d2",))
    tg7 = start(tg7_state, tg7_attempt, Model.TG7, ballots)
    paid = settle(
        tg7_state,
        send(send(tg7, "wrong"), "西瓜", stage=2),
        SettlementPolicy(economy=EconomyPolicy(report=ReportReward.R5)),
    )
    assert paid.state.history and not paid.transfers.reports
    with pytest.raises(RuleError, match="reveals"):
        open_guess(
            state,
            attempt,
            **ID,
            reference="d1",
            ballots=ballots,
            card=CARD,
            policy=GuessPolicy(Model.TG6),
            now_ms=60_000,
            extra_hint="Caution: Ｗａｔｅｒｍｅｌｏｎ",
        )
    with pytest.raises(RuleError, match="must add"):
        open_guess(
            state,
            attempt,
            **ID,
            reference="d1",
            ballots=ballots,
            card=CARD,
            policy=GuessPolicy(Model.TG6),
            now_ms=60_000,
            extra_hint="夏季 水果",
        )
    hint = open_guess(
        state,
        attempt,
        **ID,
        reference="d1",
        ballots=ballots,
        card=CARD,
        policy=GuessPolicy(Model.TG6),
        now_ms=60_000,
        extra_hint="有深綠色條紋",
    )
    assert hint.view_for("p0").extra_hint is None
    opened = send(hint, "wrong")
    assert opened.view_for("p0").extra_hint == "有深綠色條紋"
    assert opened.view_for("p0").drawing_labels == hint.view_for("p0").drawing_labels
    time = start(state, attempt, Model.TG9, ballots)
    assert send(time, "wrong").stage == 2
    assert start(state, attempt, Model.TG2, ballots, disclosure=Disclosure.ALL).flagged == set()
    optional = start(state, attempt, Model.TG8, ballots, disclosure=Disclosure.TIME)
    challenge = send(optional, "wrong")
    success = settle(state, send(challenge, "西瓜", 2), NO_ECONOMY)
    miss = settle(state, send(challenge, "pear", 2), NO_ECONOMY)
    assert success == miss


def test_reference_void_bypasses_guess_and_disconnect_wins_from_either_stage():
    state, attempt = prepare(4, ("d1",))
    with pytest.raises(RuleError, match="cannot accept ballots"):
        start(state, attempt, Model.TG3, {})
    void = start(state, attempt, Model.TG3, None)
    assert void.result is Result.VOID
    assert void.view_for("p0") is None
    result = settle(state, void, NO_ECONOMY)
    assert result.status is RoundStatus.VOID_REFERENCE
    assert result.state.game.progress.completed_rounds == 0
    assert result.penalty["p1"] == -15
    state, attempt = prepare(4, ("d2",))
    first = start(state, attempt, Model.TG3, {})
    for live in (first, send(first, "梨子")):
        aborted = disconnect(state, **ID, players=attempt.review.clock.plan.players)
        assert aborted.history == state.history
        assert aborted.game.board == state.game.board
        assert aborted.game.ledger == state.game.ledger
        final = send(live, "西瓜", live.stage)
        with pytest.raises(RuleError, match="Stale"):
            settle(aborted, final, NO_ECONOMY)


@pytest.mark.parametrize("ratio", (0, 25, 50, 75, 100))
def test_impact_funding_and_conditional_rank_counterexample(ratio):
    state, attempt = prepare(6, ("d4", "d5"))
    first = start(state, attempt, Model.TG4, {"p1": "p2"}, basic_percent=ratio)
    second = send(first, "梨子")
    boards = [
        settle(state, finished, NO_ECONOMY)
        for finished in (
            send(first, "西瓜"),
            send(second, "西瓜", 2),
            send(second, "梨子", 2),
        )
    ]
    for accounting in boards:
        assert accounting.transfers.minted == 0
        assert sum(accounting.transfers.reports.values()) <= 30
        assert accounting.transfers.penalty_reallocated == sum(
            accounting.transfers.reports.values()
        )
        assert "p5" not in accounting.transfers.reports
        assert accounting.transfers.reports.get("p4", 0) <= 15 // 4
        assert accounting.state.history == boards[0].state.history
    assert boards[2].transfers.reports == boards[0].transfers.reports
    margins = relative_improvements(boards[1].state.game.board, boards[2].state.game.board, "p0")
    # Three eligible recipients for the self report, four for the other drawing.
    expected_gain = 3 - sum(15 // count - (15 * ratio // 100) // count for count in (3, 4))
    assert margins["p1"] == expected_gain
    if ratio == 0:
        assert margins["p1"] == -5  # Own points rose 3 but the rival rose 8.
    assert boards[1].state.game.board["p0"] > boards[2].state.game.board["p0"]


def test_tg5_enforces_strict_full_margin_in_both_steps():
    state, attempt = prepare(6, ("d4", "d5"))
    first = start(state, attempt, Model.TG5, {"p1": "p2"}, basic_percent=0)
    second = send(first, "梨子")
    passed = settle(state, send(second, "西瓜", 2), NO_ECONOMY)
    assert sum(passed.transfers.reports.values()) <= 5
    assert max(passed.transfers.reports.values(), default=0) <= 2
    unsafe = replace(first, policy=replace(first.policy, player_reward_cap=15, round_reward_cap=30))
    with pytest.raises(RuleError, match="margin"):
        settle(state, send(send(unsafe, "梨子"), "西瓜", 2), NO_ECONOMY)
