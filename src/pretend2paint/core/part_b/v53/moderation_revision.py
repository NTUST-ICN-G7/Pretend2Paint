"""Server-private post-Demo research for review batches and reviewer policy."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from random import Random
from types import MappingProxyType

from pretend2paint.common.types import PlayerId

from ..config import ScoreRules
from ..moderation import ModerationLedger, ReviewerRecord, restrict_ledger
from ..types import DrawingId, RuleError
from .review import (
    ReviewPlan,
    ReviewResolution,
    _author_results,
    _validated_counts,
    plan_review,
    review_round,
)
from .rounds import CommittedState, _check_open


class ReviewerPolicy(StrEnum):
    """Policy selected once per research match."""

    M0 = "original"
    M1 = "quota_only"
    M2 = "low_support"


@dataclass(frozen=True)
class ReviewSettings:
    """Candidate parameters. None keeps M2 observational, with no quota restriction."""

    policy: ReviewerPolicy
    batch_size: int = 1
    pair_seconds: int = 8
    low_support_trigger: int | None = None
    suspension_attempts: int = 1

    def __post_init__(self) -> None:
        if (
            not isinstance(self.policy, ReviewerPolicy)
            or type(self.batch_size) is not int
            or self.batch_size not in (1, 2)
            or type(self.pair_seconds) is not int
            or self.pair_seconds not in (7, 8)
            or type(self.suspension_attempts) is not int
            or self.suspension_attempts < 1
            or (
                self.low_support_trigger is not None
                and (
                    self.policy is not ReviewerPolicy.M2
                    or type(self.low_support_trigger) is not int
                    or self.low_support_trigger < 2
                )
            )
        ):
            raise RuleError("Invalid research review settings")


@dataclass(frozen=True)
class ReviewBatchView:
    """Recipient's review metadata. Core A supplies only the corresponding anonymous drawings."""

    step: int
    total: int
    drawings: tuple[DrawingId, ...]
    closes_at_ms: int
    flags_left: int


@dataclass(frozen=True)
class ReviewSession:
    """One immutable in-progress attempt; only the referee may retain or replace it."""

    plan: ReviewPlan
    settings: ReviewSettings
    batches: tuple[tuple[DrawingId, ...], ...]
    step: int
    opened_at_ms: int
    votes: Mapping[PlayerId, tuple[DrawingId, ...]] = field(
        default_factory=lambda: MappingProxyType({})
    )

    @property
    def finished(self) -> bool:
        """Whether every batch was locked."""
        return self.step == len(self.batches)

    @property
    def closes_at_ms(self) -> int:
        """Return the hard cutoff for the current batch in referee clock units."""
        if self.finished:
            raise RuleError("Review is already closed")
        duration = self.settings.pair_seconds if len(self.batches[self.step]) == 2 else 5
        return self.opened_at_ms + 1000 * duration

    def view_for(self, player: PlayerId) -> ReviewBatchView | None:
        """Expose only current anonymous IDs and the recipient's own remaining quota."""
        if self.finished or player == self.plan.spy or player not in self.plan.players:
            return None
        remaining = (
            self.plan.quota - len(self.votes.get(player, ())) if player in self.plan.eligible else 0
        )
        return ReviewBatchView(
            self.step, len(self.batches), self.batches[self.step], self.closes_at_ms, remaining
        )

    def report(
        self,
        *,
        match_id: str,
        attempt_id: int,
        step: int,
        now_ms: int,
        player: PlayerId,
        drawing: DrawingId,
    ) -> ReviewSession:
        """Accept one distinct report from an eligible player before the batch cutoff."""
        self._check_batch(match_id, attempt_id, step, now_ms)
        if now_ms >= self.closes_at_ms:
            raise RuleError("Review batch has expired")
        if player not in self.plan.eligible or drawing not in self.batches[self.step]:
            raise RuleError("Ineligible reviewer or drawing outside current batch")
        reports = self.votes.get(player, ())
        if drawing in reports or len(reports) >= self.plan.quota:
            raise RuleError("Duplicate report or quota exceeded")
        return replace(self, votes=MappingProxyType({**self.votes, player: (*reports, drawing)}))

    def lock(self, *, match_id: str, attempt_id: int, step: int, now_ms: int) -> ReviewSession:
        """Lock an expired batch and start the next batch's own timer at this event."""
        self._check_batch(match_id, attempt_id, step, now_ms)
        if now_ms < self.closes_at_ms:
            raise RuleError("Review batch is still open")
        return replace(self, step=self.step + 1, opened_at_ms=now_ms)

    def _check_batch(self, match_id: str, attempt_id: int, step: int, now_ms: int) -> None:
        if (
            self.finished
            or match_id != self.plan.match_id
            or type(attempt_id) is not int
            or attempt_id != self.plan.attempt_id
            or type(step) is not int
            or step != self.step
            or type(now_ms) is not int
            or now_ms < self.opened_at_ms
        ):
            raise RuleError("Stale or invalid review batch event")


