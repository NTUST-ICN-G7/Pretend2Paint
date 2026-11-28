from pretend2paint.ui.A._lobby import (
    _format_player_label,
    _LobbyPlayer,
    _start_game_event,
)


def test_host_player_label_is_marked() -> None:
    label = _format_player_label(_LobbyPlayer(name="Alice", is_host=True))

    assert label == "Alice（房主）"


def test_regular_player_label_has_no_host_marker() -> None:
    label = _format_player_label(_LobbyPlayer(name="Bob", is_host=False))

    assert label == "Bob"


def test_start_game_event_has_no_payload_fields() -> None:
    assert _start_game_event() == {
        "event": "START_GAME",
        "payload": {},
    }
