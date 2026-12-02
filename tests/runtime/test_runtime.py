"""GameRuntime 整合測試：真的 p2p（TCP + UDP）+ streaming + core，全部在 localhost。"""

import asyncio
import logging
import queue
import socket
from collections import Counter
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
from pretend2paint.common.types import Drawing, Phase, Role, Stroke
from pretend2paint.core import rules
from pretend2paint.core.flow import (
    CastVote,
    GuessWord,
    MessageType,
    NextRound,
    StartGame,
    SubmitDrawing,
    Unicast,
    UpdateConfig,
    ViewChanged,
    drawing_to_payload,
)
from pretend2paint.core.flow.server import GameServer
from pretend2paint.core.flow.views import VoteState
from pretend2paint.runtime import GameRuntime, RuntimeOptions, RuntimeThread
from pretend2paint.streaming import PacketType
from pretend2paint.ui.app_logic import Screen, screen_for
from pretend2paint.ui.round_result import round_result_model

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
                c.runtime._apply(
                    [Unicast(c.runtime.my_id, MessageType.REVIEW_FLAG, {"label": "D1"})]
                )  # type: ignore[arg-type]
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


def test_four_private_deals_then_drawing_on_runtime() -> None:
    """Run real runtimes and check the first display of each private deal."""
    from pretend2paint.common.types import Role

    async def scenario():
        clients = make_clients(4)
        host, *guests = clients
        for client in clients:
            await client.runtime.start()
        try:
            await host.runtime.handle_command(CreateRoom("First demo", "Host"))
            await host.wait_for(lambda event: isinstance(event, RoomEntered))
            for i, guest in enumerate(guests):
                await guest.runtime.handle_command(
                    EnterRoom(f"Guest{i}", address=f"{LOCALHOST}:{host.port}")
                )
                await guest.wait_for(lambda event: isinstance(event, RoomEntered))
            for client in clients:
                await client.wait_view(lambda view: len(view.players) == 4)
            await host.runtime.handle_command(UpdateConfig({"phase_seconds": {"deal": 1}}))
            await host.wait_view(lambda view: view.settings["phase_seconds"]["deal"] == 1)
            await host.runtime.handle_command(StartGame())
            await asyncio.gather(
                *(client.wait_view(lambda v: v.phase is Phase.DEAL) for client in clients)
            )
            views = await asyncio.gather(
                *(
                    client.wait_view(lambda v: v.my_role is not None, timeout=2)
                    for client in clients
                )
            )
            spies = [view for view in views if view.my_role is Role.SPY]
            answers = {view.my_text for view in views if view.my_role is Role.CIVILIAN}
            assert len(spies) == 1 and len(answers) == 1
            assert spies[0].my_text and spies[0].my_text not in answers
            for client in clients:
                drawing = await client.wait_view(lambda v: v.phase is Phase.DRAWING)
                assert drawing.waiting == (drawing.my_role is Role.SPY)
                deals = [
                    event.view
                    for event in client.events
                    if isinstance(event, ViewChanged)
                    and event.view.phase is Phase.DEAL
                    and event.view.my_role is not None
                ]
                assert len(deals) == 1
        finally:
            for client in clients:
                await client.runtime.stop()

    asyncio.run(scenario())


# Only these synthetic, public fixtures may enter the pre-reveal gallery in this test.
def sample_drawing(n):
    return Drawing((Stroke("#123456", 0.1, ((n / 12, 0.25), (0.8, 0.6))),))


async def open_match(clients, rounds=1, *, drawing_seconds=1):
    host, *peers = clients
    for c in clients:
        await c.runtime.start()
    await host.runtime.handle_command(CreateRoom("acceptance", "host"))
    await host.wait_view(lambda v: v.is_owner)
    for i, client in enumerate(peers):
        await client.runtime.handle_command(
            EnterRoom(f"p{i + 1}", address=f"{LOCALHOST}:{host.port}")
        )
    for client in clients:
        await client.wait_view(lambda v: len(v.players) == len(clients))
    durations = dict.fromkeys(("deal", "spy_action", "reveal"), 1)
    durations.update(drawing=drawing_seconds, voting=5, spy_guess=5)
    await host.runtime.handle_command(UpdateConfig({"rounds": rounds, "phase_seconds": durations}))
    await host.wait_view(lambda v: v.settings["phase_seconds"]["drawing"] == drawing_seconds)
    await host.runtime.handle_command(StartGame())


