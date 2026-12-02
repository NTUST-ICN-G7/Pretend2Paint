from itertools import product

import pytest

from pretend2paint.core import rules
from pretend2paint.core.rules import demo


@pytest.mark.parametrize("size", [4, 7, 10])
@pytest.mark.parametrize(
    "case,guess",
    [(k, g) for k, g in product(["caught", "tie", "abstain"], [True, False])]
    + [("escape", None), ("civilian-tie", None)],
)
def test_committed_board_and_replacement(size, case, guess):
    players = tuple(f"p{i}" for i in range(size))
    safe, a, b, spy = players[0], players[1], players[2], players[-1]
    ballots = {
        "caught": {safe: spy},
        "tie": {safe: spy, a: b},
        "abstain": {a: None},
        "escape": {safe: a},
        "civilian-tie": {safe: a, a: b},
    }[case]
    board = dict.fromkeys(players, 4) | {"former": 91}
    state = demo.MatchState("room", rules.RoundProgress(2), board, {"former": 1}).begin_attempt(
        players
    )
    vote = demo.resolve_ballots(players, spy, safe, ballots)
    expected = {
        "caught": "spy_caught",
        "tie": "tie",
        "abstain": "tie",
        "escape": "spy_escaped",
        "civilian-tie": "spy_escaped",
    }[case]
    assert vote.status.value == expected and demo.guess_required(vote) == (guess is not None)
    result = demo.settle_round(
        state=state,
        match_id="room",
        attempt_id=1,
        spy=spy,
        safe_author=safe,
        ballots=ballots,
        guess_correct=guess,
        rules=demo.ScoreRules(),
    )
    base = 5 + 3 * (size - 4)
    assert result.delta[safe] == (
        base + 3 * (case == "caught" and not guess) if ballots.get(safe) == spy else 0
    )
    assert result.delta[spy] == (
        3 if guess is None else 1 if guess else -3 if case == "caught" else 0
    )
    assert result.state.scores == rules.apply_scores(board, result.delta)
    assert result.state.spy_history == {"former": 1, spy: 1}
    assert result.state.progress.completed_rounds == 1
    assert state.scores == board
    with pytest.raises(TypeError):
        result.delta[spy] = 0
    with pytest.raises(rules.RuleError):
        demo.settle_void_disconnect(state=result.state, match_id="room", attempt_id=1)
    retry = result.state.begin_attempt(players)
    for match, attempt in [("previous", 2), ("room", 1), ("room", True)]:
        with pytest.raises(rules.RuleError):
            demo.settle_void_disconnect(state=retry, match_id=match, attempt_id=attempt)
    void = demo.settle_void_disconnect(state=retry, match_id="room", attempt_id=2)
    assert void.delta == dict.fromkeys(players, 0)
    assert (
        void.state.scores == result.state.scores
        and void.state.spy_history == result.state.spy_history
    )
    assert void.state.progress.completed_rounds == 1
    with pytest.raises(rules.RuleError):
        demo.settle_round(
            state=void.state,
            match_id="room",
            attempt_id=2,
            spy=spy,
            safe_author=safe,
            ballots=ballots,
            guess_correct=guess,
            rules=demo.ScoreRules(),
        )
