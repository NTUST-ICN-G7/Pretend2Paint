"""core 的 `MessageType` ↔ streaming 的 `PacketType` 對照表。

core 只認 `MessageType`，streaming 只認 `PacketType`，runtime 在中間轉換。
**新增遊戲訊息時只要在這裡加一列**（送出、接收各一個），其他程式不用動。

目前只接了 core 與 streaming 欄位已經對齊的訊息（大廳、階段同步）。
其餘訊息（DEAL_WORD、CANVAS_SNAPSHOT、VOTE…）要等 streaming 依 core/DESIGN.md 第 7 節
補齊封包後再加；在那之前 runtime 會記 error log 並丟掉，不會讓程式掛掉。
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
    MessageType.JOIN_ROOM: lambda m, to, p: m.send_join_room([to], p["nickname"]),
    MessageType.UPDATE_CONFIG: lambda m, to, p: m.send_update_config([to], dict(p["settings"])),
    MessageType.START_GAME: lambda m, to, p: m.send_start_game([to]),
}
"""core 的單播訊息 → streaming 送出方法。"""

BROADCAST_SENDERS: dict[MessageType, BroadcastSender] = {
    MessageType.ROOM_STATE: lambda m, p: m.broadcast_room_state(
        p["owner"], p["accepting"], [dict(x) for x in p["players"]], dict(p["settings"])
    ),
    MessageType.ROUND_STATE_SYNC: lambda m, p: m.broadcast_round_progress(**p),
}
"""core 的廣播訊息 → streaming 廣播方法。"""

INBOUND: dict[PacketType, tuple[MessageType, InboundParser]] = {
    PacketType.JOIN_ROOM: (MessageType.JOIN_ROOM, _same),
    PacketType.UPDATE_CONFIG: (MessageType.UPDATE_CONFIG, _same),
    PacketType.START_GAME: (MessageType.START_GAME, _same),
    PacketType.ROOM_STATE: (MessageType.ROOM_STATE, _same),
    PacketType.ROUND_STATE_SYNC: (MessageType.ROUND_STATE_SYNC, _round_state_in),
}
"""streaming 收到的封包 → core 的訊息種類與 payload 轉換。"""