def test_localhost_canvas_receipts_unicast_retry_and_host_loopback() -> None:
    async def scenario() -> None:
        host, *guests = clients = make_clients(4)
        try:
            await open_match(clients, drawing_seconds=15)
            for c in clients:
                await c.wait_view(lambda v: v.phase is Phase.DRAWING)
            assert host.last_view().my_role is Role.CIVILIAN
            guest = next(c for c in guests if c.last_view().my_role is Role.CIVILIAN)
            host_id = host.runtime.my_id
            guest_id = guest.runtime.my_id
            receipts = {c: [] for c in clients}
            for c in clients:
                c.runtime._room.manager.register_handler(
                    PacketType.ACTION_RESULT,
                    lambda sender, payload, c=c: receipts[c].append((sender, payload)),
                )

            original = sample_drawing(1)
            await host.runtime.handle_command(SubmitDrawing(sample_drawing(0)))
            await guest.runtime.handle_command(SubmitDrawing(original))
            for c in (host, guest):
                await c.wait_view(lambda v: v.my_submitted)

            server = host.runtime._room.server
            match_id = server.debug_snapshot()["match_id"]
            stored = server._drawings[guest_id]
            guest.runtime._room.manager.send_canvas_snapshot(
                [host_id],
                drawing_to_payload(sample_drawing(2)),
                match_id=match_id,
                attempt_id=1,
                req=1,
            )
            invalid = Drawing((Stroke("invalid", 0.1, ((0.2, 0.3),)),))
            for c in (host, guest):
                await c.runtime.handle_command(SubmitDrawing(invalid))
                assert (await c.wait_view(lambda v: v.errors)).my_submitted

            first = dict(req=1, action="canvas_snapshot", accepted=True, reason=None, attempt_id=1)
            rejected = {**first, "req": 2, "accepted": False, "reason": "bad_payload"}
            assert receipts[host] == [(host_id, first), (host_id, rejected)]
            assert receipts[guest] == [(host_id, first), (host_id, first), (host_id, rejected)]
            assert all(not receipts[c] for c in guests if c is not guest)
            assert server._drawings[guest_id] is stored and stored == original
            assert server._drawings[host_id] == sample_drawing(0)
            for c in (host, guest):
                assert (
                    sum(
                        isinstance(event, ViewChanged) and event.view.drawing_result is not None
                        for event in c.events
                    )
                    == 2
                )
                assert not any(isinstance(event, AppError) for event in c.events)
        finally:
            for c in reversed(clients):
                await c.runtime.stop()

    asyncio.run(scenario())


def test_localhost_canvas_acceptance_survives_rejected_pending_replacement() -> None:
    async def scenario() -> None:
        host, *guests = clients = make_clients(4)
        try:
            await open_match(clients, drawing_seconds=15)
            for client in clients:
                await client.wait_view(lambda v: v.phase is Phase.DRAWING)
            guest = next(c for c in guests if c.last_view().my_role is Role.CIVILIAN)
            original = sample_drawing(1)
            invalid = Drawing((Stroke("invalid", 0.1, ((0.2, 0.3),)),))
            await guest.runtime.handle_command(SubmitDrawing(original))
            await guest.runtime.handle_command(SubmitDrawing(invalid))
            pending = guest.last_view()
            assert pending.drawing_pending == 2 and not pending.my_submitted
            final = await guest.wait_view(lambda v: v.drawing_result == (2, False))
            assert final.my_submitted and final.drawing_pending is None
            assert final.errors
            assert host.runtime._room.server._drawings[guest.runtime.my_id] == original
        finally:
            for client in reversed(clients):
                await client.runtime.stop()

    asyncio.run(scenario())


