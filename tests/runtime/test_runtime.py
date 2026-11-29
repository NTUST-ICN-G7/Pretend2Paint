"""GameRuntime 整合測試：真的 p2p（TCP + UDP）+ streaming + core，全部在 localhost。"""

import asyncio
import logging
import queue
import socket
from collections.abc import Callable
from typing import Any

import pytest

from pretend2paint.common.app import (
    AppError,
    CreateRoom,
    EnterRoom,
    LeaveRoom,
    RoomEntered,
    RoomLeft,
    RoomsUpdated,
    Shutdown,
)
from pretend2paint.common.types import Phase
from pretend2paint.core.flow import (
    CastVote,
    MessageType,
    StartGame,
    Unicast,
    UpdateConfig,
    ViewChanged,
)
from pretend2paint.runtime import GameRuntime, RuntimeOptions, RuntimeThread

LOCALHOST = "127.0.0.1"


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((LOCALHOST, 0))
        return s.getsockname()[1]


class Client:
    """一個玩家：GameRuntime + 它的 ui_queue（測試在同一個 event loop 裡跑多個）。"""

    def __init__(self, port: int, targets: tuple[tuple[str, int], ...]) -> None:
        self.port = port
        self.ui: queue.Queue[Any] = queue.Queue()
        self.events: list[Any] = []
        self.runtime = GameRuntime(
            self.ui,
            RuntimeOptions(
                discovery_port=port,
                discovery_targets=targets,
                discovery_interval=0.05,
                listen_host=LOCALHOST,
                seed=1,
            ),
        )

    def drain(self) -> None:
        while True:
            try:
                self.events.append(self.ui.get_nowait())
            except queue.Empty:
                return

    async def wait_for(self, pred: Callable[[Any], bool], timeout: float = 5.0) -> Any:
        """等到某個符合條件的事件（含已經收到的）。"""
        async with asyncio.timeout(timeout):
            while True:
                self.drain()
                for event in self.events:
                    if pred(event):
                        return event
                await asyncio.sleep(0.01)

    def last_view(self) -> Any:
        self.drain()
        views = [e.view for e in self.events if isinstance(e, ViewChanged)]
        return views[-1] if views else None

    async def wait_view(self, pred: Callable[[Any], bool], timeout: float = 5.0) -> Any:
        async with asyncio.timeout(timeout):
            while True:
                view = self.last_view()
                if view is not None and pred(view):
                    return view
                await asyncio.sleep(0.01)


def make_clients(n: int) -> list[Client]:
    ports = [free_udp_port() for _ in range(n)]
    targets = tuple((LOCALHOST, p) for p in ports)
    return [Client(p, targets) for p in ports]


def test_lobby_end_to_end_to_deal() -> None:
    """開房 → 大廳看到房間 → 用清單 / IP 加入 → 開房者改設定 → 開始 → 所有人進 DEAL。"""

    async def scenario() -> None:
        *clients, watcher = make_clients(5)  # watcher 晚點才開，用來看大廳清單
        host, *others = clients
        for c in clients:
            await c.runtime.start()
        try:
            await host.runtime.handle_command(CreateRoom("小明的房間", "小明"))
            entered = await host.wait_for(lambda e: isinstance(e, RoomEntered))
            assert entered.is_owner and entered.room_id == entered.my_id
            room_id = entered.room_id
            await host.wait_view(lambda v: v.is_owner and len(v.players) == 1)

            # 兩人從大廳清單加入
            for c, name in zip(others[:2], ["阿華", "阿美"], strict=True):
                listing = await c.wait_for(
                    lambda e: (
                        isinstance(e, RoomsUpdated) and any(r.room_id == room_id for r in e.rooms)
                    )
                )
                room = next(r for r in listing.rooms if r.room_id == room_id)
                assert room.name == "小明的房間" and room.open
                await c.runtime.handle_command(EnterRoom(name, room_id=room_id))
                joined = await c.wait_for(lambda e: isinstance(e, RoomEntered))
                assert not joined.is_owner and joined.room_id == room_id

            # 一人手動輸入開房者 IP（指定開房者的 discovery port）
            last = others[2]
            await last.runtime.handle_command(EnterRoom("阿強", address=f"{LOCALHOST}:{host.port}"))
            await last.wait_for(lambda e: isinstance(e, RoomEntered))

            # 四人都看到同一份名單；開房者可以開始，其他人不行
            for c in clients:
                await c.wait_view(lambda v: len(v.players) == 4)
            assert host.last_view().can_start
            assert not any(c.last_view().is_owner for c in others)

            # 大廳的房間廣告同步了人數（開一個新的觀察者看清單）
            await watcher.runtime.start()
            try:
                await watcher.wait_for(
                    lambda e: (
                        isinstance(e, RoomsUpdated)
                        and any(r.room_id == room_id and r.players == 4 for r in e.rooms)
                    )
                )
            finally:
                await watcher.runtime.stop()

            # 非開房者改設定：本機就擋下（PlayerEngine），不會送出
            await others[0].runtime.handle_command(UpdateConfig({"rounds": 3}))
            await others[0].wait_view(lambda v: v.errors)

            await host.runtime.handle_command(UpdateConfig({"rounds": 3}))
            for c in clients:
                await c.wait_view(lambda v: v.settings.get("rounds") == 3)

            await host.runtime.handle_command(StartGame())
            for c in clients:
                view = await c.wait_view(lambda v: v.phase is Phase.DEAL)
                assert view.round_no == 1 and view.total_rounds == 3
        finally:
            for c in clients:
                await c.runtime.stop()

    asyncio.run(scenario())


