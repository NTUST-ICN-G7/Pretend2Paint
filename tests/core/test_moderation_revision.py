"""Reference-model and transaction tests for the post-Demo review candidate."""

from collections.abc import Iterable
from dataclasses import asdict
from itertools import combinations, product
from math import ceil
from random import Random

import pytest

from pretend2paint.core.part_b import ModerationLedger, RoundProgress, RuleError, ScoreRules
from pretend2paint.core.part_b.moderation import ReviewerRecord
from pretend2paint.core.part_b.v53 import (
    BallotResult,
    CommittedState,
    RoundStatus,
    score_ballots,
    settle_round,
    settle_void_disconnect,
)
from pretend2paint.core.part_b.v53.moderation_revision import (
    ReviewerPolicy,
    ReviewSession,
    ReviewSettings,
    begin_review,
    resolve_review,
    review_galleries,
)

RULES = ScoreRules()


def limits(n: int) -> tuple[int, int]:
    """Compute the specification formulas independently of production code."""
    return ceil((n - 3) / 2), ceil(2 * (n - 1) / 3)


def support_sets(
    electorate: Iterable[str], ballots: dict[str, tuple[str, ...]], drawings: Iterable[str]
) -> dict[str, set[str]]:
    """Construct support using set intersections instead of the candidate tally."""
    voters = set(electorate)
    return {
        drawing: voters.intersection(voter for voter in ballots if drawing in ballots[voter])
        for drawing in drawings
    }


def reviewer_transition(
    policy: str, previous: int, support: list[int], threshold: int, trigger: int = 2
) -> tuple[int, int, int]:
    """Return history, newly imposed suspension, and reviewer points without author rules."""
    if policy == "M1":
        return previous, 0, 0
    if policy == "M2":
        if max(support, default=0) >= threshold:
            return 0, 0, 0
        next_count = previous + int(1 in support)
        if 1 in support and next_count >= trigger:
            return 0, 1, 0
        return next_count, 0, 0
    points = suspensions = 0
    for count in support:
        if count >= threshold:
            previous = 0
        else:
            previous += 1
            if previous == 3:
                points -= 3
            if previous == 4:
                points -= 6
                suspensions += 1
                previous = 0
    return previous, suspensions, points


def max_confirmable(positive_quotas: list[int], threshold: int, drawings: int) -> int:
    """Calculate the capacity bound with unequal quotas and distinct voters per drawing."""
    return max(
        count
        for count in range(drawings + 1)
        if sum(min(quota, count) for quota in positive_quotas) >= count * threshold
    )


def synthetic_report() -> None:
    """Print model outputs. Truth and usefulness are assigned before making reports."""
    repetitions = 300
    scenarios = ("clean", "one_true", "one_malicious", "two_blind", "threshold_oracle", "many_true")
    print("seed=20261130; 300 trials per roster size (4–10) and scenario")
    print(
        "scenario,allocation,true-positive%,false-positive%,reference-void%,new-useful,zero-new-useful%"
    )
    for scenario in scenarios:
        for allocation in ("first", "ranked"):
            true_hits = truth_total = false_hits = false_total = reference_voids = guesses = 0
            useful_visible = empty_useful = 0
            rng = Random(20261130)
            for n in range(4, 11):
                quota, threshold = limits(n)
                drawings = tuple(str(i) for i in range(n))
                electorate = drawings[1:]  # Drawings and players share indices only in this model.
                for _ in range(repetitions):
                    order = list(drawings)
                    rng.shuffle(order)
                    reference = rng.choice(electorate)
                    truth_count = {"one_true": 1, "many_true": 3}.get(scenario, 0)
                    truth = set(rng.sample(drawings, truth_count))
                    useful = {drawing for drawing in electorate if rng.random() < 0.6} - truth
                    coalition = {
                        "one_malicious": 1,
                        "two_blind": 2,
                        "threshold_oracle": threshold,
                    }.get(scenario, 0)
                    blind_target = rng.choice(drawings)
                    target = reference if scenario == "threshold_oracle" else blind_target
                    reports = {}
                    for voter in electorate:
                        signals = {d: rng.random() for d in drawings}
                        suspected = [
                            d for d in order if signals[d] < (0.85 if d in truth else 0.08)
                        ]
                        if allocation == "ranked":
                            # Omnisciently calibrated confidence is an optimistic comparison.
                            suspected.sort(key=lambda d: signals[d] - int(d in truth))
                        reports[voter] = (
                            (target,) if int(voter) <= coalition else tuple(suspected[:quota])
                        )
                    supporters = support_sets(electorate, reports, drawings)
                    flagged = {d for d in drawings if len(supporters[d]) >= threshold}
                    true_hits += len(flagged & truth)
                    truth_total += len(truth)
                    false_hits += len(flagged - truth)
                    false_total += n - len(truth)
                    reference_voids += reference in flagged
                    if reference not in flagged:
                        guesses += 1
                        additions = len(useful - flagged - {reference})
                        useful_visible += additions
                        empty_useful += additions == 0
            print(
                scenario,
                allocation,
                f"{100 * true_hits / truth_total:.2f}" if truth_total else "NA",
                f"{100 * false_hits / false_total:.2f}",
                f"{100 * reference_voids / (7 * repetitions):.2f}",
                f"{useful_visible / guesses:.2f}" if guesses else "NA",
                f"{100 * empty_useful / guesses:.2f}" if guesses else "NA",
                sep=",",
            )