async def draw_until_spy(clients, attempt):
    for c in clients:
        await c.wait_view(lambda v: v.phase is Phase.DRAWING and v.attempt_id == attempt)
    civilians = [c for c in clients if c.last_view().my_role is Role.CIVILIAN]
    (spy,) = [c for c in clients if c.last_view().my_role is Role.SPY]
    assert len(civilians) == len(clients) - 1
    assert all(screen_for(c.last_view(), True) is Screen.DRAWING for c in civilians)
    assert screen_for(spy.last_view(), True) is Screen.WAITING
    for c in civilians:
        await c.runtime.handle_command(SubmitDrawing(sample_drawing(11)))
        await c.runtime.handle_command(SubmitDrawing(sample_drawing(clients.index(c))))
    await spy.wait_view(lambda v: v.phase is Phase.SPY_ACTION and v.reference is not None)
    assert spy.last_view().reference in {sample_drawing(clients.index(c)) for c in civilians}
    assert screen_for(spy.last_view(), True) is Screen.SPY_DRAWING
    assert all(c.last_view().reference is None for c in civilians)
    await spy.runtime.handle_command(SubmitDrawing(sample_drawing(clients.index(spy))))
    return civilians, spy


@pytest.mark.parametrize("size", [4, 7, 10])
def test_localhost_fixture_game_to_ranking(size, monkeypatch):
    clients = make_clients(size)
    fixtures = {sample_drawing(i) for i in range(size)}
    monkeypatch.setattr(
        GameServer, "_gallery_permitted", lambda server: set(server._drawings.values()) == fixtures
    )

    async def scenario():
        host = clients[0]
        try:
            rounds = 2 if size == 4 else 1
            await open_match(clients, rounds)
            results = Counter()
            private_deliveries = []
            for c in clients:
                manager = c.runtime._room.manager
                manager.register_handler(
                    PacketType.ROUND_RESULT,
                    lambda sender, data, pid=c.runtime.my_id: results.update(
                        [(pid, data["attempt_id"])]
                    ),
                )
                for kind in (PacketType.GALLERY, PacketType.SPY_GALLERY, PacketType.SPY_REFERENCE):
                    manager.register_handler(
                        kind,
                        lambda sender, data, pid=c.runtime.my_id, kind=kind: (
                            private_deliveries.append((pid, kind, data))
                        ),
                    )
            for attempt in range(1, rounds + 1):
                civilians, spy = await draw_until_spy(clients, attempt)
                for c in civilians:
                    v = await c.wait_view(
                        lambda v: v.phase is Phase.VOTING and v.vote_state is VoteState.OPEN
                    )
                    assert len(v.gallery) == size and v.reveal is None
                    by_picture = {item.drawing: item.label for item in v.gallery}
                    assert len(by_picture) == size
                    assert set(v.vote_options) == set(by_picture.values()) - {
                        by_picture[sample_drawing(clients.index(c))],
                        v.safe_label,
                    }
                assert spy.last_view().gallery == ()
                for c in civilians:
                    by_picture = {item.drawing: item.label for item in c.last_view().gallery}
                    if attempt == 1:
                        target = by_picture[sample_drawing(clients.index(spy))]
                    else:
                        target = next(
                            (
                                opt
                                for opt in sorted(c.last_view().vote_options)
                                if opt != by_picture[sample_drawing(clients.index(spy))]
                            ),
                            None,
                        )
                    await c.runtime.handle_command(CastVote(target))
                if attempt == 1:
                    await spy.wait_view(lambda v: v.must_guess and len(v.gallery) == size)
                    assert not any(c.last_view().must_guess for c in civilians)
                    await spy.runtime.handle_command(GuessWord(civilians[0].last_view().my_text))
                for c in clients:
                    v = await c.wait_view(
                        lambda v, attempt=attempt: v.reveal is not None and v.attempt_id == attempt
                    )
                    assert v.snapshot_round == attempt and len(v.reveal.items) == size
                    assert sum(item.votes for item in v.reveal.items) > 0
                    assert v.reveal.outcome == ("caught" if attempt == 1 else "escaped")
                    assert v.reveal.guess_correct is (True if attempt == 1 else None)
                    assert v.reveal.spy == spy.runtime.my_id
                    assert screen_for(v, True) is Screen.RESULT
                packets = [
                    (pid, kind, p)
                    for pid, kind, p in private_deliveries
                    if p["attempt_id"] == attempt
                ]
                spy_id = spy.runtime.my_id
                assert [pid for pid, kind, p in packets if kind == PacketType.SPY_REFERENCE] == [
                    spy_id
                ]
                assert [pid for pid, kind, p in packets if kind == PacketType.SPY_GALLERY] == (
                    [spy_id] if attempt == 1 else []
                )
                assert sorted(
                    pid for pid, kind, p in packets if kind == PacketType.GALLERY
                ) == sorted(c.runtime.my_id for c in civilians)
                assert all(
                    set(p) == {"match_id", "attempt_id", "drawing"}
                    for _, kind, p in packets
                    if kind == PacketType.SPY_REFERENCE
                )
                assert all(
                    set(item) == {"label", "drawing"}
                    for _, _, p in packets
                    for item in p.get("items", [])
                )
                assert all(results[c.runtime.my_id, attempt] == 1 for c in clients)
                if attempt != rounds:
                    await host.wait_view(lambda v: v.can_next_round)
                    await host.runtime.handle_command(NextRound())
            for c in clients:
                v = await c.wait_view(lambda v: v.game_over == "finished")
                assert len(v.ranking) == size
                assert v.ranking == tuple(rules.rank_with_ties({p.id: p.score for p in v.players}))
                assert v.ranking == host.last_view().ranking
            server = host.runtime._room.server
            assert server._state.progress.attempts_settled == rounds
            assert sum(server._state.spy_history.values()) == rounds
        finally:
            for c in reversed(clients):
                await c.runtime.stop()

    asyncio.run(scenario())


