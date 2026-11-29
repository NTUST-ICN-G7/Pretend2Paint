"""文字介面（cli.py）：只測輸入 → 指令、事件 → 輸出，不開網路。"""

import io
import queue
from typing import Any

from pretend2paint.cli import TextFrontend
from pretend2paint.common.app import (
    AppError,
    CreateRoom,
    EnterRoom,
    LeaveRoom,
    RoomEntered,
    RoomListing,
    RoomsUpdated,
)
from pretend2paint.core.flow import PlayerInfo, PlayerView, StartGame, UpdateConfig, ViewChanged


def make() -> tuple[TextFrontend, queue.Queue[Any], io.StringIO]:
    net: queue.Queue[Any] = queue.Queue()
    out = io.StringIO()
    return TextFrontend(net, out), net, out


def test_commands_are_put_on_net_queue() -> None:
    front, net, _ = make()
    front.on_event(RoomsUpdated((RoomListing("abcdef123", "房間", True, 1, "10.0.0.2"),)))
    assert front.on_line("create 我的房間 小明")
    assert front.on_line("join abcd 阿華")
    assert front.on_line("join 10.0.0.2 阿美")
    assert front.on_line("rounds 3")
    assert front.on_line("start")
    assert front.on_line("leave")
    assert not front.on_line("quit")
    assert [net.get_nowait() for _ in range(6)] == [
        CreateRoom("我的房間", "小明"),
        EnterRoom("阿華", room_id="abcdef123"),
        EnterRoom("阿美", address="10.0.0.2"),
        UpdateConfig({"rounds": 3}),
        StartGame(),
        LeaveRoom(),
    ]


def test_events_are_printed() -> None:
    front, net, out = make()
    front.on_event(RoomsUpdated((RoomListing("abcdef123", "房間", True, 2, "10.0.0.2"),)))
    front.on_event(RoomEntered("abcdef123", "abcdef123", True, ("10.0.0.2",)))
    view = PlayerView(players=(PlayerInfo("a", "小明"),), is_owner=True, errors=("暱稱不可空白",))
    front.on_event(ViewChanged(view))
    front.on_event(AppError("連不上"))
    assert front.on_line("unknown")
    text = out.getvalue()
    for expected in (
        "房間",
        "2 人",
        "你是開房者",
        "10.0.0.2",
        "小明",
        "暱稱不可空白",
        "連不上",
        "看不懂",
    ):
        assert expected in text
    assert net.empty()
