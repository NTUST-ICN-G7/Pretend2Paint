"""Candidate evidence only. No dependency on the Core A, Streaming or UI engines."""

from collections import Counter
from dataclasses import replace
from itertools import product
from random import Random

import pytest

from pretend2paint.common.types import BLANK_DRAWING, Drawing, Stroke
from pretend2paint.core.part_b import (
    AuthorRecord,
    ModerationLedger,
    ReviewerRecord,
    RoundProgress,
    RuleError,
    ScoreRules,
)
from pretend2paint.core.part_b.v53 import complete_drawings
from pretend2paint.core.part_b.v53.review import plan_review, review_round
from pretend2paint.core.part_b.v53.rounds import (
    BallotResult,
    CommittedState,
    RoundStatus,
    settle_round,
    settle_void_disconnect,
)
from pretend2paint.core.part_b.v53.voting import guess_required, resolve_ballots, score_ballots

MATCH = "model-match"
SCORES = ScoreRules()


def reference_score(players, ballots, guessed):
    """Score from independent pairwise plurality checks and the proposal's score table."""
    counts = Counter(target for target in ballots.values() if target is not None)
    spy = players[0]
    if not counts or (
        counts[spy]
        and any(count == counts[spy] for target, count in counts.items() if target != spy)
        and all(count <= counts[spy] for count in counts.values())
    ):
        status = "tie"
        spy_score, bonus = (1 if guessed else 0), 0
    elif all(counts[spy] > counts[player] for player in players[1:]):
        status = "spy_caught"
        spy_score, bonus = (1, 0) if guessed else (-3, 3)
    else:
        status = "spy_escaped"
        spy_score, bonus = 3, 0
    points = dict.fromkeys(players, 0)
    for voter, target in ballots.items():
        if target == spy:
            points[voter] = 3 * len(players) - 7 + bonus
    points[spy] = spy_score
    return status, points


@pytest.mark.parametrize("n", range(4, 11))
def test_candidate_scoring_against_reference(n):
    players = tuple(f"p{i}" for i in range(n))
    spy, safe, other, another = players[:4]
    # Enumerate explicit abstention, non-submission, and distinct targets.
    for selections in product(("missing", None, spy, other, another), repeat=3):
        ballots = {
            voter: target
            for voter, target in zip((safe, other, another), selections, strict=True)
            if target not in ("missing", voter)
        }
        vote = resolve_ballots(players, spy, safe, ballots)
        for guessed in (False, True):
            status, expected = reference_score(players, ballots, guessed)
            assert vote.status.value == status
            assert vote.all_abstained is all(target is None for target in ballots.values())
            assert guess_required(vote) is (status != "spy_escaped")
            assert (
                score_ballots(
                    players, spy, safe, ballots, guessed if guess_required(vote) else None, SCORES
                )
                == expected
            )


@pytest.mark.parametrize(
    "ballots",
    [{"p0": None}, {"p2": "p1"}, {"p2": "p2"}, {"unknown": None}, {"p2": "unknown"}],
)
def test_illegal_ballots_rejected(ballots):
    with pytest.raises(RuleError):
        resolve_ballots(("p0", "p1", "p2", "p3"), "p0", "p1", ballots)


def make_plan(state, players, authors):
    return plan_review(
        players=players,
        spy=players[0],
        drawing_authors=authors,
        ledger=state.ledger,
        rng=Random(73),
        match_id=state.match_id,
        attempt_id=state.progress.current_attempt_id,
    )


def resolve_review(state, plan, authors, votes):
    return review_round(
        plan=plan,
        current_match_id=state.match_id,
        current_attempt_id=state.progress.current_attempt_id,
        drawing_authors=authors,
        votes=votes,
        ledger=state.ledger,
        scores=SCORES,
    )


