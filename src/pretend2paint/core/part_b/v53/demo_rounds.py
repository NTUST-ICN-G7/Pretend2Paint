"""Isolated settlement candidate for the simplified rules proposed in PR #38."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType

from pretend2paint.common.types import PlayerId

from ..config import ScoreRules
from ..rounds import RoundProgress
from ..types import RuleError
from .voting import VoteOutcome, candidate_players, resolve_ballots, score_ballots


class RoundStatus(StrEnum):
    """The two outcomes that can update demo progress."""

    SCORED = "scored"
    VOID_DISCONNECT = "void_disconnect"


@dataclass(frozen=True)
class RoundOutcome:
    """Private, finalized voting and guess inputs held by the referee."""

    players: tuple[PlayerId, ...]
    spy: PlayerId
    votes: Mapping[PlayerId, PlayerId]
    vote: VoteOutcome
    guess_correct: bool | None
    safe_author: PlayerId

    def __post_init__(self) -> None:
        object.__setattr__(self, "players", tuple(self.players))
        object.__setattr__(self, "votes", MappingProxyType(dict(self.votes)))


@dataclass(frozen=True)
class RoundSettlement:
    """Immutable score delta, progress and completed-round spy history."""

    status: RoundStatus
    delta: Mapping[PlayerId, int]
    progress: RoundProgress
    spy_history: Mapping[PlayerId, int]


def _require_open(
    progress: RoundProgress,
    players: Sequence[PlayerId],
    spy_history: Mapping[PlayerId, int],
) -> tuple[PlayerId, ...]:
    if (
        not isinstance(progress, RoundProgress)
        or progress.attempts_started != progress.attempts_settled + 1
        or progress.completed_rounds >= progress.target_rounds
    ):
        raise RuleError("No open attempt to settle")
    people = candidate_players(players)
    if not isinstance(spy_history, Mapping) or any(
        player not in people or type(count) is not int or count < 0
        for player, count in spy_history.items()
    ):
        raise RuleError("Invalid active-player spy history")
    return people


def _finish(
    status: RoundStatus,
    delta: dict[PlayerId, int],
    progress: RoundProgress,
    history: dict[PlayerId, int],
) -> RoundSettlement:
    return RoundSettlement(
        status,
        MappingProxyType(delta),
        replace(
            progress,
            attempts_settled=progress.attempts_settled + 1,
            completed_rounds=progress.completed_rounds + int(status is RoundStatus.SCORED),
        ),
        MappingProxyType(history),
    )


def settle_round(
    *,
    progress: RoundProgress,
    spy_history: Mapping[PlayerId, int],
    rules: ScoreRules,
    outcome: RoundOutcome,
) -> RoundSettlement:
    """Settle a finalized demo round using only voting and guess results."""
    people = _require_open(progress, outcome.players, spy_history)
    if resolve_ballots(people, outcome.spy, outcome.safe_author, outcome.votes) != outcome.vote:
        raise RuleError("Vote outcome does not match finalized votes")
    delta = score_ballots(
        people, outcome.spy, outcome.safe_author, outcome.votes, outcome.guess_correct, rules
    )
    history = dict(spy_history)
    history[outcome.spy] = history.get(outcome.spy, 0) + 1
    return _finish(RoundStatus.SCORED, delta, progress, history)


def settle_void_disconnect(
    *,
    progress: RoundProgress,
    players: Sequence[PlayerId],
    spy_history: Mapping[PlayerId, int],
) -> RoundSettlement:
    """Close an interrupted attempt without affecting scores or completed rounds."""
    people = _require_open(progress, players, spy_history)
    return _finish(
        RoundStatus.VOID_DISCONNECT, dict.fromkeys(people, 0), progress, dict(spy_history)
    )