def maximum_by_enumeration(quotas: list[int], threshold: int, targets: int) -> int:
    """Small independent ballot enumeration used to cross-check capacity."""
    options = [tuple(combinations(range(targets), bound)) for bound in quotas]
    reachable = {tuple(0 for _ in range(targets))}
    for ballots in options:
        reachable = {
            tuple(min(threshold, count + (i in ballot)) for i, count in enumerate(counts))
            for counts in reachable
            for ballot in ballots
        }
    return max(sum(count == threshold for count in counts) for counts in reachable)


def session_for(
    n: int,
    settings: ReviewSettings,
    *,
    ledger: ModerationLedger | None = None,
    order_seed: int = 9,
    state: CommittedState | None = None,
) -> tuple[CommittedState, ReviewSession]:
    players = tuple(f"p{i}" for i in range(n))
    authors = {f"d{i}": player for i, player in enumerate(players)}
    if state is None:
        state = CommittedState(
            "game",
            RoundProgress(10),
            dict.fromkeys(players, 0),
            {},
            ledger or ModerationLedger(),
        ).begin_attempt()
    session = begin_review(
        state=state,
        players=players,
        spy=players[0],
        drawing_authors=authors,
        rng=Random(order_seed),
        settings=settings,
        now_ms=100,
    )
    return state, session


def event(session: ReviewSession, **overrides: int | str) -> dict:
    return {
        "match_id": session.plan.match_id,
        "attempt_id": session.plan.attempt_id,
        "step": session.step,
        "now_ms": session.opened_at_ms,
        **overrides,
    }


def submit(session: ReviewSession, selections: dict[str, tuple[str, ...]]) -> ReviewSession:
    for batch in session.batches:
        for voter, drawings in selections.items():
            for drawing in drawings:
                if drawing in batch:
                    session = session.report(**event(session), player=voter, drawing=drawing)
        session = session.lock(**event(session, now_ms=session.closes_at_ms))
    return session


