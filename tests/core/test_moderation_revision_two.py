"""Model-based checks for the isolated Revision 2 policy components."""

from collections import Counter
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from random import Random
from runpy import run_path

import pytest

from pretend2paint.core.part_b import ModerationLedger, RoundProgress, RuleError, ScoreRules
from pretend2paint.core.part_b.moderation import AuthorRecord
from pretend2paint.core.part_b.v53 import BallotResult, CommittedState, RoundStatus, score_ballots
from pretend2paint.core.part_b.v53.moderation_revision import review_galleries
from pretend2paint.core.part_b.v53.revision_two.adaptation import (
    BudgetMode,
    Evidence,
    Mark,
    QuotaPolicy,
    ReputationPolicy,
    allocate,
    capacity,
    observe,
    reputation,
)
from pretend2paint.core.part_b.v53.revision_two.economy import (
    EconomyPolicy,
    EliminationReward,
    ReportReward,
    redistribute,
)
from pretend2paint.core.part_b.v53.revision_two.review import Review, ReviewPolicy, resolve
from pretend2paint.core.part_b.v53.revision_two.scoring import (
    CivilianScore,
    GameScorePolicy,
    game_points,
)
from pretend2paint.core.part_b.v53.revision_two.settlement import (
    Attempt,
    ReferencePolicy,
    SettlementPolicy,
    Snapshot,
    begin,
    commit,
    disconnect,
)

RULES = ScoreRules()
DEFAULT_REVIEW = ReviewPolicy()
EMPTY_BALLOT = BallotResult({}, False)


def fixture(n=6, policy=DEFAULT_REVIEW, ledger=None, points=15, state=None):
    players = tuple(f"p{i}" for i in range(n))
    state = (
        state
        or Snapshot(
            CommittedState(
                "match",
                RoundProgress(5),
                dict.fromkeys(players, points),
                {},
                ledger or ModerationLedger(),
            )
        ).begin_attempt()
    )
    authors = {f"d{i}": p for i, p in enumerate(players)}
    attempt = begin(
        state=state,
        players=players,
        spy=players[0],
        authors=authors,
        rng=Random(17),
        review_policy=policy,
        now_ms=123,
    )
    return state, attempt


def event(review: Review, **overrides) -> dict:
    return {
        "match_id": "match",
        "attempt_id": review.clock.plan.attempt_id,
        "step": review.clock.step,
        "now_ms": review.clock.opened_at_ms,
        **overrides,
    }


def mark(review, player, drawing, kind, **overrides):
    return review.set_mark(
        player=player,
        drawing=drawing,
        mark=kind,
        **event(review, sequence=review.sequences.get(player, 0) + 1, **overrides),
    )


def fill(attempt: Attempt, marks: dict) -> Attempt:
    review = attempt.review
    for batch in review.clock.batches:
        for (player, drawing), kind in marks.items():
            if drawing in batch:
                review = mark(review, player, drawing, kind)
        review = review.lock(**event(review, now_ms=review.clock.closes_at_ms))
    return replace(attempt, review=review)


def finish(state, attempt, *, reference_drawing="d1", outcome=EMPTY_BALLOT, **policy):
    return commit(
        state,
        attempt,
        match_id="match",
        attempt_id=attempt.review.clock.plan.attempt_id,
        reference=reference_drawing,
        outcome=outcome,
        policy=SettlementPolicy(**policy),
    )


@pytest.mark.parametrize("n", range(4, 11))
@pytest.mark.parametrize("mode", tuple(BudgetMode))
def test_quota_capacity_bounds_and_recovery(n, mode):
    electorate = tuple(str(p) for p in range(n - 1))
    baseline, threshold = (n - 2) // 2, (2 * (n - 1) + 2) // 3
    for seed in range(20):
        ranks = dict(zip(electorate, Random(seed).sample(range(10), n - 1), strict=True))
        ranks = {p: rank / 10 for p, rank in ranks.items()}
        quotas = allocate(electorate, ranks, QuotaPolicy(mode, adaptive=True), Random(seed))
        assert set(quotas) == set(electorate)
        assert all(max(1, baseline - 1) <= q <= baseline + 1 for q in quotas.values())
        assert 1 <= capacity(tuple(quotas.values()), threshold, n) <= n - 3
        if mode is BudgetMode.FIXED:
            assert sum(quotas.values()) == (n - 1) * baseline
            if n <= 5:
                assert set(quotas.values()) == {1}
            else:
                assert len(set(quotas.values())) > 1
    with pytest.raises(RuleError, match="Infeasible"):
        allocate(electorate, {}, QuotaPolicy(budget_max=n - 2), Random(1))


