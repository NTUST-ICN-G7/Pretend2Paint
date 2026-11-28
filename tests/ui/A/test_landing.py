import pytest

from pretend2paint.ui.A._landing import _create_room_event, _join_room_event


def test_create_room_event_trims_player_name() -> None:
    event = _create_room_event("  Alice  ")

    assert event == {
        "event": "CREATE_ROOM",
        "payload": {"player_name": "Alice"},
    }


def test_create_room_event_rejects_empty_player_name() -> None:
    with pytest.raises(ValueError, match="Player name"):
        _create_room_event("   ")


def test_join_room_event_trims_name_and_room_id() -> None:
    event = _join_room_event("  Alice  ", "  room-123  ")

    assert event == {
        "event": "JOIN_ROOM",
        "payload": {
            "player_name": "Alice",
            "room_id": "room-123",
        },
    }


@pytest.mark.parametrize(
    ("player_name", "room_id"),
    [
        ("", "room-123"),
        ("Alice", ""),
        ("   ", "room-123"),
        ("Alice", "   "),
    ],
)
def test_join_room_event_rejects_missing_values(
    player_name: str,
    room_id: str,
) -> None:
    with pytest.raises(ValueError):
        _join_room_event(player_name, room_id)