def test_localhost_unapproved_gallery_stays_private_and_disconnect_voids():
    async def scenario():
        clients = make_clients(4)
        try:
            await open_match(clients)
            await draw_until_spy(clients, 1)
            await asyncio.sleep(3.2)
            server = clients[0].runtime._room.server
            assert server._timer is None and len(server._drawings) == 4
            for c in clients:
                assert c.last_view().gallery == () and c.last_view().reveal is None
            await clients[-1].runtime.handle_command(LeaveRoom())
            for c in clients[:-1]:
                v = await c.wait_view(lambda v: v.game_over == "not_enough_players")
                assert v.reveal is None and v.last_round.status == "void_disconnect"
                assert set(v.last_round.total_delta.values()) == {0}
                assert v.snapshot_round == 0 and len(v.ranking) == 3
        finally:
            for c in reversed(clients):
                await c.runtime.stop()

    asyncio.run(scenario())


@pytest.mark.parametrize("committed", [False, True])
def test_host_left_preserves_only_the_last_committed_snapshot(committed, monkeypatch):
    async def scenario():
        clients = make_clients(4)
        host, *others = clients
        try:
            await open_match(clients, 2)
            if committed:
                civilians, spy = await draw_until_spy(clients, 1)
                allowed = {sample_drawing(i) for i in range(len(clients))}
                monkeypatch.setattr(
                    host.runtime._room.server,
                    "_gallery_permitted",
                    lambda: set(host.runtime._room.server._drawings.values()) == allowed,
                )
                for c in civilians:
                    await c.wait_view(lambda v: v.gallery)
                    await c.runtime.handle_command(CastVote(None))
                await spy.wait_view(lambda v: v.must_guess)
                await spy.runtime.handle_command(GuessWord("wrong fixture"))
                for c in clients:
                    await c.wait_view(lambda v: v.last_round and v.reveal)
            else:
                await host.wait_view(lambda v: v.phase is Phase.DRAWING)
            snapshots = [c.last_view().ranking for c in others]
            await host.runtime.handle_command(LeaveRoom())
            for c, previous in zip(others, snapshots, strict=True):
                v = await c.wait_view(lambda v: v.game_over == "host_left")
                assert v.snapshot_round == (1 if committed else None)
                assert v.ranking == previous
                assert bool(v.ranking) == committed
                report = round_result_model(v)
                assert report.ranking_title != "最終排名"
        finally:
            for c in reversed(clients):
                await c.runtime.stop()

    asyncio.run(scenario())
