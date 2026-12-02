"""Host-side v6 accounting. A replaces one committed snapshot before publishing."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from pretend2paint.common.types import PlayerId

from ...part_b.config import ScoreRules
from ...part_b.foundation import _players, apply_scores
from ...part_b.rounds import RoundProgress
from ...part_b.types import RuleError
from .voting import candidate_players, score_ballots


@dataclass(frozen=True, slots=True)
class MatchState:
    """Committed board and spy history include departed players until the match ends."""

    match_id: str
    progress: RoundProgress
    scores: Mapping[PlayerId, int]
    spy_history: Mapping[PlayerId, int] = field(default_factory=dict)
    players: tuple[PlayerId, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.match_id, str) or not self.match_id.strip():
            raise RuleError("Expected a match ID")
        if not isinstance(self.progress, RoundProgress):
            raise RuleError("Expected round progress")
        board = apply_scores({}, self.scores)
        history = apply_scores({}, self.spy_history)
        if any(pid not in board or n < 0 for pid, n in history.items()):
            raise RuleError("Invalid completed spy history")
        roster = _players(self.players, allow_empty=True)
        if not set(roster) <= board.keys():
            raise RuleError("Unknown active player")
        if bool(roster) != (self.progress.attempts_started > self.progress.attempts_settled):
            raise RuleError("Only an open attempt has a frozen roster")
        if roster:
            candidate_players(roster)
        object.__setattr__(self, "scores", MappingProxyType(board))
        object.__setattr__(self, "spy_history", MappingProxyType(history))
        object.__setattr__(self, "players", roster)

    def begin_attempt(self, players: Sequence[PlayerId]) -> MatchState:
        """Freeze the pre-removal participants for the next attempt."""
        return replace(
            self, progress=self.progress.begin_attempt(), players=candidate_players(players)
        )

    def check_event(self, match_id: str, attempt_id: int) -> None:
        """Reject closed, stale and foreign attempts, including bool-as-int."""
        if (
            not self.players
            or match_id != self.match_id
            or type(attempt_id) is not int
            or attempt_id != self.progress.current_attempt_id
        ):
            raise RuleError("No matching open attempt")


@dataclass(frozen=True, slots=True)
class Settlement:
    """The one replacement state and the score changes safe to use after installation."""

    state: MatchState
    delta: Mapping[PlayerId, int]


def settle_round(
    *,
    state: MatchState,
    match_id: str,
    attempt_id: int,
    spy: PlayerId,
    safe_author: PlayerId,
    ballots: Mapping[PlayerId, PlayerId | None],
    guess_correct: bool | None,
    rules: ScoreRules,
) -> Settlement:
    """Score a finalized ballot from trusted attempt state and commit it once."""
    state.check_event(match_id, attempt_id)
    delta = score_ballots(state.players, spy, safe_author, ballots, guess_correct, rules)
    history = dict(state.spy_history)
    history[spy] = history.get(spy, 0) + 1
    next_state = replace(
        state,
        progress=state.progress.finish_attempt(attempt_id=attempt_id, scored=True),
        scores=apply_scores(state.scores, delta),
        spy_history=history,
        players=(),
    )
    return Settlement(next_state, MappingProxyType(delta))


def settle_void_disconnect(*, state: MatchState, match_id: str, attempt_id: int) -> Settlement:
    """Close this attempt at zero delta, preserving committed scores and spy history."""
    state.check_event(match_id, attempt_id)
    next_state = replace(
        state,
        progress=state.progress.finish_attempt(attempt_id=attempt_id, scored=False),
        players=(),
    )
    return Settlement(next_state, MappingProxyType(dict.fromkeys(state.players, 0)))
