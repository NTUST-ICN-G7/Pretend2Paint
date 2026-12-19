"""core 的 `MessageType` ↔ streaming 的 `PacketType` 對照表。

core 只認 `MessageType`，streaming 只認 `PacketType`，runtime 在中間轉換。
**新增遊戲訊息時只要在這裡加一列**（送出、接收各一個），其他程式不用動。

本地整合已接上畫作、匿名投票、猜詞、回合結果與終局封包。
"""

from collections.abc import Callable, Mapping
from typing import Any

from pretend2paint.common.types import PlayerId
from pretend2paint.core.flow import MessageType
from pretend2paint.streaming import PacketType, StreamManager

type UnicastSender = Callable[[StreamManager, PlayerId, Mapping[str, Any]], None]
"""`sender(manager, to, payload)`：把 core 的單播訊息交給 streaming 送出。"""

type BroadcastSender = Callable[[StreamManager, Mapping[str, Any]], None]
"""`sender(manager, payload)`：把 core 的廣播訊息交給 streaming 送出。"""

type InboundParser = Callable[[dict[str, Any]], dict[str, Any]]
"""把 streaming 交上來的 payload 轉成 core 要的 payload。"""


def _same(payload: dict[str, Any]) -> dict[str, Any]:
    return payload


def _round_state_in(payload: dict[str, Any]) -> dict[str, Any]:
    # streaming 為了相容舊版多帶 `state`，core 不需要
    return {k: v for k, v in payload.items() if k != "state"}


UNICAST_SENDERS: dict[MessageType, UnicastSender] = {
    MessageType.CANVAS_SNAPSHOT: lambda m, to, p: m.send_canvas_snapshot([to], **p),
    MessageType.ACTION_RESULT: lambda m, to, p: m.send_action_result([to], **p),
    MessageType.VOTE: lambda m, to, p: m.send_vote([to], **p),
    MessageType.SPY_GUESS: lambda m, to, p: m.send_spy_guess([to], **p),
    MessageType.NEXT_ROUND: lambda m, to, p: m.send_next_round([to], **p),
    MessageType.GALLERY: lambda m, to, p: m.send_gallery([to], **p),
    MessageType.SPY_GALLERY: lambda m, to, p: m.send_spy_gallery([to], **p),
    MessageType.SPY_REFERENCE: lambda m, to, p: m.send_spy_reference([to], **p),
    MessageType.DEAL_WORD: lambda m, to, p: m.send_deal_word([to], **p),
    MessageType.JOIN_ROOM: lambda m, to, p: m.send_join_room([to], p["nickname"]),
    MessageType.UPDATE_CONFIG: lambda m, to, p: m.send_update_config([to], dict(p["settings"])),
    MessageType.START_GAME: lambda m, to, p: m.send_start_game([to]),
}
"""core 的單播訊息 → streaming 送出方法。"""

BROADCAST_SENDERS: dict[MessageType, BroadcastSender] = {
    MessageType.ROUND_RESULT: lambda m, p: m.broadcast_round_result(**p),
    MessageType.VOTE_RESULT: lambda m, p: m.broadcast_vote_result(**p),
    MessageType.GAME_OVER: lambda m, p: m.broadcast_game_over(**p),
    MessageType.ROOM_STATE: lambda m, p: m.broadcast_room_state(
        p["owner"], p["accepting"], [dict(x) for x in p["players"]], dict(p["settings"])
    ),
    MessageType.ROUND_STATE_SYNC: lambda m, p: m.broadcast_round_progress(**p),
}
"""core 的廣播訊息 → streaming 廣播方法。"""

INBOUND: dict[PacketType, tuple[MessageType, InboundParser]] = {
    PacketType.CANVAS_SNAPSHOT: (MessageType.CANVAS_SNAPSHOT, _same),
    PacketType.ACTION_RESULT: (MessageType.ACTION_RESULT, _same),
    PacketType.VOTE: (MessageType.VOTE, _same),
    PacketType.SPY_GUESS: (MessageType.SPY_GUESS, _same),
    PacketType.NEXT_ROUND: (MessageType.NEXT_ROUND, _same),
    PacketType.GALLERY: (MessageType.GALLERY, _same),
    PacketType.SPY_GALLERY: (MessageType.SPY_GALLERY, _same),
    PacketType.SPY_REFERENCE: (MessageType.SPY_REFERENCE, _same),
    PacketType.ROUND_RESULT: (MessageType.ROUND_RESULT, _same),
    PacketType.VOTE_RESULT: (MessageType.VOTE_RESULT, _same),
    PacketType.GAME_OVER: (MessageType.GAME_OVER, _same),
    PacketType.DEAL_WORD: (MessageType.DEAL_WORD, _same),
    PacketType.JOIN_ROOM: (MessageType.JOIN_ROOM, _same),
    PacketType.UPDATE_CONFIG: (MessageType.UPDATE_CONFIG, _same),
    PacketType.START_GAME: (MessageType.START_GAME, _same),
    PacketType.ROOM_STATE: (MessageType.ROOM_STATE, _same),
    PacketType.ROUND_STATE_SYNC: (MessageType.ROUND_STATE_SYNC, _round_state_in),
}
"""streaming 收到的封包 → core 的訊息種類與 payload 轉換。"""
