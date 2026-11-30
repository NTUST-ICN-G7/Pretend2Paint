"""Immutable suspicion and formal report batches on the referee clock."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from random import Random
from types import MappingProxyType

from ...config import ScoreRules
from ...moderation import ModerationLedger
from ...types import DrawingId, PlayerId, RuleError
from ..moderation_revision import ReviewBatchView, ReviewerPolicy, ReviewSession, ReviewSettings
from ..moderation_revision import begin_review as begin_revision_one
from ..review import ReviewResolution, _author_results
from ..rounds import CommittedState, _check_open
from .adaptation import History, Mark, QuotaPolicy, ReputationPolicy, allocate, reputation


@dataclass(frozen=True)
class ReviewPolicy:
    """Research parameters selected before opening an attempt."""

    quota: QuotaPolicy = QuotaPolicy()
    reputation: ReputationPolicy = ReputationPolicy()
    allow_suspicion: bool = False
    editable: bool = False
    pair_seconds: int = 8
    batch_size: int = 1


@dataclass(frozen=True)
class MarkBatch:
    """One recipient's anonymous review batch and their own choices."""

    batch: ReviewBatchView
    marks: tuple[Mark, ...]


@dataclass(frozen=True)
class Review:
    """Private state. The referee retains the latest instance after each accepted event."""

    clock: ReviewSession
    policy: ReviewPolicy
    quotas: Mapping[PlayerId, int]
    marks: Mapping[tuple[PlayerId, DrawingId], Mark]
    sequences: Mapping[PlayerId, int]

    def remaining(self, player: PlayerId) -> int:
        """Count unused report slots across every batch of this attempt."""
        return self.quotas.get(player, 0) - sum(
            voter == player and mark is Mark.REPORT for (voter, _), mark in self.marks.items()
        )

    def view_for(self, player: PlayerId) -> MarkBatch | None:
        """Never expose the spy's role, the reference, others' marks or others' quota."""
        view = self.clock.view_for(player)
        if view is None:
            return None
        return MarkBatch(
            replace(view, flags_left=self.remaining(player)),
            tuple(self.marks.get((player, d), Mark.CLEAR) for d in view.drawings),
        )

    def set_mark(
        self,
        *,
        match_id: str,
        attempt_id: int,
        step: int,
        now_ms: int,
        player: PlayerId,
        drawing: DrawingId,
        mark: Mark,
        sequence: int,
    ) -> Review:
        """Apply a fresh, authenticated, in-batch event. An editable cancellation refunds."""
        self.clock._check_batch(match_id, attempt_id, step, now_ms)
        if (
            now_ms >= self.clock.closes_at_ms
            or player not in self.quotas
            or drawing not in self.clock.batches[step]
            or not isinstance(mark, Mark)
            or (mark is Mark.SUSPECT and not self.policy.allow_suspicion)
            or type(sequence) is not int
            or sequence <= self.sequences.get(player, 0)
        ):
            raise RuleError("Invalid or stale mark event")
        key = (player, drawing)
        old = self.marks.get(key, Mark.CLEAR)
        if old is mark or (old is not Mark.CLEAR and not self.policy.editable):
            raise RuleError("Duplicate or locked mark")
        if mark is Mark.REPORT and not self.remaining(player):
            raise RuleError("Report quota exhausted")
        marks = dict(self.marks)
        if mark is Mark.CLEAR:
            del marks[key]
        else:
            marks[key] = mark
        return replace(
            self,
            marks=MappingProxyType(marks),
            sequences=MappingProxyType({**self.sequences, player: sequence}),
        )

    def lock(self, *, match_id: str, attempt_id: int, step: int, now_ms: int) -> Review:
        """Lock this batch, including all final marks, and advance independently."""
        return replace(
            self,
            clock=self.clock.lock(
                match_id=match_id, attempt_id=attempt_id, step=step, now_ms=now_ms
            ),
        )


def open_review(
    *,
    state: CommittedState,
    history: Mapping[PlayerId, History],
    players: Sequence[PlayerId],
    spy: PlayerId,
    authors: Mapping[DrawingId, PlayerId],
    rng: Random,
    policy: ReviewPolicy,
    now_ms: int,
) -> Review:
    """Create a reference-blind schedule and freeze adaptive quotas for civilian reviewers."""
    clock = begin_revision_one(
        state=state,
        players=players,
        spy=spy,
        drawing_authors=authors,
        rng=rng,
        settings=ReviewSettings(ReviewerPolicy.M1, policy.batch_size, policy.pair_seconds),
        now_ms=now_ms,
    )
    electorate = tuple(p for p in clock.plan.players if p != spy)
    ranks = {p: reputation(history.get(p, ()), policy.reputation) for p in electorate}
    quotas = allocate(electorate, ranks, policy.quota, rng)
    return Review(clock, policy, quotas, MappingProxyType({}), MappingProxyType({}))


def resolve(
    review: Review, state: CommittedState, rules: ScoreRules
) -> tuple[ReviewResolution, Mapping[DrawingId, frozenset[PlayerId]]]:
    """Use only formal reports for author consequences and return private supporter sets."""
    plan = review.clock.plan
    _check_open(state, plan.match_id, plan.attempt_id, plan.players)
    if not review.clock.finished:
        raise RuleError("Review is still open")
    supporters: dict[DrawingId, set[PlayerId]] = {d: set() for d in plan.order}
    for (player, drawing), mark in review.marks.items():
        if mark is Mark.REPORT:
            supporters[drawing].add(player)
    counts = Counter({drawing: len(voters) for drawing, voters in supporters.items()})
    flagged = frozenset(d for d in plan.order if counts[d] >= plan.threshold)
    authors, penalties, removed = _author_results(plan, flagged, rules)
    pending = ReviewResolution(
        plan, flagged, penalties, removed, ModerationLedger(authors, plan.prior_ledger.reviewers)
    )
    return pending, MappingProxyType({d: frozenset(voters) for d, voters in supporters.items()})
