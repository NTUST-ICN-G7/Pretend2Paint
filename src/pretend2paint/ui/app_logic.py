"""UI 主程式的邏輯（不碰 tkinter）：決定顯示哪個畫面、轉換各畫面與 Core 的資料格式。

queue 契約見 ``common/app.py``；遊戲中的畫面一律依 Core 的 ``PlayerView``，這裡不判斷規則。
"""

import hashlib
import ipaddress
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any

from pretend2paint.common.app import (
    AppCommand,
    AppError,
    CreateRoom,
    EnterRoom,
    RoomEntered,
    RoomLeft,
    RoomListing,
    RoomsUpdated,
)
from pretend2paint.common.types import Drawing, Phase, PlayerId, Role, Stroke
from pretend2paint.core.flow import PlayerView, StartGame, SubmitDrawing, UiCommand, ViewChanged
from pretend2paint.core.flow.drawing_codec import MAX_POINTS, MAX_STROKES
from pretend2paint.ui.i18n import tr, word

CANVAS_WIDTH, CANVAS_HEIGHT = 1000, 750
"""把 Core 的 0～1 座標交給 B 的預覽元件時用的虛擬畫布大小。"""


class Screen(Enum):
    """主程式可以顯示的畫面。"""

    LANDING = auto()
    LOBBY = auto()
    ROLE = auto()
    DRAWING = auto()
    SPY_DRAWING = auto()
    VOTING = auto()
    SPY_GUESS = auto()
    RESULT = auto()
    WAITING = auto()


def screen_for(view: PlayerView | None, in_room: bool) -> Screen:
    """依 Core 的狀態決定畫面；資料還沒到齊時顯示等待，不猜。"""
    if not in_room:
        return Screen.LANDING
    if view is None:
        return Screen.WAITING
    if view.game_over is not None:
        return Screen.RESULT
    match view.phase:
        case Phase.LOBBY:
            return Screen.LOBBY
        case Phase.DEAL if view.my_role is not None and view.my_text:
            return Screen.ROLE
        case Phase.DRAWING if view.my_role is Role.CIVILIAN and not view.waiting:
            return Screen.DRAWING
        case Phase.SPY_ACTION if view.my_role is Role.SPY and not view.waiting:
            return Screen.SPY_DRAWING
        case Phase.VOTING:
            return Screen.VOTING
        case Phase.SPY_GUESS:
            return Screen.SPY_GUESS
        case Phase.REVEAL | Phase.ROUND_END:
            return Screen.RESULT
    return Screen.WAITING


_WAITING_TEXT = {
    Phase.DEAL: "正在發題……",
    Phase.DRAWING: "一般玩家正在畫圖……",
    Phase.SPY_ACTION: "間諜正在畫圖……",
    Phase.REVIEW: "正在審查畫作……",
}


def waiting_text(view: PlayerView | None) -> str:
    """等待畫面的文字。"""
    if view is None:
        return tr("連線中……")
    text = tr(_WAITING_TEXT.get(view.phase, "請稍候……"))
    if view.my_text and view.game_over is None:
        label = tr("你的提示") if view.my_role is Role.SPY else tr("你的題目")
        text += "\n\n" + tr("{label}：{text}", label=label, text=word(view.my_text))
    return text


@dataclass(slots=True)
class AppState:
    """主程式目前知道的事；只由 ui_queue 的事件改變。"""

    in_room: bool = False
    room: RoomEntered | None = None
    rooms: tuple[RoomListing, ...] = ()
    view: PlayerView | None = None
    error: str = ""

    def apply(self, event: Any) -> None:
        """套用 ui_queue 的一個事件；不認得的事件忽略。"""
        match event:
            case RoomsUpdated(rooms=rooms):
                self.rooms = rooms
            case RoomEntered():
                self.in_room, self.room, self.view, self.error = True, event, None, ""
            case RoomLeft():
                self.in_room, self.room, self.view, self.error = False, None, None, ""
            case ViewChanged(view=view):
                if self.in_room:  # 離開後才到的舊畫面不處理
                    self.view = view
                    self.error = "、".join(view.errors)
            case AppError(message=message):
                self.error = message

    @property
    def screen(self) -> Screen:
        return screen_for(self.view, self.in_room)

    @property
    def host_id(self) -> PlayerId | None:
        """房間 ID 就是開房者的 ID（common/app.py）。"""
        return None if self.room is None else self.room.room_id


def room_code(room_id: PlayerId) -> str:
    """給人看的 4 位數房號，由房間 ID 換算，每台電腦算出來都一樣。"""
    digest = hashlib.sha256(room_id.encode()).digest()
    return f"{int.from_bytes(digest[:8]) % 10_000:04d}"


