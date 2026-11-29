"""Core B primitives for private deals, manual reference selection and scoring arithmetic."""

from __future__ import annotations

import random
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from .types import PlayerId, Role, RuleError
from .words import WordCard


def _players(sequence: Sequence[PlayerId], *, allow_empty: bool = False) -> tuple[PlayerId, ...]:
    if isinstance(sequence, (str, bytes)) or not isinstance(sequence, Sequence):
        raise RuleError("players/authors must be a sequence of PlayerIds")
    result = tuple(sequence)
    if not allow_empty and not result:
        raise RuleError("players/authors cannot be empty")
    if any(not isinstance(player, str) or not player.strip() for player in result):
        raise RuleError("PlayerIds must be nonempty strings")
    if len(result) != len(set(result)):
        raise RuleError("PlayerIds must be unique")
    return result


@dataclass(frozen=True)
class Deal:
    role: Role
    text: str


def deal_words(players: Sequence[PlayerId], spy: PlayerId, card: WordCard) -> dict[PlayerId, Deal]:
    """Each player receives only their own role and word/hint."""
    people = _players(players)
    if spy not in people:
        raise RuleError("Spy must be an active player")
    if not isinstance(card, WordCard):
        raise RuleError("card must be a WordCard")
    # Do not include the answer in the spy's Deal (or the hint in civilians' Deals).
    return {
        player: Deal(Role.SPY, card.hint) if player == spy else Deal(Role.CIVILIAN, card.answer)
        for player in people
    }


def shuffle_gallery(authors: Sequence[PlayerId], rng: random.Random) -> list[PlayerId]:
    """Permute eligible civilian authors; the referee privately retains the mapping."""
    order = list(_players(authors))
    rng.shuffle(order)
    return order


def resolve_blind_pick(order: Sequence[PlayerId], index: int) -> PlayerId:
    """Map 0-based blind index to an author; invalid indices raise RuleError."""
    people = _players(order)
    if not isinstance(index, int) or isinstance(index, bool) or not 0 <= index < len(people):
        raise RuleError("Blind-pick index is outside the gallery")
    return people[index]


def normalize_guess(text: str) -> str:
    """NFKC, remove all Unicode whitespace, then case-fold."""
    if not isinstance(text, str):
        raise RuleError("Guess must be text")
    return "".join(unicodedata.normalize("NFKC", text).split()).casefold()


def is_correct_guess(guess: str | None, card: WordCard) -> bool:
    """Only normalized exact answer/alias matches count; None (timeout) is wrong."""
    if not isinstance(card, WordCard):
        raise RuleError("card must be a WordCard")
    if guess is None:
        return False
    normalized = normalize_guess(guess)
    if not normalized:
        return False
    return normalized in {
        normalize_guess(card.answer),
        *(normalize_guess(alias) for alias in card.aliases),
    }


def apply_scores(
    board: Mapping[PlayerId, int], delta: Mapping[PlayerId, int]
) -> dict[PlayerId, int]:
    """Return a new scoreboard without mutating either input mapping."""
    if not isinstance(board, Mapping) or not isinstance(delta, Mapping):
        raise RuleError("Scoreboard and delta must be mappings")
    if any(
        not isinstance(player, str)
        or not player.strip()
        or not isinstance(points, int)
        or isinstance(points, bool)
        for collection in (board, delta)
        for player, points in collection.items()
    ):
        raise RuleError("Scores must have valid PlayerId and integer points")
    result = dict(board)
    for player, points in delta.items():
        result[player] = result.get(player, 0) + points
    return result


def ranking(board: Mapping[PlayerId, int]) -> list[tuple[PlayerId, int]]:
    """Descending score; ties sorted lexicographically by PlayerId."""
    if not isinstance(board, Mapping):
        raise RuleError("board must be a mapping")
    if any(
        not isinstance(player, str)
        or not player.strip()
        or not isinstance(points, int)
        or isinstance(points, bool)
        for player, points in board.items()
    ):
        raise RuleError("board contains invalid entries")
    return sorted(board.items(), key=lambda entry: (-entry[1], entry[0]))


def choose_spy_uniformly(players: Sequence[PlayerId], rng: random.Random) -> PlayerId:
    """Choose one spy with equal probability among the eligible players."""
    return rng.choice(_players(players))