@pytest.mark.parametrize("n,policy,batch_size", list(product(range(4, 11), ReviewerPolicy, (1, 2))))
def test_review_matches_reference_across_rosters(n: int, policy: ReviewerPolicy, batch_size: int):
    settings = ReviewSettings(policy, batch_size, pair_seconds=7)
    state, initial = session_for(n, settings)
    _, repeated = session_for(n, settings)
    assert initial == repeated
    assert tuple(d for batch in initial.batches for d in batch) == initial.plan.order
    assert sorted(initial.plan.order) == sorted(initial.plan.drawing_authors)
    assert "d0" in initial.plan.order
    assert all(len(batch) == batch_size for batch in initial.batches[:-1])
    assert len(initial.batches[-1]) == (n - 1) % batch_size + 1
    assert initial.view_for("p0") is None
    assert initial.view_for("unknown") is None
    assert set(asdict(initial.view_for("p1"))) == {
        "step",
        "total",
        "drawings",
        "closes_at_ms",
        "flags_left",
    }
    quota, threshold = limits(n)
    assert (initial.plan.quota, initial.plan.threshold) == (quota, threshold)

    rng = Random(293)
    for _ in range(16):
        ballots = {
            p: tuple(rng.sample(initial.plan.order, rng.randrange(quota + 1)))
            for p in sorted(initial.plan.eligible)
        }
        done = submit(initial, ballots)
        assert done.opened_at_ms - initial.opened_at_ms == 1000 * (
            5 * n if batch_size == 1 else 7 * (n // 2) + 5 * (n % 2)
        )
        result = resolve_review(done, state, RULES)
        support = support_sets(initial.plan.eligible, ballots, initial.plan.order)
        expected = {d for d in support if len(support[d]) >= threshold}
        assert result.flagged_drawings == expected
        assert len(expected) <= max_confirmable([quota] * (n - 1), threshold, n)
        for player in initial.plan.players:
            sequence = [len(support[d]) for d in initial.plan.order if d in ballots.get(player, ())]
            streak, pending, points = reviewer_transition(policy.name, 0, sequence, threshold, 99)
            assert result.ledger.reviewers.get(player, ReviewerRecord()) == ReviewerRecord(
                streak, pending
            )
            author = next(
                d for d, author_id in initial.plan.drawing_authors.items() if author_id == player
            )
            assert result.penalty_delta[player] == points + RULES.author_first_violation * (
                author in expected
            )
        for reference in (d for d in initial.plan.order if d != "d0"):
            galleries = review_galleries(result, reference)
            if reference in expected:
                assert (galleries.voting, galleries.safe_label, galleries.guessing) == (
                    (),
                    None,
                    (),
                )
            else:
                assert galleries.voting == initial.plan.order
                assert galleries.safe_label == reference
                assert set(galleries.guessing) == set(initial.plan.order) - expected
                assert set(galleries.newly_visible_to_spy) == set(galleries.guessing) - {
                    reference,
                    "d0",
                }


def test_batch_has_one_deadline_for_two_independent_targets_and_global_quota():
    state, initial = session_for(6, ReviewSettings(ReviewerPolicy.M1, 2))
    first, second = initial.batches[0]
    outside = initial.batches[1][0]
    assert initial.closes_at_ms == 8100
    with pytest.raises(RuleError, match="unfinished"):
        resolve_review(initial, state, RULES)
    with pytest.raises(RuleError, match="still open"):
        initial.lock(**event(initial, now_ms=8099))
    for invalid in ({"attempt_id": 2}, {"match_id": "old"}, {"step": -1}, {"now_ms": 99}):
        with pytest.raises(RuleError, match="Stale"):
            initial.report(**event(initial, **invalid), player="p1", drawing=first)
    with pytest.raises(RuleError, match="expired"):
        initial.report(**event(initial, now_ms=8100), player="p1", drawing=first)
    for player, drawing in (("p0", first), ("outsider", first), ("p1", outside)):
        with pytest.raises(RuleError, match="Ineligible"):
            initial.report(**event(initial), player=player, drawing=drawing)
    after_first = initial.report(**event(initial), player="p1", drawing=first)
    with pytest.raises(RuleError, match="Duplicate"):
        after_first.report(**event(after_first), player="p1", drawing=first)
    full = after_first.report(**event(after_first, now_ms=8099), player="p1", drawing=second)
    assert initial.votes == {}
    assert full.view_for("p1").flags_left == 0
    assert full.view_for("p2").flags_left == 2
    next_batch = full.lock(**event(full, now_ms=8200))
    assert next_batch.closes_at_ms == 16200
    with pytest.raises(RuleError, match="Stale"):
        next_batch.lock(**event(full, now_ms=8200))
    with pytest.raises(RuleError, match="quota"):
        next_batch.report(**event(next_batch), player="p1", drawing=outside)
    with pytest.raises(TypeError):
        next_batch.votes["p1"] = ()


@pytest.mark.parametrize("n", range(4, 11))
def test_suspensions_preserve_single_target_attainability_and_defer_remaining(n: int):
    ledger = ModerationLedger(reviewers={f"p{i}": ReviewerRecord(0, 2) for i in range(1, n)})
    for policy in ReviewerPolicy:
        state, initial = session_for(n, ReviewSettings(policy), ledger=ledger)
        assert len(initial.plan.eligible) == (
            n - 1 if policy is ReviewerPolicy.M1 else limits(n)[1]
        )
        assert (
            max_confirmable([initial.plan.quota] * len(initial.plan.eligible), limits(n)[1], n) >= 1
        )
        selections = {p: ("d1",) for p in initial.plan.eligible}
        result = resolve_review(submit(initial, selections), state, RULES)
        assert result.flagged_drawings == {"d1"}
        for player in ledger.reviewers:
            assert result.ledger.reviewers[player].pending_suspensions == 2 - int(
                player in initial.plan.suspended
            )


def test_small_enumeration_checks_capacity_with_unequal_quotas():
    for quotas in product(range(4), repeat=3):
        for threshold in (1, 2, 3):
            assert max_confirmable(list(quotas), threshold, 3) == maximum_by_enumeration(
                list(quotas), threshold, 3
            )


def commit(state: CommittedState, session: ReviewSession, reference: str = "d1"):
    review = resolve_review(session, state, RULES)
    return settle_round(
        state=state,
        match_id=state.match_id,
        attempt_id=session.plan.attempt_id,
        players=session.plan.players,
        spy=session.plan.spy,
        drawing_authors=session.plan.drawing_authors,
        reference_drawing=reference,
        review=review,
        rules=RULES,
        outcome=None if reference in review.flagged_drawings else BallotResult({}, False),
    )


def test_low_support_is_per_committed_attempt_and_two_reporters_evade_it():
    settings = ReviewSettings(ReviewerPolicy.M2, batch_size=2, low_support_trigger=2)
    state, initial = session_for(7, settings)
    first = commit(state, submit(initial, {"p1": ("d2", "d3")}))
    assert first.state.ledger.reviewers["p1"] == ReviewerRecord(1)
    second_state, second = session_for(7, settings, state=first.state.begin_attempt())
    disputed = commit(second_state, submit(second, {"p1": ("d2",), "p2": ("d2",)}))
    assert disputed.state.ledger.reviewers["p1"] == ReviewerRecord(1)
    assert disputed.state.ledger.reviewers["p2"] == ReviewerRecord()
    third_state, third = session_for(7, settings, state=disputed.state.begin_attempt())
    third_finished = submit(third, {"p1": ("d2",)})
    pending = resolve_review(third_finished, third_state, RULES)
    assert pending.ledger.reviewers["p1"] == ReviewerRecord(0, 1)
    interrupted = settle_void_disconnect(
        state=third_state, match_id="game", attempt_id=3, players=third.plan.players
    )
    assert interrupted.state.ledger.reviewers["p1"] == ReviewerRecord(1)
    with pytest.raises(RuleError, match="No matching open attempt"):
        commit(interrupted.state, third_finished)
    limited = commit(third_state, third_finished)
    assert limited.state.ledger.reviewers["p1"] == ReviewerRecord(0, 1)
    assert all(delta == 0 for delta in limited.disciplinary_delta.values())
    next_state, next_session = session_for(7, settings, state=limited.state.begin_attempt())
    assert "p1" in next_session.plan.suspended
    assert next_session.view_for("p1").flags_left == 0
    assert (
        commit(next_state, submit(next_session, {})).state.ledger.reviewers["p1"]
        == ReviewerRecord()
    )


@pytest.mark.parametrize("policy", ReviewerPolicy)
@pytest.mark.parametrize("reference_flagged", (True, False))
def test_atomic_commit_normal_reference_void_disconnect_and_replay(policy, reference_flagged):
    state, initial = session_for(6, ReviewSettings(policy, 2))
    target = "d1" if reference_flagged else "d3"
    finished = submit(initial, {p: (target,) for p in initial.plan.eligible})
    review_first = commit(state, finished)
    disconnect_first = settle_void_disconnect(
        state=state, match_id=state.match_id, attempt_id=1, players=initial.plan.players
    )
    assert disconnect_first.status is RoundStatus.VOID_DISCONNECT
    assert disconnect_first.state.ledger == state.ledger
    assert disconnect_first.state.board == state.board
    assert disconnect_first.state.spy_history == state.spy_history
    assert disconnect_first.state.progress.completed_rounds == 0
    assert review_first.state.progress.attempts_settled == 1
    assert review_first.disciplinary_delta[initial.plan.drawing_authors[target]] == -15
    assert initial.plan.drawing_authors[target] in review_first.state.ledger.authors
    if reference_flagged:
        assert review_first.status is RoundStatus.VOID_REFERENCE
        assert review_first.state.progress.completed_rounds == 0
        assert review_first.state.spy_history == state.spy_history
    else:
        assert review_first.status is RoundStatus.SCORED
        assert review_first.state.progress.completed_rounds == 1
        assert review_first.normal_delta == score_ballots(
            initial.plan.players, initial.plan.spy, "p1", {}, False, RULES
        )
    with pytest.raises(RuleError, match="No matching open attempt"):
        commit(disconnect_first.state, finished)
    _, next_attempt = session_for(6, initial.settings, state=disconnect_first.state.begin_attempt())
    with pytest.raises(RuleError, match="No matching open attempt"):
        commit(disconnect_first.state.begin_attempt(), finished)
    with pytest.raises(RuleError, match="Stale"):
        next_attempt.report(**event(initial), player="p1", drawing=target)
    with pytest.raises(RuleError, match="No matching open attempt"):
        settle_void_disconnect(
            state=review_first.state,
            match_id=state.match_id,
            attempt_id=1,
            players=initial.plan.players,
        )


def test_strategy_counterexamples_and_visibility_are_not_truth():
    state, initial = session_for(10, ReviewSettings(ReviewerPolicy.M2, 2))
    targets = ("d2", "d3", "d4", "d5")
    minority = {"p1": targets, "p2": targets}
    result = resolve_review(submit(initial, minority), state, RULES)
    assert all(result.ledger.reviewers[p] == ReviewerRecord() for p in minority)
    assert not result.flagged_drawings
    majority = {p: targets for p in sorted(initial.plan.eligible)[: initial.plan.threshold]}
    result = resolve_review(submit(initial, majority), state, RULES)
    assert result.flagged_drawings == set(targets)
    assert len(review_galleries(result, "d1").newly_visible_to_spy) == 4
    # The same ballots would also hide a reference if one of these drawings was selected.
    assert not review_galleries(result, "d2").guessing

    first_targets = set()
    for seed in range(12):
        small_state, small = session_for(4, ReviewSettings(ReviewerPolicy.M1), order_seed=seed)
        scarce = [drawing for drawing in small.plan.order if drawing in {"d2", "d3"}]
        done = submit(small, {p: (scarce[0],) for p in small.plan.eligible})
        result = resolve_review(done, small_state, RULES)
        assert result.flagged_drawings == {scarce[0]}
        first_targets.add(scarce[0])
    assert first_targets == {"d2", "d3"}


def test_success_and_singleton_order_bias_in_original_but_not_low_support():
    votes = {"p1": ("d2", "d3"), "p2": ("d3",), "p3": ("d3",), "p4": ("d3",)}
    ledger = ModerationLedger(reviewers={"p1": ReviewerRecord(2)})
    different_orders = set()
    for seed in range(12):
        for policy in (ReviewerPolicy.M0, ReviewerPolicy.M2):
            state, initial = session_for(
                7, ReviewSettings(policy, 2), ledger=ledger, order_seed=seed
            )
            result = resolve_review(submit(initial, votes), state, RULES)
            assert result.flagged_drawings == {"d3"}
            if policy is ReviewerPolicy.M2:
                assert result.penalty_delta["p1"] == 0
                assert result.ledger.reviewers["p1"] == ReviewerRecord()
            else:
                early = initial.plan.order.index("d2") < initial.plan.order.index("d3")
                assert result.penalty_delta["p1"] == (-3 if early else 0)
                assert result.ledger.reviewers["p1"] == ReviewerRecord(0 if early else 1)
                different_orders.add(early)
    assert different_orders == {True, False}


def policy_report() -> None:
    """Compare ledger policies on paired committed attempts with fixed player behavior."""
    print("policy,coalition,attempts,tpr%,fpr%,void%,reviewer-points,suspensions")
    for policy, coalition in product(("M0", "M1", "M2"), (0, 1, 2)):
        rng = Random(20261131)
        attempts = hits = false_hits = clean = voids = points = served = 0
        for n in range(4, 11):
            quota, threshold = limits(n)
            drawings = tuple(str(i) for i in range(n))
            voters = drawings[1:]
            for _ in range(150):
                history = dict.fromkeys(voters, 0)
                queued = dict.fromkeys(voters, 0)
                for _ in range(8):
                    # Keep the spy and roster fixed to isolate policy effects.
                    order = rng.sample(drawings, n)
                    reference = rng.choice(voters)
                    truth = rng.choice(drawings)
                    blind_target = rng.choice(drawings)
                    priority = rng.sample(voters, len(voters))
                    restricted = set([v for v in priority if queued[v]][: len(voters) - threshold])
                    reports = {}
                    attempts += 1
                    clean += n - 1
                    for voter in voters:
                        submitted = tuple(
                            d for d in order if rng.random() < (0.80 if d == truth else 0.10)
                        )
                        if voter in restricted:
                            served += 1
                            queued[voter] -= 1
                            continue
                        reports[voter] = (
                            (blind_target,) if int(voter) <= coalition else submitted[:quota]
                        )
                    support = support_sets(voters, reports, drawings)
                    flagged = {d for d in drawings if len(support[d]) >= threshold}
                    hits += truth in flagged
                    false_hits += len(flagged - {truth})
                    voids += reference in flagged
                    for voter in reports:
                        outcomes = [len(support[d]) for d in order if d in reports[voter]]
                        history[voter], added, delta = reviewer_transition(
                            policy, history[voter], outcomes, threshold
                        )
                        queued[voter] += added
                        points += delta
        print(
            policy,
            coalition,
            attempts,
            f"{100 * hits / attempts:.2f}",
            f"{100 * false_hits / clean:.2f}",
            f"{100 * voids / attempts:.2f}",
            points,
            served,
            sep=",",
        )


if __name__ == "__main__":
    synthetic_report()
    policy_report()
