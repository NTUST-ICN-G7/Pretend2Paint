"""Pure candidate settlement transitions. Core A owns the live state and event order."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType

from pretend2paint.common.types import PlayerId

from ..config import ScoreRules
from ..moderation import ModerationLedger, _validate_ledger, restrict_ledger
from ..rounds import RoundProgress
from ..rules import apply_scores
from ..types import DrawingId, RuleError
from .review import ReviewResolution, freeze_ledger
from .voting import candidate_players, score_ballots


class RoundStatus(StrEnum):
    """Candidate accounting statuses, separate from any wire representation."""

    SCORED = "scored"
    VOID_REFERENCE = "void_reference"
    VOID_DISCONNECT = "void_disconnect"


@dataclass(frozen=True)
class CommittedState:
    """One immutable set of accounting fields owned and replaced by the referee."""

    match_id: str
    progress: RoundProgress
    board: Mapping[PlayerId, int]
    spy_history: Mapping[PlayerId, int]
    ledger: ModerationLedger

    def __post_init__(self) -> None:
        if not isinstance(self.match_id, str) or not self.match_id.strip():
            raise RuleError("Expected a match ID")
        if not isinstance(self.progress, RoundProgress):
            raise RuleError("Expected round progress")
        board = apply_scores({}, self.board)
        if not isinstance(self.spy_history, Mapping) or any(
            player not in board or type(count) is not int or count < 0
            for player, count in self.spy_history.items()
        ):
            raise RuleError("Invalid spy history")
        _validate_ledger(self.ledger, tuple(board))
        object.__setattr__(self, "board", MappingProxyType(board))
        object.__setattr__(self, "spy_history", MappingProxyType(dict(self.spy_history)))
        object.__setattr__(self, "ledger", freeze_ledger(self.ledger))

    def begin_attempt(self) -> CommittedState:
        """Return the next open attempt while preserving prior settled data."""
        return replace(self, progress=self.progress.begin_attempt())


@dataclass(frozen=True)
class BallotResult:
    """Referee's private ballot input and guess result for a normal settlement."""

    ballots: Mapping[PlayerId, PlayerId | None]
    guess_correct: bool | None

    def __post_init__(self) -> None:
        object.__setattr__(self, "ballots", MappingProxyType(dict(self.ballots)))


@dataclass(frozen=True)
class RoundSettlement:
    """New complete snapshot and deltas from a single validated transition."""

    status: RoundStatus
    state: CommittedState
    normal_delta: Mapping[PlayerId, int]
    disciplinary_delta: Mapping[PlayerId, int]
    total_delta: Mapping[PlayerId, int]
    removed_players: frozenset[PlayerId]


def _check_open(
    state: CommittedState, match_id: str, attempt_id: int, players: Sequence[PlayerId]
) -> tuple[PlayerId, ...]:
    progress = state.progress
    if (
        match_id != state.match_id
        or type(attempt_id) is not int
        or attempt_id != progress.current_attempt_id
        or progress.attempts_started != progress.attempts_settled + 1
        or progress.completed_rounds >= progress.target_rounds
    ):
        raise RuleError("No matching open attempt")
    people = candidate_players(players)
    if not state.board.keys() >= set(people):
        raise RuleError("Every active player requires a scoreboard entry")
    return people


def _finish(
    state: CommittedState,
    status: RoundStatus,
    normal: Mapping[PlayerId, int],
    discipline: Mapping[PlayerId, int],
    history: Mapping[PlayerId, int],
    ledger: ModerationLedger,
    removed: frozenset[PlayerId] = frozenset(),
) -> RoundSettlement:
    total = apply_scores(normal, discipline)
    progress = replace(
        state.progress,
        attempts_settled=state.progress.attempts_settled + 1,
        completed_rounds=state.progress.completed_rounds + int(status is RoundStatus.SCORED),
    )
    snapshot = replace(
        state,
        board=apply_scores(state.board, total),
        progress=progress,
        spy_history=history,
        ledger=ledger,
    )
    return RoundSettlement(
        status,
        snapshot,
        MappingProxyType(dict(normal)),
        MappingProxyType(dict(discipline)),
        MappingProxyType(total),
        removed,
    )


def settle_round(
    *,
    state: CommittedState,
    match_id: str,
    attempt_id: int,
    players: Sequence[PlayerId],
    spy: PlayerId,
    drawing_authors: Mapping[DrawingId, PlayerId],
    reference_drawing: DrawingId,
    review: ReviewResolution,
    rules: ScoreRules,
    outcome: BallotResult | None = None,
) -> RoundSettlement:
    """Compute an entire normal or reference-void commit without mutating inputs."""
    people = _check_open(state, match_id, attempt_id, players)
    if (
        review.plan.match_id != match_id
        or review.attempt_id != attempt_id
        or review.plan.prior_ledger != restrict_ledger(state.ledger, people)
        or review.plan.players != people
        or review.plan.spy != spy
        or review.plan.drawing_authors != drawing_authors
        or reference_drawing not in drawing_authors
        or drawing_authors[reference_drawing] == spy
        or review.penalty_delta.keys() != set(people)
        or not review.flagged_drawings <= drawing_authors.keys()
        or not review.removed_players <= set(people)
    ):
        raise RuleError("Review and reference must belong to the open attempt")

    history = dict(state.spy_history)
    if reference_drawing in review.flagged_drawings:
        if outcome is not None:
            raise RuleError("Reference-void attempt cannot include a ballot result")
        status = RoundStatus.VOID_REFERENCE
        normal = dict.fromkeys(people, 0)
    else:
        if outcome is None:
            raise RuleError("Normal settlement requires finalized ballots")
        status = RoundStatus.SCORED
        normal = score_ballots(
            people,
            spy,
            drawing_authors[reference_drawing],
            outcome.ballots,
            outcome.guess_correct,
            rules,
        )
        history[spy] = history.get(spy, 0) + 1

    return _finish(
        state, status, normal, review.penalty_delta, history, review.ledger, review.removed_players
    )


def settle_void_disconnect(
    *,
    state: CommittedState,
    match_id: str,
    attempt_id: int,
    players: Sequence[PlayerId],
) -> RoundSettlement:
    """Close an open attempt using the last committed board, ledger and spy history."""
    people = _check_open(state, match_id, attempt_id, players)
    zeros = dict.fromkeys(people, 0)
    return _finish(
        state, RoundStatus.VOID_DISCONNECT, zeros, zeros, state.spy_history, state.ledger
    )