@pytest.mark.parametrize(
    "n,quota,threshold",
    [
        (4, 1, 2),
        (5, 1, 3),
        (6, 2, 4),
        (7, 2, 4),
        (8, 3, 5),
        (9, 3, 6),
        (10, 4, 6),
    ],
)
def test_review_plan_limits_and_stable_eligibility(n, quota, threshold):
    players = tuple(f"p{i}" for i in range(n))
    authors = {f"d{i}": player for i, player in enumerate(players)}
    ledger = ModerationLedger(reviewers={p: ReviewerRecord(0, 1) for p in players[1:]})
    state = CommittedState(
        MATCH, RoundProgress(3), dict.fromkeys(players, 0), {}, ledger
    ).begin_attempt()
    plan = make_plan(state, players, authors)
    assert (plan.quota, plan.threshold) == (quota, threshold)
    assert len(plan.eligible) == threshold
    assert plan.eligible | plan.suspended == set(players[1:])
    assert plan.eligible.isdisjoint(plan.suspended)
    assert len(plan.order) == n
    assert set(plan.order) == authors.keys()
    assert make_plan(state, players, authors) == plan

    votes = {p: ("d1",) for p in plan.eligible}
    report = resolve_review(state, plan, authors, votes)
    assert report.flagged_drawings == {"d1"}
    assert report.penalty_delta["p1"] == -15
    assert not report.may_show_to_spy_before_guess("d1")
    assert report.may_show_to_spy_before_guess("d0")
    assert not report.may_show_to_spy_before_guess("unknown")
    assert all(report.ledger.reviewers[p].pending_suspensions == 0 for p in plan.suspended)
    assert all(state.ledger.reviewers[p].pending_suspensions == 1 for p in players[1:])

    for bad_plan, bad_state in (
        (replace(plan, order=plan.order[:-1] + plan.order[:1]), state),
        (replace(plan, eligible=plan.eligible | {"p0"}), state),
        (plan, replace(state, match_id="other-match")),
        (replace(plan, attempt_id=2), state),
    ):
        with pytest.raises(RuleError):
            resolve_review(bad_state, bad_plan, authors, votes)
    with pytest.raises(RuleError):
        resolve_review(state, plan, authors, {"p0": ("d1",)})
    with pytest.raises(RuleError):
        resolve_review(state, plan, authors, {min(plan.eligible): ("d1", "d1")})


@pytest.mark.parametrize("player_count", [4, 7, 10])
@pytest.mark.parametrize("actions", list(product(RoundStatus, repeat=3)))
def test_settlement_model_and_replayed_events(actions, player_count):
    players = tuple(f"p{index}" for index in range(player_count))
    authors = {f"d{index}": player for index, player in enumerate(players)}
    state = CommittedState(
        MATCH, RoundProgress(3), dict.fromkeys(players, 0), {}, ModerationLedger()
    )
    completed = board_spy = board_marked = violations = 0
    for number, action in enumerate(actions, 1):
        opened = state.begin_attempt()
        plan = make_plan(opened, players, authors)
        # Prepare a flagged reference even on disconnect to check that pending data is discarded.
        votes = (
            {player: ("d1",) for player in players[1 : plan.threshold + 1]}
            if action != RoundStatus.SCORED
            else {}
        )
        pending = resolve_review(opened, plan, authors, votes)
        normal = BallotResult({"p1": None}, True) if action == RoundStatus.SCORED else None
        base = dict(match_id=MATCH, attempt_id=number, players=players)
        full = dict(
            **base,
            spy="p0",
            drawing_authors=authors,
            reference_drawing="d1",
            review=pending,
            outcome=normal,
            rules=SCORES,
        )
        if action == RoundStatus.VOID_DISCONNECT:
            settlement = settle_void_disconnect(state=opened, **base)
            assert settlement.state.ledger == opened.ledger
            assert settlement.state.board == opened.board
        else:
            settlement = settle_round(state=opened, **full)
            if action == RoundStatus.SCORED:
                board_spy += 1
                completed += 1
            else:
                violations += 1
                board_marked -= 15 if violations == 1 else 0
                assert settlement.removed_players == ({"p1"} if violations >= 2 else set())
        assert settlement.status == action
        state = settlement.state
        assert opened.board["p0"] == (board_spy - int(action == RoundStatus.SCORED))
        expected_board = dict.fromkeys(players, 0)
        expected_board.update(p0=board_spy, p1=board_marked)
        assert state.board == expected_board
        assert state.spy_history.get("p0", 0) == completed
        assert state.progress.attempts_started == state.progress.attempts_settled == number
        assert state.progress.completed_rounds == completed
        assert state.ledger.authors.get("p1", AuthorRecord()).confirmed_violations == violations
        with pytest.raises(RuleError):
            settle_round(state=state, **full)
        with pytest.raises(RuleError):
            settle_void_disconnect(state=state, **base)
        if completed < 3:
            with pytest.raises(RuleError):
                settle_void_disconnect(state=state.begin_attempt(), **base)


def test_invalid_settlement_and_input_mutation_leave_committed_snapshot_unchanged():
    players = ("p0", "p1", "p2", "p3")
    board = dict.fromkeys(players, 0)
    author_records = {}
    authors = dict(zip(("d0", "d1", "d2", "d3"), players, strict=True))
    state = CommittedState(
        MATCH, RoundProgress(1), board, {}, ModerationLedger(authors=author_records)
    )
    state = state.begin_attempt()
    plan = make_plan(state, players, authors)
    review = resolve_review(state, plan, authors, {})
    ballots = {"p1": "p0"}
    result = BallotResult(ballots, None)
    board["p2"] = 100
    author_records["p1"] = AuthorRecord(9)
    ballots.clear()
    with pytest.raises(RuleError):
        settle_round(
            state=state,
            match_id=MATCH,
            attempt_id=1,
            players=players,
            spy="p0",
            drawing_authors=authors,
            reference_drawing="d1",
            review=review,
            rules=SCORES,
            outcome=result,
        )
    authors["d1"] = "p3"
    assert plan.drawing_authors["d1"] == "p1"
    assert state.board == dict.fromkeys(players, 0)
    assert not state.ledger.authors
    assert result.ballots == {"p1": "p0"}
    assert state.progress == RoundProgress(1, 1)
    for snapshot in (review.penalty_delta, plan.drawing_authors, state.board, state.ledger.authors):
        with pytest.raises(TypeError):
            snapshot["p1"] = 1


