"""Candidate normal-game score components, separate from reporting incentives."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum
from fractions import Fraction
from types import MappingProxyType

from ...config import ScoreRules
from ...types import PlayerId, RuleError
from ..voting import VoteStatus, resolve_ballots, score_ballots


class CivilianScore(IntEnum):
    """Candidate family for a correct civilian ballot."""

    G0 = 0
    G1 = 1
    G2 = 2
    G3 = 3
    G4 = 4
    G5 = 5


@dataclass(frozen=True)
class GameScorePolicy:
    """Select civilian formula, denominator and independent spy components."""

    civilian: CivilianScore = CivilianScore.G0
    use_valid_ballots: bool = False
    deception_max: int = 0
    comeback_max: int = 0
    per_correct_base: int = 5
    civilian_pool: int = 15


@dataclass(frozen=True)
class GamePoints:
    """An auditable breakdown before disciplinary or transfer points."""

    outcome: Mapping[PlayerId, int]
    voting: Mapping[PlayerId, int]
    deception: Mapping[PlayerId, int]
    guess: Mapping[PlayerId, int]


def game_points(
    players: Sequence[PlayerId],
    spy: PlayerId,
    safe_author: PlayerId,
    ballots: Mapping[PlayerId, PlayerId | None],
    guessed: bool | None,
    rules: ScoreRules,
    policy: GameScorePolicy,
) -> GamePoints:
    """Preserve legacy G0 while evaluating role-specific experiments."""
    if not isinstance(policy.civilian, CivilianScore) or any(
        type(x) is not int or x < 0
        for x in (
            policy.deception_max,
            policy.comeback_max,
            policy.per_correct_base,
            policy.civilian_pool,
        )
    ):
        raise RuleError("Invalid score policy")
    legacy = score_ballots(players, spy, safe_author, ballots, guessed, rules)
    result = resolve_ballots(players, spy, safe_author, ballots)
    valid = sum(target is not None for target in ballots.values())
    hits = frozenset(p for p, target in ballots.items() if target == spy)
    k = len(hits)
    ratio = Fraction(k, (valid if policy.use_valid_ballots else len(players) - 1) or 1)
    base = policy.per_correct_base
    formulas = {
        CivilianScore.G0: legacy[next(iter(hits))] if hits else 0,
        CivilianScore.G1: base + int(4 * (1 - ratio)),
        CivilianScore.G2: base + int(4 * ratio),
        CivilianScore.G3: policy.civilian_pool // k if k else 0,
        CivilianScore.G4: base + min(2, max(-2, int(6 * ratio) - 3)),
        CivilianScore.G5: base
        + int(2 * ratio)
        + (2 if result.status is VoteStatus.SPY_CAUGHT and guessed is not True else 0),
    }
    outcome = dict.fromkeys(players, 0)
    voting = {p: formulas[policy.civilian] if p in hits else 0 for p in players}
    deception = dict.fromkeys(players, 0)
    guess = dict.fromkeys(players, 0)
    if result.status is VoteStatus.SPY_ESCAPED:
        outcome[spy] = legacy[spy]
    else:
        guess[spy] = legacy[spy]
    if valid:
        # Abstentions never become positive evidence of deception.
        deception[spy] = policy.deception_max * (valid - k) // (len(players) - 1)
        if result.status is VoteStatus.SPY_CAUGHT and guessed:
            guess[spy] += int(policy.comeback_max * ratio)
    return GamePoints(*map(MappingProxyType, (outcome, voting, deception, guess)))