def begin_review(
    *,
    state: CommittedState,
    players: Sequence[PlayerId],
    spy: PlayerId,
    drawing_authors: Mapping[DrawingId, PlayerId],
    rng: Random,
    settings: ReviewSettings,
    now_ms: int,
) -> ReviewSession:
    """Freeze eligibility and shuffle all drawings without using the reference identity."""
    attempt_id = state.progress.current_attempt_id
    people = _check_open(state, state.match_id, attempt_id, players)
    if type(now_ms) is not int or now_ms < 0:
        raise RuleError("Invalid review clock")
    plan = plan_review(
        players=people,
        spy=spy,
        drawing_authors=drawing_authors,
        ledger=restrict_ledger(state.ledger, people),
        rng=rng,
        match_id=state.match_id,
        attempt_id=attempt_id,
    )
    if settings.policy is ReviewerPolicy.M1:
        plan = replace(plan, eligible=plan.eligible | plan.suspended, suspended=frozenset())
    size = settings.batch_size
    batches = tuple(plan.order[i : i + size] for i in range(0, len(plan.order), size))
    return ReviewSession(plan, settings, batches, 0, now_ms)


def resolve_review(
    session: ReviewSession, state: CommittedState, scores: ScoreRules
) -> ReviewResolution:
    """Calculate pending records after final lock. Settlement owns the commit."""
    if not session.finished:
        raise RuleError("Review has unfinished batches")
    plan = session.plan
    _check_open(state, plan.match_id, plan.attempt_id, plan.players)
    ledger = restrict_ledger(state.ledger, plan.players)
    settings = session.settings
    if settings.policy is ReviewerPolicy.M0:
        return review_round(
            plan=plan,
            current_match_id=state.match_id,
            current_attempt_id=plan.attempt_id,
            drawing_authors=plan.drawing_authors,
            votes=session.votes,
            ledger=ledger,
            scores=scores,
        )

    counts = _validated_counts(
        plan,
        state.match_id,
        plan.attempt_id,
        plan.drawing_authors,
        session.votes,
        ledger,
        suspensions_enabled=settings.policy is ReviewerPolicy.M2,
    )
    flagged = frozenset(drawing for drawing, count in counts.items() if count >= plan.threshold)
    authors, penalties, removed = _author_results(plan, flagged, scores)
    reviewers = dict(ledger.reviewers)
    if settings.policy is ReviewerPolicy.M2:
        for player in plan.players:
            record = ledger.reviewers.get(player, ReviewerRecord())
            streak = record.failure_streak
            pending = record.pending_suspensions - int(player in plan.suspended)
            reports = session.votes.get(player, ())
            if any(drawing in flagged for drawing in reports):
                streak = 0
            elif any(counts[drawing] == 1 for drawing in reports):
                streak += 1
                if (
                    settings.low_support_trigger is not None
                    and streak >= settings.low_support_trigger
                ):
                    streak = 0
                    pending += settings.suspension_attempts
            reviewers[player] = ReviewerRecord(streak, pending)
    return ReviewResolution(plan, flagged, penalties, removed, ModerationLedger(authors, reviewers))


@dataclass(frozen=True)
class ReviewGalleries:
    """Anonymous labels for the two distinct post-review recipients."""

    voting: tuple[DrawingId, ...]
    safe_label: DrawingId | None
    guessing: tuple[DrawingId, ...]
    newly_visible_to_spy: tuple[DrawingId, ...]


def review_galleries(result: ReviewResolution, reference: DrawingId) -> ReviewGalleries:
    """Build post-review galleries, or return no galleries for a reference void."""
    plan = result.plan
    if reference not in plan.drawing_authors or plan.drawing_authors[reference] == plan.spy:
        raise RuleError("Reference must be a civilian drawing")
    if reference in result.flagged_drawings:
        return ReviewGalleries((), None, (), ())
    guessing = tuple(
        drawing for drawing in plan.order if result.may_show_to_spy_before_guess(drawing)
    )
    new = tuple(
        drawing
        for drawing in guessing
        if drawing != reference and plan.drawing_authors[drawing] != plan.spy
    )
    return ReviewGalleries(plan.order, reference, guessing, new)
