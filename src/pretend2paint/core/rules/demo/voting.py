"""Private ballot validation and candidate v5.3 scoring (DESIGN §1.1, §4.6)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from pretend2paint.common.types import PlayerId

from ...part_b.config import ScoreRules
from ...part_b.rules import _players, tally_votes, validate_votes
from ...part_b.rules import resolve_vote as resolve_legacy_vote
from ...part_b.types import RuleError


class VoteStatus(StrEnum):
    """Candidate reason for the spy's transition after voting."""

    SPY_ESCAPED = "spy_escaped"
    SPY_CAUGHT = "spy_caught"
    TIE = "tie"


@dataclass(frozen=True)
class VoteOutcome:
    """Tally leaders and the authoritative post-vote decision."""

    top: tuple[PlayerId, ...]
    status: VoteStatus
    all_abstained: bool


def candidate_players(players: Sequence[PlayerId]) -> tuple[PlayerId, ...]:
    """Validate the pending 4–10 player roster rule."""
    people = _players(players)
    if not 4 <= len(people) <= 10:
        raise RuleError("Expected 4–10 players")
    return people


def resolve_ballots(
    players: Sequence[PlayerId],
    spy: PlayerId,
    safe_author: PlayerId,
    ballots: Mapping[PlayerId, PlayerId | None],
) -> VoteOutcome:
    """Resolve one ballot per voter; explicit abstentions and absence add no votes."""
    people = candidate_players(players)
    if spy not in people or safe_author not in people or safe_author == spy:
        raise RuleError("Expected a spy and a distinct reference author")
    if not isinstance(ballots, Mapping) or any(
        voter not in people or voter == spy for voter in ballots
    ):
        raise RuleError("Only active civilians may submit ballots")
    votes = {voter: target for voter, target in ballots.items() if target is not None}
    if any(not isinstance(target, str) for target in votes.values()):
        raise RuleError("Ballot targets must be PlayerIds or None")
    validate_votes(votes, people, safe_author, spy=spy)
    top = resolve_legacy_vote(tally_votes(votes), spy).top
    if not top:
        return VoteOutcome(top, VoteStatus.TIE, True)
    if spy not in top:
        return VoteOutcome(top, VoteStatus.SPY_ESCAPED, False)
    if len(top) == 1:
        return VoteOutcome(top, VoteStatus.SPY_CAUGHT, False)
    return VoteOutcome(top, VoteStatus.TIE, False)


def guess_required(vote: VoteOutcome) -> bool:
    """Return whether the candidate outcome enters the spy guess phase."""
    return vote.status is not VoteStatus.SPY_ESCAPED


def score_ballots(
    players: Sequence[PlayerId],
    spy: PlayerId,
    safe_author: PlayerId,
    ballots: Mapping[PlayerId, PlayerId | None],
    guess_correct: bool | None,
    rules: ScoreRules,
) -> dict[PlayerId, int]:
    """Compute only normal score, using validated ballots as the source of truth."""
    vote = resolve_ballots(players, spy, safe_author, ballots)
    if guess_required(vote):
        if type(guess_correct) is not bool:
            raise RuleError("Caught or tied spy requires a guess result")
    elif guess_correct is not None:
        raise RuleError("Escaped spy cannot guess")

    reward = rules.civilian_hit
    if vote.status is VoteStatus.SPY_CAUGHT and not guess_correct:
        reward = rules.civilian_hit_spy_lost
    reward += rules.civilian_per_extra_player * (len(players) - 4)

    spy_points = {
        VoteStatus.SPY_ESCAPED: rules.spy_escape,
        VoteStatus.SPY_CAUGHT: rules.spy_caught_guess_right
        if guess_correct
        else rules.spy_caught_guess_wrong,
        VoteStatus.TIE: rules.spy_tie_right if guess_correct else rules.spy_tie_wrong,
    }
    result = {player: reward if ballots.get(player) == spy else 0 for player in players}
    result[spy] = spy_points[vote.status]
    return result