@pytest.mark.parametrize("streak,penalty,suspensions", [(2, -7, 0), (3, -9, 1)])
def test_review_failure_delta_uses_rules_and_new_suspension_waits(streak, penalty, suspensions):
    players = ("p0", "p1", "p2", "p3")
    authors = dict(zip(("d0", "d1", "d2", "d3"), players, strict=True))
    state = CommittedState(
        MATCH,
        RoundProgress(1),
        dict.fromkeys(players, 0),
        {},
        ModerationLedger(reviewers={"p2": ReviewerRecord(streak, 0)}),
    ).begin_attempt()
    plan = make_plan(state, players, authors)
    resolution = review_round(
        plan=plan,
        current_match_id=MATCH,
        current_attempt_id=1,
        drawing_authors=authors,
        votes={"p2": ("d2",)},
        ledger=state.ledger,
        scores=replace(SCORES, reviewer_failure_three=-7, reviewer_failure_four=-9),
    )
    assert resolution.flagged_drawings == frozenset()
    assert resolution.penalty_delta["p2"] == penalty
    assert resolution.ledger.reviewers["p2"] == ReviewerRecord(3 if streak == 2 else 0, suspensions)
    assert "p2" in plan.eligible
    assert not plan.suspended
    assert state.ledger.reviewers["p2"] == ReviewerRecord(streak, 0)

    settlement = settle_round(
        state=state,
        match_id=MATCH,
        attempt_id=1,
        players=players,
        spy="p0",
        drawing_authors=authors,
        reference_drawing="d1",
        review=resolution,
        rules=replace(SCORES, civilian_hit=12, spy_caught_guess_right=7),
        outcome=BallotResult({"p2": "p0"}, True),
    )
    assert settlement.normal_delta["p2"] == 12
    assert settlement.normal_delta["p0"] == 7
    assert settlement.disciplinary_delta["p2"] == penalty
    assert settlement.total_delta["p2"] == 12 + penalty
    assert settlement.state.board["p2"] == 12 + penalty
    with pytest.raises(RuleError):
        settlement.state.begin_attempt()


def test_review_success_resets_streak_and_rejects_forged_roster_and_quota():
    players = ("p0", "p1", "p2", "p3")
    authors = dict(zip(("d0", "d1", "d2", "d3"), players, strict=True))
    state = CommittedState(
        MATCH,
        RoundProgress(1),
        dict.fromkeys(players, 0),
        {},
        ModerationLedger(reviewers={"p2": ReviewerRecord(2, 0), "p3": ReviewerRecord(0, 1)}),
    ).begin_attempt()
    plan = make_plan(state, players, authors)
    resolution = resolve_review(state, plan, authors, {"p1": ("d1",), "p2": ("d1",)})
    assert resolution.ledger.reviewers["p2"].failure_streak == 0
    assert resolution.removed_players == frozenset()
    for invalid_authors in ({**authors, "d1": "p2"}, {**authors, "d1": "outsider"}):
        with pytest.raises(RuleError):
            resolve_review(state, plan, invalid_authors, {})
    with pytest.raises(RuleError):
        resolve_review(state, plan, authors, {"p2": ("d1", "d2")})
    with pytest.raises(RuleError):
        resolve_review(state, replace(plan, eligible=plan.eligible | plan.suspended), authors, {})
    with pytest.raises(RuleError):
        resolve_review(state, plan, authors, {"p3": ("d1",)})
    assert state.ledger.reviewers["p2"].failure_streak == 2


def test_complete_drawings_reuses_common_type_and_preserves_submissions():
    players = ("p0", "p1", "p2")
    submitted = {"p0": Drawing((Stroke("#000000", 0.1, ((0.0, 0.0),)),)), "p1": Drawing()}
    snapshot = complete_drawings(players, submitted)
    assert snapshot["p0"] is submitted["p0"]
    assert snapshot["p1"] is submitted["p1"]
    assert snapshot["p2"] is BLANK_DRAWING
    assert not snapshot["p0"].is_blank
    assert snapshot["p1"].is_blank and snapshot["p2"].is_blank
    assert "p2" not in submitted
    with pytest.raises(RuleError):
        complete_drawings(players, {"not-in-round": Drawing()})
    with pytest.raises(RuleError):
        complete_drawings(players, {"p1": {}})
