"""Framework-independent Lobby display helpers."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

from pretend2paint.ui.i18n import tr

DEFAULT_MIN_PLAYERS = 4
DEFAULT_MAX_PLAYERS = 10
GRID_COLUMNS = 4


@dataclass(frozen=True, slots=True)
class _LobbyPlayer:
    """Player information needed by the Lobby prototype."""

    name: str
    is_host: bool
    is_me: bool = False


@dataclass(frozen=True, slots=True)
class _LobbyInfo:
    """Lobby 左側資訊卡要顯示的房間設定。"""

    rounds: int | None = None
    draw_seconds: int | None = None
    min_players: int = DEFAULT_MIN_PLAYERS
    max_players: int = DEFAULT_MAX_PLAYERS


def _lobby_info(settings: Mapping[str, Any] | None) -> _LobbyInfo:
    """從 Core 的 ``PlayerView.settings`` 取出要顯示的設定；缺欄位就用預設值。"""
    if not settings:
        return _LobbyInfo()
    seconds = settings.get("phase_seconds") or {}
    drawing = seconds.get("drawing")
    return _LobbyInfo(
        rounds=settings.get("rounds"),
        draw_seconds=None if drawing is None else round(drawing),
        min_players=settings.get("min_players", DEFAULT_MIN_PLAYERS),
        max_players=settings.get("max_players", DEFAULT_MAX_PLAYERS),
    )


def _slot_count(players: int, info: _LobbyInfo) -> int:
    """玩家格子數：至少湊滿最少人數，再多留一格空位，補成整列，不超過上限。"""
    wanted = min(info.max_players, max(info.min_players, players + 1))
    rows = -(-wanted // GRID_COLUMNS)
    return max(players, min(info.max_players, rows * GRID_COLUMNS))


def _start_hint(players: Sequence[_LobbyPlayer], info: _LobbyInfo, *, is_host: bool) -> str:
    """開始按鈕旁的說明。"""
    missing = info.min_players - len(players)
    if missing > 0:
        return tr("還差 {n} 位玩家才能開始", n=missing)
    return tr("人數夠了，可以開始！") if is_host else tr("等待房主開始遊戲")


def _avatar_letter(name: str) -> str:
    """頭像上的字：暱稱第一個字（英文轉大寫）。"""
    name = name.strip()
    return name[0].upper() if name else "?"


class _StartGameEvent(TypedDict):
    """Prototype event shape for a host starting the game."""

    event: Literal["START_GAME"]
    payload: dict[str, object]


def _format_player_label(player: _LobbyPlayer) -> str:
    """Add a host marker to the player's display name when needed."""
    if player.is_host:
        return tr("{name}（房主）", name=player.name)
    return player.name


def _start_game_event() -> _StartGameEvent:
    """Build the planned event for the host's start-game action."""
    return {"event": "START_GAME", "payload": {}}