def test_equal_reputation_quota_has_no_fixed_id_bias_and_exact_capacity_matters():
    players = tuple(str(i) for i in range(9))
    allocation = Counter()
    for seed in range(400):
        allocation.update(allocate(players, {}, QuotaPolicy(adaptive=True), Random(seed)))
    assert max(allocation.values()) - min(allocation.values()) < 0.05 * max(allocation.values())
    # Equal totals can yield different exact capacities (including with a zero research cap).
    assert capacity((2, 2, 2), 2, 6) == 3
    assert capacity((5, 1, 0), 2, 6) == 1
    with pytest.raises(RuleError):
        allocate(players, {}, QuotaPolicy(minimum_new=7), Random(2))


def test_editable_batch_refunds_reports_and_enforces_identity_and_cutoff():
    _, attempt = fixture(4, ReviewPolicy(allow_suspicion=True, editable=True, batch_size=2))
    review = attempt.review
    first, second = review.clock.batches[0]
    assert review.view_for("p0") is None
    assert set(asdict(review.view_for("p1"))["batch"]) == {
        "step",
        "total",
        "drawings",
        "closes_at_ms",
        "flags_left",
    }
    progressed = mark(review, "p1", first, Mark.SUSPECT)
    progressed = mark(progressed, "p1", first, Mark.REPORT)
    assert progressed.remaining("p1") == 0
    with pytest.raises(RuleError, match="quota"):
        mark(progressed, "p1", second, Mark.REPORT)
    progressed = mark(progressed, "p1", second, Mark.SUSPECT)
    with pytest.raises(RuleError, match="stale"):
        progressed.set_mark(
            player="p1",
            drawing=first,
            mark=Mark.CLEAR,
            **event(progressed, sequence=2),
        )
    refunded = mark(progressed, "p1", first, Mark.CLEAR)
    assert refunded.remaining("p1") == 1
    assert mark(refunded, "p1", second, Mark.REPORT).remaining("p1") == 0
    assert review.remaining("p1") == 1
    for invalid in ({"now_ms": review.clock.closes_at_ms}, {"attempt_id": 2}, {"step": -1}):
        with pytest.raises(RuleError):
            mark(review, "p1", second, Mark.SUSPECT, **invalid)
    with pytest.raises(RuleError):
        mark(review, "p0", second, Mark.SUSPECT)
    next_review = refunded.lock(**event(refunded, now_ms=refunded.clock.closes_at_ms))
    with pytest.raises(RuleError):
        mark(next_review, "p1", second, Mark.REPORT)
    locked = replace(review, policy=replace(review.policy, editable=False))
    locked = mark(locked, "p1", first, Mark.SUSPECT)
    with pytest.raises(RuleError, match="locked"):
        mark(locked, "p1", first, Mark.REPORT)


@pytest.mark.parametrize("n", range(4, 11))
def test_unlimited_suspicion_never_changes_findings_or_gallery(n):
    state, attempt = fixture(n, ReviewPolicy(allow_suspicion=True, batch_size=2))
    plan = attempt.review.clock.plan
    armed = {(p, d): Mark.SUSPECT for p in plan.eligible for d in plan.order}
    done = fill(attempt, armed)
    plain = fill(attempt, {})
    flagged, voters = resolve(done.review, state.game, RULES)
    reference, _ = resolve(plain.review, state.game, RULES)
    assert flagged == reference
    assert not any(voters.values())
    assert len(review_galleries(flagged, "d1").newly_visible_to_spy) == n - 2
    assert finish(state, done).state.history == {}


def test_support_weight_prior_leave_one_out_and_history_window():
    marks = {("p", "d1"): Mark.REPORT, ("p", "d2"): Mark.SUSPECT, ("p", "d3"): Mark.SUSPECT}
    authors = {"d1": "a", "d2": "b", "d3": "p"}
    support = {"d1": 3, "d2": 3, "d3": 8}
    history = {"p": ((1, 0), (0, 1)), "spy": ((0, 1),)}
    for w in (0.1, 0.25, 0.5):
        for prior in (0, 1, 2):
            policy = ReputationPolicy(
                alpha=prior,
                beta=prior,
                suspicion_weight=w,
                suspicion_cap=0.2,
                window=1,
                report_miss=Evidence.NEGATIVE,
            )
            observed = observe(
                history=history,
                marks=marks,
                authors=authors,
                support=support,
                threshold=3,
                policy=policy,
            )
            assert observed["p"] == ((min(w, 0.2), 1),)
            assert observed["spy"] == history["spy"]
            assert reputation((), policy) == 0.5
            assert reputation(observed["p"], policy) < 0.5
            ordinary = observe(
                history={},
                marks=marks,
                authors=authors,
                support=support,
                threshold=3,
                policy=replace(policy, leave_one_out=False),
            )
            assert ordinary["p"] == ((1 + min(w, 0.2), 0),)
    assert reputation(((1, 0),), ReputationPolicy(alpha=0, beta=0)) == 1
    assert reputation(((1, 0),), ReputationPolicy()) == 0.6
    assert reputation(((1, 0), (0, 1)), ReputationPolicy(retention=0.5)) < 0.5


