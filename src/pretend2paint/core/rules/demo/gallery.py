"""Referee-private drawing labels for the proposed 4–10 player game."""

from collections.abc import Mapping, Sequence
from random import Random
from types import MappingProxyType

from ...part_b.anonymity import SecretAnonymityMap
from ...part_b.foundation import resolve_blind_pick, shuffle_gallery
from ...part_b.rules import random_pick_index, valid_vote_targets
from ...part_b.types import DrawingId, PlayerId, RuleError
from .voting import candidate_players


def pick_reference(civilians: Sequence[PlayerId], rng: Random) -> PlayerId:
    """Choose a reference uniformly from the referee's eligible civilian roster."""
    order = shuffle_gallery(civilians, rng)
    return resolve_blind_pick(order, random_pick_index(len(order), rng))


def build_anonymity_map(
    drawing_authors: Mapping[DrawingId, PlayerId], rng: Random
) -> SecretAnonymityMap:
    """Assign labels once per attempt; retain a detached, read-only author mapping."""
    if not isinstance(drawing_authors, Mapping):
        raise RuleError("Expected a drawing-to-author mapping")
    authors = dict(drawing_authors)
    candidate_players(tuple(authors.values()))
    if any(not isinstance(key, str) or not key.strip() for key in authors):
        raise RuleError("Expected nonempty drawing IDs")
    order = list(authors)
    rng.shuffle(order)
    labels = {drawing: f"D{i}" for i, drawing in enumerate(order, 1)}
    return SecretAnonymityMap(
        MappingProxyType({}), MappingProxyType(labels), MappingProxyType(authors)
    )


def vote_options(
    identities: SecretAnonymityMap, *, voter: PlayerId, spy: PlayerId, reference_drawing: DrawingId
) -> tuple[str, ...]:
    """Return only the legal labels for this civilian's unicast gallery."""
    authors = identities.drawing_authors
    if spy not in authors.values() or voter == spy:
        raise RuleError("A gallery with voting options is for an active civilian")
    if reference_drawing not in authors or authors[reference_drawing] == spy:
        raise RuleError("Expected a civilian reference drawing")
    targets = valid_vote_targets(tuple(authors.values()), voter, authors[reference_drawing])
    return tuple(
        label for drawing, label in identities.drawing_labels.items() if authors[drawing] in targets
    )
