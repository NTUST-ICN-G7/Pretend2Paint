"""Framework-independent Lobby display helpers."""

from dataclasses import dataclass
from typing import Literal, TypedDict


@dataclass(frozen=True, slots=True)
class _LobbyPlayer:
    """Player information needed by the Lobby prototype."""

    name: str
    is_host: bool


class _StartGameEvent(TypedDict):
    """Prototype event shape for a host starting the game."""

    event: Literal["START_GAME"]
    payload: dict[str, object]


def _format_player_label(player: _LobbyPlayer) -> str:
    """Add a host marker to the player's display name when needed."""
    if player.is_host:
        return f"{player.name}（房主）"
    return player.name


def _start_game_event() -> _StartGameEvent:
    """Build the planned event for the host's start-game action."""
    return {"event": "START_GAME", "payload": {}}
