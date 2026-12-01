"""Check private voting options through both ends of the Streaming codec."""

from random import Random
from unittest.mock import Mock

import pytest

from pretend2paint.core.part_b import RuleError
from pretend2paint.core.part_b.v53 import build_anonymity_map, pick_reference, vote_options
from pretend2paint.streaming import PacketType, StreamManager


@pytest.mark.parametrize("size", [4, 7, 10])
def test_gallery_labels_and_options_are_private_and_consistent(size):
    rng = Random(42)
    people = [f"p{i}" for i in range(size)]
    authors = {f"private-{p}": p for p in people}
    spy = people[-1]
    safe = pick_reference(people[:-1], rng)
    ids = build_anonymity_map(authors, rng)
    authors.clear()
    ref = f"private-{safe}"
    gallery = ids.public_gallery(ref)
    assert [item.label for item in gallery] == [f"D{i}" for i in range(1, size + 1)]
    assert [item.label for item in gallery if item.safe_reference] == [ids.drawing_labels[ref]]
    items = [{"label": item.label, "drawing": {"strokes": []}} for item in gallery]
    pool = Mock()
    sender, receiver = StreamManager(pool), StreamManager(Mock())
    got = Mock()
    receiver.register_handler(PacketType.GALLERY, got)
    for player in people[:-1]:
        options = vote_options(ids, voter=player, spy=spy, reference_drawing=ref)
        expected = tuple(
            item.label for item in gallery if ids.author_for_label(item.label) not in (safe, player)
        )
        assert options == expected
        sender.send_gallery(
            [player],
            items,
            safe_label=ids.drawing_labels[ref],
            options=list(options),
            match_id="match",
            attempt_id=1,
        )
        targets, packet = pool.send_many.call_args.args
        assert targets == [player]
        receiver.handle_incoming_data("host", packet)
        got.assert_called_with(
            "host",
            dict(
                match_id="match",
                attempt_id=1,
                items=items,
                safe_label=ids.drawing_labels[ref],
                options=list(options),
            ),
        )
    assert got.call_count == size - 1
    assert pool.send_many.call_count == size - 1
    pool.broadcast.assert_not_called()
    with pytest.raises(TypeError):
        ids.drawing_authors[ref] = spy
    for invalid in (spy, "unknown"):
        with pytest.raises(RuleError):
            vote_options(ids, voter=invalid, spy=spy, reference_drawing=ref)
    with pytest.raises(RuleError):
        vote_options(ids, voter=safe, spy=spy, reference_drawing="private-" + spy)


@pytest.mark.parametrize(
    "authors",
    [
        {"a": "1", "b": "2", "c": "3"},
        {"a": "1", "b": "2", "c": "3", "d": "1"},
        {"a": "1", "b": "2", "c": "3", " ": "4"},
        {str(i): str(i) for i in range(11)},
    ],
)
def test_invalid_gallery_does_not_consume_rng(authors):
    rng = Random(3)
    before = rng.getstate()
    with pytest.raises(RuleError):
        build_anonymity_map(authors, rng)
    assert rng.getstate() == before