@pytest.mark.parametrize("r,e", list(product(ReportReward, EliminationReward)))
def test_integer_economy_conservation_multiple_eliminations(r, e):
    initial = {"a": 18, "b": -5, "c": 7, "d": 0, "f": 0, "g": 0}
    penalties = {"a": -15, "b": -5, "c": 0}
    supporters = {
        "a": frozenset({"a", "b", "c", "d", "f"}),
        "b": frozenset({"a", "b"}),
        "c": frozenset({"a"}),
    }
    removed = frozenset({"a", "b"})
    cash = redistribute(
        policy=EconomyPolicy(r, e),
        balance=initial,
        penalties=penalties,
        removed=removed,
        supporters=supporters,
    )
    assert not removed & (cash.reports.keys() | cash.elimination.keys())
    assert "b" not in cash.outgoing
    assert cash.historical == {"a": 18, "b": -5}
    assert cash.penalty_reallocated <= 15
    assert (
        sum(cash.reports.values()) + sum(cash.elimination.values()) + sum(cash.outgoing.values())
        == cash.minted + cash.penalty_reallocated
    )
    assert cash == redistribute(
        policy=EconomyPolicy(r, e),
        balance=initial,
        penalties=penalties,
        removed=removed,
        supporters=dict(reversed(tuple(supporters.items()))),
    )
    if r is ReportReward.R5:
        assert cash.reports == {"c": 5, "d": 5, "f": 5}


def test_remainders_and_kingmaker_transfer():
    cash = redistribute(
        policy=EconomyPolicy(ReportReward.R5, EliminationReward.E1),
        balance={"a": 61, "b": 0, "c": 0},
        penalties={"a": -15},
        removed=frozenset({"a"}),
        supporters={"a": frozenset({"a", "b", "c"})},
    )
    assert cash.reports == {"b": 7, "c": 7}
    assert cash.elimination == {"b": 30, "c": 30}
    assert cash.outgoing == {"a": -60}


@pytest.mark.parametrize("mode,valid_only", list(product(CivilianScore, (False, True))))
def test_scoring_all_legal_nonself_ballots_and_guesses(mode, valid_only):
    players = ("spy", "safe", "a", "b")
    policy = GameScorePolicy(mode, valid_only)
    for votes in product((None, "spy", "a", "b"), repeat=3):
        ballots = dict(zip(players[1:], votes, strict=True))
        if any(voter == target for voter, target in ballots.items()):
            continue
        support = Counter(v for v in votes if v)
        guess_options = (
            (False, True) if not support or support["spy"] == max(support.values()) else (None,)
        )
        for guess in guess_options:
            scored = game_points(players, "spy", "safe", ballots, guess, RULES, policy)
            assert all(
                (ballots.get(p) == "spy") == (points > 0) for p, points in scored.voting.items()
            )
            if mode is CivilianScore.G0:
                legacy = score_ballots(players, "spy", "safe", ballots, guess, RULES)
                assert {
                    p: scored.outcome[p] + scored.voting[p] + scored.guess[p] for p in players
                } == legacy
    empty = game_points(
        players,
        "spy",
        "safe",
        {},
        False,
        RULES,
        replace(policy, deception_max=6, comeback_max=6),
    )
    assert not any(empty.voting.values()) and empty.deception["spy"] == 0


@pytest.mark.parametrize("ref_policy", tuple(ReferencePolicy))
def test_atomic_candidate_void_transitions_and_disconnection(ref_policy):
    state, attempt = fixture(policy=ReviewPolicy(allow_suspicion=True, batch_size=2))
    voters = tuple(attempt.review.quotas)
    finished = fill(attempt, {(p, "d1"): Mark.REPORT for p in voters})
    economy = EconomyPolicy(ReportReward.R5, EliminationReward.E1)
    result = finish(
        state,
        finished,
        outcome=None,
        economy=economy,
        reference=ref_policy,
    )
    assert result.status is RoundStatus.VOID_REFERENCE
    assert result.state.game.progress.completed_rounds == 0
    assert result.state.game.spy_history == {}
    assert result.penalty["p1"] == (0 if ref_policy is ReferencePolicy.REPUTATION_ONLY else -15)
    assert result.state.history
    assert sum(result.transfers.reports.values()) <= (
        5 if ref_policy is ReferencePolicy.LIMITED else 15
    )
    if ref_policy is ReferencePolicy.AUTHOR_ONLY:
        assert not result.transfers.reports
    aborted = disconnect(
        state, match_id="match", attempt_id=1, players=attempt.review.clock.plan.players
    )
    assert aborted.game.board == state.game.board and aborted.history == state.history
    assert aborted.game.ledger == state.game.ledger
    for closed in (result.state, aborted, aborted.begin_attempt()):
        with pytest.raises(RuleError, match="Stale"):
            finish(closed, finished, outcome=None)
    if ref_policy is ReferencePolicy.LIMITED:
        next_state, pair = fixture(state=result.state.begin_attempt())
        second = fill(pair, {(p, "d2"): Mark.REPORT for p in voters})
        next_result = commit(
            next_state,
            second,
            reference="d2",
            match_id="match",
            attempt_id=2,
            outcome=None,
            policy=SettlementPolicy(economy, reference=ref_policy),
        )
        assert next_result.state.reference_reward_paid <= 5


