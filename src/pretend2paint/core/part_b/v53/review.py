"""Plan private candidate review once and resolve it without drawing new randomness."""

import random
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from pretend2paint.common.types import PlayerId

from ..config import ScoreRules
from ..moderation import AuthorRecord, ModerationLedger, ReviewerRecord, _validate_ledger
from ..types import DrawingId, RuleError
from .voting import candidate_players


def freeze_ledger(ledger: ModerationLedger) -> ModerationLedger:
    """Return a private ledger snapshot detached from the caller's mappings."""
    return ModerationLedger(
        MappingProxyType(dict(ledger.authors)), MappingProxyType(dict(ledger.reviewers))
    )


def _limits(players: tuple[PlayerId, ...]) -> tuple[int, int]:
    n = len(players)
    return (n - 2) // 2, (2 * (n - 1) + 2) // 3


@dataclass(frozen=True)
class ReviewPlan:
    """Server-private review order and eligibility for exactly one attempt."""

    match_id: str
    attempt_id: int
    players: tuple[PlayerId, ...]
    spy: PlayerId
    drawing_authors: Mapping[DrawingId, PlayerId]
    order: tuple[DrawingId, ...]
    eligible: frozenset[PlayerId]
    suspended: frozenset[PlayerId]
    quota: int
    threshold: int
    prior_ledger: ModerationLedger

    def __post_init__(self) -> None:
        object.__setattr__(self, "players", tuple(self.players))
        object.__setattr__(self, "drawing_authors", MappingProxyType(dict(self.drawing_authors)))
        object.__setattr__(self, "order", tuple(self.order))
        object.__setattr__(self, "eligible", frozenset(self.eligible))
        object.__setattr__(self, "suspended", frozenset(self.suspended))
        object.__setattr__(self, "prior_ledger", freeze_ledger(self.prior_ledger))


@dataclass(frozen=True)
class ReviewResolution:
    """Private pending penalties, removals and persistent reviewer records."""

    plan: ReviewPlan
    flagged_drawings: frozenset[DrawingId]
    penalty_delta: Mapping[PlayerId, int]
    removed_players: frozenset[PlayerId]
    ledger: ModerationLedger

    def __post_init__(self) -> None:
        object.__setattr__(self, "flagged_drawings", frozenset(self.flagged_drawings))
        object.__setattr__(self, "penalty_delta", MappingProxyType(dict(self.penalty_delta)))
        object.__setattr__(self, "removed_players", frozenset(self.removed_players))
        object.__setattr__(self, "ledger", freeze_ledger(self.ledger))

    def may_show_to_spy_before_guess(self, drawing_id: DrawingId) -> bool:
        """Allow an existing drawing only when the review did not flag it."""
        return drawing_id in self.plan.drawing_authors and drawing_id not in self.flagged_drawings

    @property
    def attempt_id(self) -> int:
        """Identify the attempt this pending result belongs to."""
        return self.plan.attempt_id


def plan_review(
    *,
    players: Sequence[PlayerId],
    spy: PlayerId,
    drawing_authors: Mapping[DrawingId, PlayerId],
    ledger: ModerationLedger,
    rng: random.Random,
    match_id: str,
    attempt_id: int,
) -> ReviewPlan:
    """Select a stable order and apply only suspensions that keep the threshold attainable."""
    people = candidate_players(players)
    if not isinstance(match_id, str) or not match_id.strip():
        raise RuleError("Expected a match ID")
    _validate_inputs(people, spy, drawing_authors, ledger, attempt_id)
    quota, threshold = _limits(people)
    civilians = tuple(player for player in people if player != spy)
    pending = [
        player
        for player in civilians
        if ledger.reviewers.get(player, ReviewerRecord()).pending_suspensions
    ]
    order = list(drawing_authors)
    rng.shuffle(order)
    rng.shuffle(pending)
    suspended = frozenset(pending[: len(civilians) - threshold])
    return ReviewPlan(
        match_id,
        attempt_id,
        people,
        spy,
        drawing_authors,
        tuple(order),
        frozenset(civilians) - suspended,
        suspended,
        quota,
        threshold,
        ledger,
    )


def _validate_inputs(
    players: tuple[PlayerId, ...],
    spy: PlayerId,
    drawing_authors: Mapping[DrawingId, PlayerId],
    ledger: ModerationLedger,
    attempt_id: int,
) -> None:
    if type(attempt_id) is not int or attempt_id <= 0 or spy not in players:
        raise RuleError("Invalid review attempt or spy")
    if (
        not isinstance(drawing_authors, Mapping)
        or len(drawing_authors) != len(players)
        or any(not isinstance(drawing, str) or not drawing.strip() for drawing in drawing_authors)
        or any(not isinstance(author, str) for author in drawing_authors.values())
        or set(drawing_authors.values()) != set(players)
    ):
        raise RuleError("One drawing per active player required")
    _validate_ledger(ledger, players)


