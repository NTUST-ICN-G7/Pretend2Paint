"""Atomic candidate accounting composed with the existing round transition."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from random import Random
from types import MappingProxyType

from ...config import ScoreRules
from ...rules import apply_scores
from ...types import DrawingId, PlayerId, RuleError
from ..rounds import BallotResult, CommittedState, RoundStatus, settle_round, settle_void_disconnect
from .adaptation import History, observe
from .economy import EconomyPolicy, EliminationReward, ReportReward, Transfers, redistribute
from .review import Review, ReviewPolicy, open_review, resolve
from .scoring import GamePoints, GameScorePolicy, game_points

_DEFAULT_SCORE_RULES = ScoreRules()


class ReferencePolicy(StrEnum):
    """Candidate accounting policies when the reference drawing is confirmed."""

    AUTHOR_ONLY = "author_only"
    LIMITED = "limited"
    FULL = "full"
    REPUTATION_ONLY = "reputation_only"


@dataclass(frozen=True)
class Snapshot:
    """One authority-owned snapshot with private evidence and removal history."""

    game: CommittedState
    history: Mapping[PlayerId, History] = field(default_factory=dict)
    removed_history: Mapping[PlayerId, int] = field(default_factory=dict)
    reference_reward_paid: int = 0

    def __post_init__(self) -> None:
        object.__setattr__(self, "history", MappingProxyType(dict(self.history)))
        object.__setattr__(self, "removed_history", MappingProxyType(dict(self.removed_history)))

    def begin_attempt(self) -> Snapshot:
        """Advance an existing match without touching the committed accounting."""
        return replace(self, game=self.game.begin_attempt())


@dataclass(frozen=True)
class SettlementPolicy:
    """Independent normal, economy and reference-void switches for ablation."""

    economy: EconomyPolicy = EconomyPolicy()
    score: GameScorePolicy = GameScorePolicy()
    reference: ReferencePolicy = ReferencePolicy.AUTHOR_ONLY
    reference_match_cap: int = 5
    reputation_enabled: bool = True


@dataclass(frozen=True)
class Attempt:
    """Bind a review and its eventual resolution to the exact open snapshot."""

    source: Snapshot
    review: Review

    def open_for(self, state: Snapshot, *, match_id: str, attempt_id: int) -> None:
        """Reject stale, competing or duplicate commit requests against the latest snapshot."""
        plan = self.review.clock.plan
        if state is not self.source or match_id != plan.match_id or attempt_id != plan.attempt_id:
            raise RuleError("Stale or already settled attempt")


@dataclass(frozen=True)
class Accounting:
    """Outcome and atomic committed snapshot, with private component receipts."""

    status: RoundStatus
    state: Snapshot
    normal: GamePoints
    penalty: Mapping[PlayerId, int]
    transfers: Transfers
    removed: frozenset[PlayerId]
    below_minimum: bool


def begin(
    *,
    state: Snapshot,
    players: Sequence[PlayerId],
    spy: PlayerId,
    authors: Mapping[DrawingId, PlayerId],
    rng: Random,
    review_policy: ReviewPolicy,
    now_ms: int,
) -> Attempt:
    """Start review only for an open attempt and a roster of active players."""
    if state.removed_history.keys() & set(players):
        raise RuleError("Removed players cannot return to the research roster")
    return Attempt(
        state,
        open_review(
            state=state.game,
            history=state.history,
            players=players,
            spy=spy,
            authors=authors,
            rng=rng,
            policy=review_policy,
            now_ms=now_ms,
        ),
    )


def commit(
    state: Snapshot,
    attempt: Attempt,
    *,
    match_id: str,
    attempt_id: int,
    reference: DrawingId,
    outcome: BallotResult | None,
    policy: SettlementPolicy,
    rules: ScoreRules = _DEFAULT_SCORE_RULES,
) -> Accounting:
    """Compute a single normal or reference-void transition without mutating the source."""
    attempt.open_for(state, match_id=match_id, attempt_id=attempt_id)
    if (
        type(policy.reference_match_cap) is not int
        or policy.reference_match_cap < 0
        or not isinstance(policy.reference, ReferencePolicy)
    ):
        raise RuleError("Invalid reference-void policy")
    review = attempt.review
    plan = review.clock.plan
    result, voters = resolve(review, state.game, rules)
    reference_void = reference in result.flagged_drawings
    if reference_void and policy.reference is ReferencePolicy.REPUTATION_ONLY:
        result = replace(
            result,
            penalty_delta=dict.fromkeys(plan.players, 0),
            removed_players=frozenset(),
            ledger=plan.prior_ledger,
        )
    base = settle_round(
        state=state.game,
        match_id=match_id,
        attempt_id=attempt_id,
        players=plan.players,
        spy=plan.spy,
        drawing_authors=plan.drawing_authors,
        reference_drawing=reference,
        review=result,
        rules=rules,
        outcome=outcome,
    )
    zeros = MappingProxyType(dict.fromkeys(plan.players, 0))
    normal = (
        GamePoints(zeros, zeros, zeros, zeros)
        if outcome is None
        else game_points(
            plan.players,
            plan.spy,
            plan.drawing_authors[reference],
            outcome.ballots,
            outcome.guess_correct,
            rules,
            policy.score,
        )
    )
    balance = dict(state.game.board)
    for delta in (
        normal.outcome,
        normal.voting,
        normal.deception,
        normal.guess,
        result.penalty_delta,
    ):
        balance = apply_scores(balance, delta)

    economy = policy.economy
    cap = None
    if reference_void:
        if policy.reference is ReferencePolicy.LIMITED:
            economy = replace(economy, elimination=EliminationReward.E0)
            cap = max(0, policy.reference_match_cap - state.reference_reward_paid)
        elif policy.reference is not ReferencePolicy.FULL:
            economy = replace(economy, report=ReportReward.R0, elimination=EliminationReward.E0)
    transfers = redistribute(
        policy=economy,
        balance=balance,
        penalties=result.penalty_delta,
        removed=result.removed_players,
        report_cap=cap,
        supporters={plan.drawing_authors[d]: voters[d] for d in result.flagged_drawings},
    )
    for delta in (transfers.reports, transfers.elimination, transfers.outgoing):
        balance = apply_scores(balance, delta)

    history = state.history
    if policy.reputation_enabled:
        history = observe(
            history=history,
            marks=review.marks,
            authors=plan.drawing_authors,
            support={d: len(v) for d, v in voters.items()},
            threshold=plan.threshold,
            policy=review.policy.reputation,
        )
    snapshot = Snapshot(
        replace(base.state, board=balance),
        history,
        {**state.removed_history, **transfers.historical},
        state.reference_reward_paid + (sum(transfers.reports.values()) if reference_void else 0),
    )
    return Accounting(
        base.status,
        snapshot,
        normal,
        result.penalty_delta,
        transfers,
        result.removed_players,
        len(plan.players) - len(result.removed_players) < 4,
    )


def disconnect(
    state: Snapshot, *, match_id: str, attempt_id: int, players: Sequence[PlayerId]
) -> Snapshot:
    """Close using only previously committed data, even if all batches were already locked."""
    result = settle_void_disconnect(
        state=state.game, match_id=match_id, attempt_id=attempt_id, players=players
    )
    return replace(state, game=result.state)
