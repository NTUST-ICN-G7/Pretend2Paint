"""Tests for the simplified demo settlement proposed in PR #38."""

from dataclasses import replace

import pytest

from pretend2paint.core.part_b import RoundProgress, RuleError, ScoreRules
from pretend2paint.core.part_b.v53 import resolve_ballots
from pretend2paint.core.part_b.v53.demo_rounds import (
    RoundOutcome,
    RoundStatus,
    settle_round,
    settle_void_disconnect,
)


@pytest.mark.parametrize("player_count", [4, 7, 10])
def test_demo_scores_only_the_ballot_and_guess(player_count: int) -> None:
    players = tuple(f"p{index}" for index in range(player_count))
    spy, safe_author, voter = players[:3]
    votes = {voter: spy}
    vote = resolve_ballots(players, spy, safe_author, votes)
    opened = RoundProgress(2).begin_attempt()
    outcome = RoundOutcome(players, spy, votes, vote, False, safe_author)
    votes.clear()
    history = {spy: 2}
    result = settle_round(progress=opened, spy_history=history, rules=ScoreRules(), outcome=outcome)
    history[spy] = 99
    assert result.status is RoundStatus.SCORED
    expected = dict.fromkeys(players, 0)
    expected[spy] = -3
    expected[voter] = 8 + 3 * (player_count - 4)
    assert result.delta == expected
    assert result.spy_history == {spy: 3}
    assert result.progress.completed_rounds == 1
    assert opened.completed_rounds == 0
    with pytest.raises(TypeError):
        result.delta[spy] = 0
    with pytest.raises(RuleError, match="No open attempt"):
        settle_round(
            progress=result.progress,
            spy_history=result.spy_history,
            rules=ScoreRules(),
            outcome=outcome,
        )
    with pytest.raises(RuleError, match="No open attempt"):
        settle_void_disconnect(
            progress=result.progress, players=players, spy_history=result.spy_history
        )
    with pytest.raises(RuleError, match="Vote outcome"):
        settle_round(
            progress=opened,
            spy_history={},
            rules=ScoreRules(),
            outcome=replace(outcome, votes={}),
        )


def test_demo_disconnect_closes_attempt_without_recording_a_completed_round() -> None:
    players = ("p1", "p2", "p3", "p4")
    opened = RoundProgress(2).begin_attempt()
    result = settle_void_disconnect(progress=opened, players=players, spy_history={"p2": 1})
    assert result.status is RoundStatus.VOID_DISCONNECT
    assert result.delta == dict.fromkeys(players, 0)
    assert result.spy_history == {"p2": 1}
    assert result.progress.completed_rounds == 0
    assert result.progress.attempts_settled == 1
    assert result.progress.begin_attempt().current_attempt_id == 2
    with pytest.raises(RuleError, match="No open attempt"):
        settle_void_disconnect(
            progress=result.progress, players=players, spy_history=result.spy_history
        )
    spy, safe_author, voter = players[:3]
    votes = {voter: spy}
    vote = resolve_ballots(players, spy, safe_author, votes)
    with pytest.raises(RuleError, match="No open attempt"):
        settle_round(
            progress=result.progress,
            spy_history=result.spy_history,
            rules=ScoreRules(),
            outcome=RoundOutcome(players, spy, votes, vote, False, safe_author),
        )