def room_lines(rooms: Sequence[RoomListing]) -> tuple[str, ...]:
    """首頁的房間清單。"""
    return tuple(
        tr(
            "房號 {code}\u3000{name}（{players} 人，{state}）",
            code=room_code(r.room_id),
            name=r.name,
            players=r.players,
            state=tr("可加入") if r.open else tr("遊戲中"),
        )
        for r in rooms
    )


@dataclass(frozen=True, slots=True)
class RoomChoice:
    """Main Menu「附近的房間」的一列。"""

    code: str
    name: str
    players: int
    open: bool


def room_choices(rooms: Sequence[RoomListing]) -> tuple[RoomChoice, ...]:
    """可加入的房間排前面。"""
    choices = (RoomChoice(room_code(r.room_id), r.name, r.players, r.open) for r in rooms)
    return tuple(sorted(choices, key=lambda c: not c.open))


def enter_room(nickname: str, target: str, rooms: Sequence[RoomListing]) -> EnterRoom:
    """把玩家輸入的房號、房間名稱、ID 開頭或 IP 轉成 ``EnterRoom``。"""
    target = target.strip()
    if _is_address(target):
        return EnterRoom(nickname, address=target)
    matches = (
        [r for r in rooms if room_code(r.room_id) == target]
        or [r for r in rooms if r.name == target]
        or [r for r in rooms if r.room_id.startswith(target)]
    )
    room_id = matches[0].room_id if len(matches) == 1 else target
    return EnterRoom(nickname, room_id=room_id)


def _is_address(text: str) -> bool:
    host, _, port = text.partition(":")
    try:
        ipaddress.IPv4Address(host)
    except ValueError:
        return False
    return not port or port.isdigit()


def command_from_event(
    event: Mapping[str, Any], rooms: Sequence[RoomListing]
) -> AppCommand | UiCommand:
    """把 A、B 畫面送出的 dict 轉成正式指令。

    :raises ValueError: 不認得的事件。
    """
    payload = event.get("payload", {})
    match event.get("event"):
        case "CREATE_ROOM":
            nickname = payload["player_name"]
            return CreateRoom(tr("{name}的房間", name=nickname), nickname)
        case "JOIN_ROOM":
            return enter_room(payload["player_name"], payload["room_id"], rooms)
        case "START_GAME":
            return StartGame()
        case "SUBMIT_DRAWING":
            return SubmitDrawing(drawing_from_canvas(payload["drawing_data"]))
    raise ValueError(f"不認得的畫面事件：{event.get('event')!r}")


class EventAdapter:
    """代替 queue 交給 A、B 的畫面：收 dict，轉成正式指令後往外送。"""

    def __init__(self, send: Callable[[Any], None], state: AppState) -> None:
        self._send = send
        self._state = state

    def put(self, event: Mapping[str, Any]) -> None:
        self._send(command_from_event(event, self._state.rooms))


def drawing_from_canvas(data: Mapping[str, Any]) -> Drawing:
    """B 的畫布資料（像素）→ Core 的 ``Drawing``（0～1 比例），並壓在 Core 的上限內。"""
    width, height = max(1, int(data["width"])), max(1, int(data["height"]))
    raw = [s for s in data["strokes"] if s["points"]][:MAX_STROKES]
    step = 1
    while sum(len(_thin(s["points"], step)) for s in raw) > MAX_POINTS:
        step += 1
    return Drawing(
        strokes=tuple(
            Stroke(
                color=s["color"],
                width=min(1.0, s["width"] / width),
                points=tuple(
                    (_unit(x / width), _unit(y / height)) for x, y in _thin(s["points"], step)
                ),
            )
            for s in raw
        )
    )


def _thin[T](points: Sequence[T], step: int) -> list[T]:
    """每 step 點留一點，一定保留最後一點。"""
    kept = list(points[::step])
    if (len(points) - 1) % step:
        kept.append(points[-1])
    return kept


def _unit(value: float) -> float:
    return min(1.0, max(0.0, value))


def drawing_to_canvas(drawing: Drawing) -> dict[str, Any]:
    """Core 的 ``Drawing`` → B 的預覽元件看得懂的資料。"""
    return {
        "width": CANVAS_WIDTH,
        "height": CANVAS_HEIGHT,
        "strokes": [
            {
                "color": s.color,
                "width": max(1, round(s.width * CANVAS_WIDTH)),
                "points": [[x * CANVAS_WIDTH, y * CANVAS_HEIGHT] for x, y in s.points],
            }
            for s in drawing.strokes
        ],
    }
