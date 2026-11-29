"""Framework-independent Landing form event builders."""

from typing import TypedDict


class _UiEvent(TypedDict):
    """Prototype shape for an event sent from UI to Core."""

    event: str
    payload: dict[str, object]


def _normalize_player_name(player_name: str) -> str:
    """Return a trimmed player name or reject an empty value."""
    normalized_name = player_name.strip()
    if not normalized_name:
        raise ValueError("Player name must not be empty.")
    return normalized_name


def _create_room_event(player_name: str) -> _UiEvent:
    """Build the planned event for a Landing create-room action."""
    normalized_name = _normalize_player_name(player_name)
    return {
        "event": "CREATE_ROOM",
        "payload": {"player_name": normalized_name},
    }


def _join_room_event(player_name: str, room_id: str) -> _UiEvent:
    """Build the planned event for a Landing join-room action."""
    normalized_name = _normalize_player_name(player_name)
    normalized_room_id = room_id.strip()
    if not normalized_room_id:
        raise ValueError("Room ID must not be empty.")

    return {
        "event": "JOIN_ROOM",
        "payload": {
            "player_name": normalized_name,
            "room_id": normalized_room_id,
        },
    }