def test_two_eliminations_keep_history_but_transfer_from_available_board():
    ledger = ModerationLedger(authors={"p2": AuthorRecord(1), "p3": AuthorRecord(1)})
    state, attempt = fixture(4, points=40, ledger=ModerationLedger(authors={"p2": AuthorRecord(1)}))
    done = fill(attempt, {(p, "d2"): Mark.REPORT for p in attempt.review.quotas})
    result = finish(state, done, economy=EconomyPolicy(elimination=EliminationReward.E1))
    assert result.removed == {"p2"}
    assert result.below_minimum
    assert result.state.removed_history["p2"] == 40
    assert result.state.game.board["p2"] == 0
    with pytest.raises(RuleError, match="Removed"):
        fixture(4, state=result.state.begin_attempt())
    state, attempt = fixture(6, points=40, ledger=ledger)
    marks = {(p, d): Mark.REPORT for p, d in product(attempt.review.quotas, ("d2", "d3"))}
    result = finish(
        state, fill(attempt, marks), economy=EconomyPolicy(elimination=EliminationReward.E1)
    )
    assert result.removed == {"p2", "p3"}
    assert not result.below_minimum
    assert result.state.removed_history == {"p2": 40, "p3": 40}
    assert sum(result.transfers.elimination.values()) + sum(result.transfers.outgoing.values()) == 0


def test_capacity_matches_independent_ballot_enumeration():
    # Three reviewers and three drawings, covering every possible individual cap.
    targets = range(3)
    masks = tuple(tuple(bool(mask & (1 << d)) for d in targets) for mask in range(8))
    for caps in product(range(4), repeat=3):
        options = [tuple(mask for mask in masks if sum(mask) <= cap) for cap in caps]
        for threshold in (1, 2, 3):
            exhaustive = max(
                sum(sum(column) >= threshold for column in zip(*votes, strict=True))
                for votes in product(*options)
            )
            assert capacity(caps, threshold, 3) == exhaustive


def test_agents_respond_to_payoffs_without_access_to_reference_or_truth():
    experiment = run_path(str(Path(__file__).with_name("simulate_moderation_revision_two.py")))
    actor, profile = experiment["Agent"], experiment["Profile"]
    observation = experiment["Observation"](0.56, 3, 2, False, 0, 0, 0.5, False)
    choose = experiment["best_response"]
    baseline = profile("baseline")
    reward = profile(
        "reward", settle=SettlementPolicy(economy=EconomyPolicy(report=ReportReward.R5))
    )
    assert choose(actor.POINTS, observation, baseline) is Mark.CLEAR
    assert choose(actor.POINTS, observation, reward) is Mark.REPORT
    assert choose(actor.POINTS, replace(observation, own_drawing=True), reward) is Mark.CLEAR
    assert choose(actor.CONSERVATIVE, observation, reward) is Mark.CLEAR
    simulate = experiment["match"]
    assert simulate(reward, 4, 5, 0, "mixed") == simulate(reward, 4, 5, 0, "mixed")


def test_retention_and_neutral_evidence():
    mark_actions = {("voter", "unconfirmed"): Mark.SUSPECT}
    for mode, expected in (
        (Evidence.NEGATIVE, 0.25),
        (Evidence.GRADED, 0.0625),
        (Evidence.NEUTRAL, 0),
    ):
        for support in (0, 2):
            state = observe(
                history={},
                marks=mark_actions,
                authors={"unconfirmed": "author"},
                support={"unconfirmed": support},
                threshold=3,
                policy=ReputationPolicy(suspicion_miss=mode),
            )
            assert state.get("voter", ((0, 0),))[-1] == (0, expected)
    assert observe(
        history={"a": ((3, 1),)},
        marks={},
        authors={},
        support={},
        threshold=3,
        policy=ReputationPolicy(window=1),
    ) == {"a": ((3, 1),)}