def review_round(
    *,
    plan: ReviewPlan,
    current_match_id: str,
    current_attempt_id: int,
    drawing_authors: Mapping[DrawingId, PlayerId],
    votes: Mapping[PlayerId, Sequence[DrawingId]],
    ledger: ModerationLedger,
    scores: ScoreRules,
) -> ReviewResolution:
    """Reject stale or inconsistent plans and calculate pending review updates."""
    counts = _validated_counts(
        plan, current_match_id, current_attempt_id, drawing_authors, votes, ledger
    )
    flagged = frozenset(drawing for drawing in plan.order if counts[drawing] >= plan.threshold)
    authors, penalties, removed = _author_results(plan, flagged, scores)
    reviewers = {}
    for player in plan.players:
        old_reviewer = ledger.reviewers.get(player, ReviewerRecord())
        streak = old_reviewer.failure_streak
        suspensions = old_reviewer.pending_suspensions - int(player in plan.suspended)
        reported = set(votes.get(player, ()))
        for drawing in plan.order:
            if drawing not in reported:
                continue
            streak = 0 if drawing in flagged else streak + 1
            if streak == 3:
                penalties[player] += scores.reviewer_failure_three
            elif streak >= 4:
                penalties[player] += scores.reviewer_failure_four
                suspensions += 1
                streak = 0
        reviewers[player] = ReviewerRecord(streak, suspensions)
    return ReviewResolution(plan, flagged, penalties, removed, ModerationLedger(authors, reviewers))


def _validated_counts(
    plan: ReviewPlan,
    current_match_id: str,
    current_attempt_id: int,
    drawing_authors: Mapping[DrawingId, PlayerId],
    votes: Mapping[PlayerId, Sequence[DrawingId]],
    ledger: ModerationLedger,
    *,
    suspensions_enabled: bool = True,
) -> Counter[DrawingId]:
    people = candidate_players(plan.players)
    _validate_inputs(people, plan.spy, drawing_authors, ledger, current_attempt_id)
    civilians = frozenset(people) - {plan.spy}
    quota, threshold = _limits(people)
    pending = {
        p for p in civilians if ledger.reviewers.get(p, ReviewerRecord()).pending_suspensions
    }
    if (
        plan.match_id != current_match_id
        or type(plan.attempt_id) is not int
        or plan.attempt_id != current_attempt_id
        or plan.prior_ledger != ledger
        or plan.drawing_authors != drawing_authors
        or len(plan.order) != len(drawing_authors)
        or set(plan.order) != drawing_authors.keys()
        or plan.eligible != civilians - plan.suspended
        or not plan.suspended <= pending
        or len(plan.suspended)
        != min(len(pending), len(civilians) - threshold) * int(suspensions_enabled)
        or (plan.quota, plan.threshold) != (quota, threshold)
    ):
        raise RuleError("Review plan does not match the current attempt")
    if not isinstance(votes, Mapping):
        raise RuleError("Review votes must be a mapping")
    for player, selections in votes.items():
        if (
            player not in plan.eligible
            or not isinstance(selections, Sequence)
            or isinstance(selections, (str, bytes))
            or len(selections) > quota
            or any(
                not isinstance(drawing, str) or drawing not in drawing_authors
                for drawing in selections
            )
            or len(set(selections)) != len(selections)
        ):
            raise RuleError("Invalid review eligibility, target, duplicate or quota")

    return Counter(drawing for selections in votes.values() for drawing in selections)


def _author_results(
    plan: ReviewPlan, flagged: frozenset[DrawingId], scores: ScoreRules
) -> tuple[dict[PlayerId, AuthorRecord], dict[PlayerId, int], frozenset[PlayerId]]:
    violating = {plan.drawing_authors[drawing] for drawing in flagged}
    authors = {}
    penalties = dict.fromkeys(plan.players, 0)
    removed = set()
    for player in plan.players:
        old_author = plan.prior_ledger.authors.get(player, AuthorRecord())
        author = AuthorRecord(
            old_author.confirmed_violations + int(player in violating),
            0 if player in violating else old_author.clean_round_streak + 1,
        )
        authors[player] = author
        if player in violating:
            if author.confirmed_violations == 1:
                penalties[player] += scores.author_first_violation
            else:
                removed.add(player)

    return authors, penalties, frozenset(removed)