def test_leave_room_updates_roster_and_returns_to_lobby() -> None:
    async def scenario() -> None:
        host, guest = clients = make_clients(2)
        for c in clients:
            await c.runtime.start()
        try:
            await host.runtime.handle_command(CreateRoom("房間", "主"))
            room_id = (await host.wait_for(lambda e: isinstance(e, RoomEntered))).room_id
            await guest.wait_for(
                lambda e: isinstance(e, RoomsUpdated) and any(r.room_id == room_id for r in e.rooms)
            )
            await guest.runtime.handle_command(EnterRoom("客", room_id=room_id))
            await host.wait_view(lambda v: len(v.players) == 2)

            await guest.runtime.handle_command(LeaveRoom())
            await guest.wait_for(lambda e: isinstance(e, RoomLeft))
            assert guest.runtime.my_id is None
            await host.wait_view(lambda v: len(v.players) == 1)
            # 回到大廳後又看得到房間
            guest.events.clear()
            await guest.wait_for(
                lambda e: isinstance(e, RoomsUpdated) and any(r.room_id == room_id for r in e.rooms)
            )
        finally:
            for c in clients:
                await c.runtime.stop()

    asyncio.run(scenario())


def test_host_leaving_ends_game_for_players() -> None:
    async def scenario() -> None:
        host, guest = clients = make_clients(2)
        for c in clients:
            await c.runtime.start()
        try:
            await host.runtime.handle_command(CreateRoom("房間", "主"))
            room_id = (await host.wait_for(lambda e: isinstance(e, RoomEntered))).room_id
            await guest.runtime.handle_command(EnterRoom("客", address=f"{LOCALHOST}:{host.port}"))
            await guest.wait_view(lambda v: len(v.players) == 2)
            assert guest.runtime.my_id != room_id
            await host.runtime.handle_command(LeaveRoom())
            view = await guest.wait_view(lambda v: v.game_over is not None)
            assert view.game_over == "host_left"
        finally:
            for c in clients:
                await c.runtime.stop()

    asyncio.run(scenario())


def test_command_errors_are_reported_not_raised() -> None:
    async def scenario() -> None:
        (c,) = make_clients(1)
        await c.runtime.start()
        try:
            await c.runtime.handle_command(StartGame())
            await c.wait_for(lambda e: isinstance(e, AppError) and "還沒進房間" in e.message)
            await c.runtime.handle_command(EnterRoom("x", room_id="nope"))
            await c.wait_for(lambda e: isinstance(e, AppError) and "找不到" in e.message)
            await c.runtime.handle_command(EnterRoom("x", address="127.0.0.1:1"))
            await c.wait_for(lambda e: isinstance(e, AppError) and "沒有回覆" in e.message)
            await c.runtime.handle_command(CreateRoom("", "x"))
            await c.wait_for(lambda e: isinstance(e, AppError) and "房間名稱" in e.message)
            await c.runtime.handle_command(LeaveRoom())
            await c.wait_for(lambda e: isinstance(e, AppError) and "還沒進房間" in e.message)
        finally:
            await c.runtime.stop()

    asyncio.run(scenario())


def test_unsupported_message_is_logged_not_crash(caplog: pytest.LogCaptureFixture) -> None:
    """core 送出 streaming 還沒有對應封包的訊息時，只記 error log。"""

    async def scenario() -> None:
        (c,) = make_clients(1)
        await c.runtime.start()
        try:
            await c.runtime.handle_command(CreateRoom("房間", "主"))
            await c.wait_for(lambda e: isinstance(e, RoomEntered))
            with caplog.at_level(logging.WARNING):
                # 大廳投票：PlayerEngine 目前會在本機擋掉，不會送出
                await c.runtime.handle_command(CastVote("D1"))
                c.runtime._apply([Unicast(c.runtime.my_id, MessageType.VOTE, {"label": "D1"})])  # type: ignore[arg-type]
            assert "no streaming packet for unicast" in caplog.text
        finally:
            await c.runtime.stop()

    asyncio.run(scenario())


def test_runtime_thread_with_queues() -> None:
    """RuntimeThread：主執行緒只碰 queue（ADR 0004）。"""
    port = free_udp_port()
    net: queue.Queue[Any] = queue.Queue()
    ui: queue.Queue[Any] = queue.Queue()
    thread = RuntimeThread(
        net,
        ui,
        RuntimeOptions(
            discovery_port=port, discovery_targets=((LOCALHOST, port),), listen_host=LOCALHOST
        ),
    )
    thread.start()
    try:
        net.put(CreateRoom("背景", "主"))
        seen: list[Any] = []
        while not any(isinstance(e, ViewChanged) and e.view.players for e in seen):
            seen.append(ui.get(timeout=5))
        assert any(isinstance(e, RoomEntered) for e in seen)
        with pytest.raises(RuntimeError):
            thread.start()
    finally:
        thread.stop()
    assert not thread.is_alive
    net.put(Shutdown())  # 已停止：不會有人處理，也不會出錯
