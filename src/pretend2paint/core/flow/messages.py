"""Core 使用的訊息種類與傳送方向（DESIGN.md 第 7 節）。

core 只用這裡的名稱；對應到 streaming 的封包編號由 runtime 負責。
"""

import copy
from collections.abc import Mapping
from enum import StrEnum
from typing import Any


class Direction(StrEnum):
    """訊息方向。"""

    TO_SERVER = "to_server"
    """玩家（PlayerEngine）→ 伺服器（GameServer）。"""
    TO_PLAYER = "to_player"
    """伺服器（GameServer）→ 玩家（PlayerEngine）。"""


class MessageType(StrEnum):
    """遊戲訊息種類。"""

    # 玩家 → 伺服器
    JOIN_ROOM = "join_room"
    UPDATE_CONFIG = "update_config"
    START_GAME = "start_game"
    CANVAS_SNAPSHOT = "canvas_snapshot"
    REVIEW_FLAG = "review_flag"
    VOTE = "vote"
    SPY_GUESS = "spy_guess"
    NEXT_ROUND = "next_round"

    # 伺服器 → 玩家
    ROOM_STATE = "room_state"
    ROUND_STATE_SYNC = "round_state_sync"
    DEAL_WORD = "deal_word"
    SPY_REFERENCE = "spy_reference"
    REVIEW_ITEM = "review_item"
    GALLERY = "gallery"
    VOTE_RESULT = "vote_result"
    SPY_GALLERY = "spy_gallery"
    REVEAL_ALL = "reveal_all"
    ROUND_RESULT = "round_result"
    GAME_OVER = "game_over"
    ACTION_RESULT = "action_result"

    @property
    def direction(self) -> Direction:
        """這種訊息的方向；runtime 依此把收到的訊息交給 GameServer 或 PlayerEngine。"""
        return Direction.TO_SERVER if self in _TO_SERVER else Direction.TO_PLAYER


_TO_SERVER = frozenset(
    {
        MessageType.JOIN_ROOM,
        MessageType.UPDATE_CONFIG,
        MessageType.START_GAME,
        MessageType.CANVAS_SNAPSHOT,
        MessageType.REVIEW_FLAG,
        MessageType.VOTE,
        MessageType.SPY_GUESS,
        MessageType.NEXT_ROUND,
    }
)

SECRET_MESSAGES = frozenset(
    {
        MessageType.DEAL_WORD,
        MessageType.SPY_REFERENCE,
        MessageType.REVIEW_ITEM,
        MessageType.GALLERY,
        MessageType.SPY_GALLERY,
    }
)
"""只能單播、絕不能廣播的訊息（ADR 0008 機密規則 A、B 類）。"""

BROADCASTABLE_MESSAGES = frozenset(
    {
        MessageType.ROOM_STATE,
        MessageType.ROUND_STATE_SYNC,
        MessageType.VOTE_RESULT,
        MessageType.REVEAL_ALL,
        MessageType.ROUND_RESULT,
        MessageType.GAME_OVER,
    }
)
"""明確允許廣播的訊息（白名單）。其他一律只能單播。

注意：REVEAL_ALL 在白名單裡，只代表「可以用廣播送」；
什麼時候能送（結算提交成功之後）由 GameServer 保證，不靠這張表。
"""


def snapshot(payload: Mapping[str, Any]) -> dict[str, Any]:
    """建立當下的深拷貝（一般 dict / list，可以直接 json.dumps）。

    所有權規則：Effect / Event 建立時就複製一份，之後外部再改原本的 dict
    不會影響已送出的內容；拿到 Effect 的人（runtime）只讀、不修改。
    """
    return copy.deepcopy(dict(payload))
