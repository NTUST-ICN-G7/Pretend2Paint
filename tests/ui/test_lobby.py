from pretend2paint.ui._lobby import (
    _avatar_letter,
    _format_player_label,
    _lobby_info,
    _LobbyInfo,
    _LobbyPlayer,
    _slot_count,
    _start_game_event,
    _start_hint,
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


def test_lobby_info_reads_core_settings() -> None:
    info = _lobby_info(
        {"rounds": 3, "phase_seconds": {"drawing": 59.6}, "min_players": 4, "max_players": 10}
    )
    assert info == _LobbyInfo(rounds=3, draw_seconds=60, min_players=4, max_players=10)
    assert _lobby_info(None) == _LobbyInfo()


def test_slot_count_fills_rows_and_respects_the_limit() -> None:
    info = _LobbyInfo(min_players=4, max_players=10)
    assert _slot_count(1, info) == 4
    assert _slot_count(4, info) == 8
    assert _slot_count(9, info) == 10
    assert _slot_count(10, info) == 10


def test_start_hint_counts_missing_players() -> None:
    info = _LobbyInfo(min_players=4)
    two = [_LobbyPlayer("A", True), _LobbyPlayer("B", False)]
    assert _start_hint(two, info, is_host=True) == "還差 2 位玩家才能開始"
    four = [*two, _LobbyPlayer("C", False), _LobbyPlayer("D", False)]
    assert _start_hint(four, info, is_host=False) == "等待房主開始遊戲"


def test_avatar_letter() -> None:
    assert _avatar_letter(" alice") == "A"
    assert _avatar_letter("呈恩") == "呈"
    assert _avatar_letter("") == "?"
