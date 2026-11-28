"""輸出動作：handle() 回傳的「要做的事」，由 runtime 執行（DESIGN.md 第 6.2 節）。"""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pretend2paint.common.types import PlayerId
from pretend2paint.core.flow.messages import BROADCASTABLE_MESSAGES, MessageType, snapshot
from pretend2paint.core.flow.timers import TimerId
from pretend2paint.core.flow.views import PlayerView


@dataclass(frozen=True, slots=True)
class Unicast:
    """只送給一個人。機密一律用這個；to 可以是本機（runtime 在本機轉交）。"""

    to: PlayerId
    message_type: MessageType
    payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", snapshot(self.payload))


@dataclass(frozen=True, slots=True)
class Broadcast:
    """送給房間所有人，不可含機密。"""

    message_type: MessageType
    payload: Mapping[str, Any]

    def __post_init__(self) -> None:
        if self.message_type not in BROADCASTABLE_MESSAGES:
            raise ValueError(f"{self.message_type} 不在廣播白名單，只能用 Unicast")
        object.__setattr__(self, "payload", snapshot(self.payload))


@dataclass(frozen=True, slots=True)
class StartTimer:
    """請 runtime 在 seconds 秒後送回 TimerFired(timer)。"""

    timer: TimerId
    seconds: float


@dataclass(frozen=True, slots=True)
class CancelTimer:
    """取消計時器。"""

    timer: TimerId


@dataclass(frozen=True, slots=True)
class ViewChanged:
    """畫面狀態改變；runtime 放進 ui_queue。只由 PlayerEngine 產生。"""

    view: PlayerView


class RejectReason(StrEnum):
    """伺服器拒絕玩家操作的原因。"""

    BAD_PAYLOAD = "bad_payload"
    WRONG_DIRECTION = "wrong_direction"
    """收到「伺服器 → 玩家」方向的訊息。"""
    NOT_JOINED = "not_joined"
    ALREADY_JOINED = "already_joined"
    BAD_NICKNAME = "bad_nickname"
    ROOM_FULL = "room_full"
    GAME_STARTED = "game_started"
    NOT_OWNER = "not_owner"
    WRONG_PHASE = "wrong_phase"
    BAD_SETTINGS = "bad_settings"
    NOT_ENOUGH_PLAYERS = "not_enough_players"


@dataclass(frozen=True, slots=True)
class Rejected:
    """伺服器拒絕了某位玩家的操作，狀態沒有改變。

    runtime 至少要記 log。之後如果 Streaming 同意新增 ACTION_RESULT（Issue #11 Q-12），
    runtime 再把它轉成單播封包，讓 UI 顯示原因；在那之前不送給任何人。
    """

    to: PlayerId
    action: MessageType
    reason: RejectReason
    detail: str = ""


class GameOverReason(StrEnum):
    """遊戲結束原因。"""

    FINISHED = "finished"
    HOST_LEFT = "host_left"
    NOT_ENOUGH_PLAYERS = "not_enough_players"


@dataclass(frozen=True, slots=True)
class GameOver:
    """遊戲結束。"""

    reason: GameOverReason


type Effect = Unicast | Broadcast | StartTimer | CancelTimer | ViewChanged | GameOver | Rejected
"""所有輸出動作。"""
