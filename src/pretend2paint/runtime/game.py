"""GameRuntime：在背景 asyncio 執行緒裡把 p2p、streaming、core 接起來（core/DESIGN.md 第 2 節）。

- 大廳：用 `RoomBrowser` 列出房間，處理開房、加入、離開。
- 房間內：`ConnectionPool` + `StreamManager(local_peer_id=自己)` + `PlayerEngine`，
  開房者另外跑 `GameServer`。
- 執行 core 回傳的 Effect：送訊息、計時器、把 `ViewChanged` / `GameOver` 放進 ui_queue。

本機訊息（開房者自己 ↔ 自己的 GameServer）只靠 streaming 的 `local_peer_id` 轉交一次，
runtime 不會另外轉交（DESIGN 第 7.2 節、issue #7）。
"""

import asyncio
import json
import logging
import queue
import random
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

from pretend2paint.common.app import (
    AppCommand,
    AppError,
    CreateRoom,
    EnterRoom,
    LeaveRoom,
    RoomEntered,
    RoomLeft,
    RoomListing,
    RoomsUpdated,
    Shutdown,
)
from pretend2paint.common.types import PlayerId
from pretend2paint.core import rules
from pretend2paint.core.flow import (
    Broadcast,
    CancelTimer,
    Direction,
    Effect,
    Event,
    GameOver,
    GameServer,
    JoinRoom,
    MessageReceived,
    MessageType,
    PeerJoined,
    PeerLeft,
    PlayerEngine,
    Rejected,
    StartTimer,
    TimerFired,
    TimerId,
    UiCommand,
    Unicast,
    ViewChanged,
)
from pretend2paint.p2p import ConnectionPool, P2PError, RoomBrowser, RoomInfo, local_ip_addresses
from pretend2paint.streaming import STREAM_PROTOCOL_VERSION, StreamManager

from .messages import BROADCAST_SENDERS, INBOUND, UNICAST_SENDERS

logger = logging.getLogger(__name__)

ERR_IN_ROOM = "已經在房間裡了，請先離開"
ERR_NOT_IN_ROOM = "還沒進房間"
ERR_ROOM_NOT_FOUND = "找不到這個房間"
ERR_ROOM_CLOSED = "這個房間已經開始遊戲，不能加入"
ERR_NO_REPLY = "{address} 沒有回覆（不是開房者、IP 打錯，或被防火牆擋住）"
ERR_CONNECT = "連不上開房者：{error}"


@dataclass(frozen=True, slots=True)
class RuntimeOptions:
    """runtime 的網路設定；`None` 表示用 p2p 的預設值。主要給測試與實機除錯用。"""

    discovery_port: int | None = None
    """UDP discovery port（所有人要一樣）。"""
    discovery_targets: tuple[tuple[str, int], ...] | None = None
    """discovery 公告送往的位址；預設為區網廣播。"""
    discovery_interval: float | None = None
    listen_host: str | None = None
    """TCP 監聽位址。"""
    seed: int | None = None
    """GameServer 的亂數種子（測試用）；`None` 表示每次不同。"""
    browser_port: int | None = None
    full_round: bool = False
    """開房時送出投票與猜詞畫廊，可玩完整一局（DESIGN §2.4 尚待組長核准）。"""
    """可將公開房間清單與本機玩家專用的 UDP 埠分開。"""

    def pool_kwargs(self) -> dict[str, Any]:
        """轉成 `ConnectionPool` 的參數。"""
        kwargs: dict[str, Any] = {}
        if self.discovery_port is not None:
            kwargs["discovery_port"] = self.discovery_port
        if self.discovery_targets is not None:
            kwargs["discovery_targets"] = list(self.discovery_targets)
        if self.discovery_interval is not None:
            kwargs["discovery_interval"] = self.discovery_interval
        if self.listen_host is not None:
            kwargs["host"] = self.listen_host
        return kwargs

    def browser_kwargs(self) -> dict[str, Any]:
        """轉成 `RoomBrowser` 的參數。"""
        port = self.browser_port if self.browser_port is not None else self.discovery_port
        return {} if port is None else {"discovery_port": port}


class _Room:
    """目前所在房間的所有物件。"""

    def __init__(
        self,
        pool: ConnectionPool,
        manager: StreamManager,
        player: PlayerEngine,
        server: GameServer | None,
        room_name: str | None,
    ) -> None:
        self.pool = pool
        self.manager = manager
        self.player = player
        self.server = server
        self.room_name = room_name
        self.timers: dict[TimerId, asyncio.TimerHandle] = {}


class GameRuntime:
    """一個玩家（或開房者）的 runtime。所有方法都在同一條 asyncio 執行緒呼叫。

    Args:
        ui_queue: runtime → UI 的 thread-safe queue，放 `AppEvent`、`ViewChanged`、`GameOver`。
        options: 網路設定。
    """

    def __init__(self, ui_queue: queue.Queue[Any], options: RuntimeOptions | None = None) -> None:
        self._ui = ui_queue
        self._options = options or RuntimeOptions()
        self._rng = random.Random(self._options.seed)
        self._browser: RoomBrowser | None = None
        self._room: _Room | None = None

    @property
    def my_id(self) -> PlayerId | None:
        """房間內自己的 peer_id；不在房間時為 `None`。"""
        return self._room.pool.peer_id if self._room else None

    @property
    def is_running(self) -> bool:
        """是否在大廳（列房間中）或房間內。"""
        return self._browser is not None or self._room is not None

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        """進入大廳：開始列出房間。"""
        await self._start_browser()

    async def stop(self) -> None:
        """離開房間並停止所有網路活動。可重複呼叫。"""
        await self._leave_room()
        await self._stop_browser()

    # ------------------------------------------------------------ commands
    async def handle_command(self, command: AppCommand | UiCommand) -> None:
        """處理 UI 送來的一個指令。錯誤會以 `AppError` 回報，不會丟例外。"""
        try:
            match command:
                case CreateRoom():
                    await self._create_room(command)
                case EnterRoom():
                    await self._enter_room(command)
                case LeaveRoom():
                    if self._room is None:
                        self._emit(AppError(ERR_NOT_IN_ROOM))
                        return
                    await self._leave_room()
                    self._emit(RoomLeft())
                    await self._start_browser()
                case Shutdown():
                    await self.stop()
                case _:
                    if self._room is None:
                        self._emit(AppError(ERR_NOT_IN_ROOM))
                        return
                    self._apply(self._room.player.handle(command))
        except Exception:
            logger.exception("command %r failed", command)
            self._emit(AppError(f"內部錯誤：{type(command).__name__}"))

    async def _create_room(self, cmd: CreateRoom) -> None:
        if self._room is not None:
            self._emit(AppError(ERR_IN_ROOM))
            return
        try:
            pool = ConnectionPool.host_room(cmd.room_name, **self._options.pool_kwargs())
        except ValueError as exc:
            self._emit(AppError(f"房間名稱不合法：{exc}"))
            return
        records = json.loads(
            files("pretend2paint.core.part_b").joinpath("words.json").read_text(encoding="utf-8")
        )
        server = GameServer(
            pool.peer_id,
            self._rng,
            words=rules.WordBank.from_records(records),
            protocol_version=STREAM_PROTOCOL_VERSION,
            galleries=self._options.full_round,
        )
        await self._stop_browser()
        room = self._wire(pool, server_id=pool.peer_id, server=server, room_name=cmd.room_name)
        try:
            await pool.start()
        except OSError as exc:
            self._room = None
            self._emit(AppError(f"開房失敗：{exc}"))
            await self._start_browser()
            return
        self._entered(room)
        self._apply(room.player.handle(JoinRoom(cmd.nickname)))

    async def _enter_room(self, cmd: EnterRoom) -> None:
        if self._room is not None:
            self._emit(AppError(ERR_IN_ROOM))
            return
        info = await self._resolve_room(cmd)
        if info is None:
            return
        if not info.open:
            self._emit(AppError(ERR_ROOM_CLOSED))
            return
        await self._stop_browser()
        pool = ConnectionPool(room=info.room_id, **self._options.pool_kwargs())
        room = self._wire(pool, server_id=info.room_id, server=None, room_name=None)
        try:
            await pool.start()
            await pool.connect(info.host, info.port)
        except (OSError, TimeoutError, P2PError) as exc:
            await pool.stop()
            self._room = None
            self._emit(AppError(ERR_CONNECT.format(error=exc)))
            await self._start_browser()
            return
        self._entered(room)
        self._apply(room.player.handle(JoinRoom(cmd.nickname)))

    async def _resolve_room(self, cmd: EnterRoom) -> RoomInfo | None:
        if self._browser is None:
            await self._start_browser()
        browser = self._browser
        if browser is None:
            return None
        if cmd.address:
            ip, _, port_text = cmd.address.strip().partition(":")
            try:
                port = int(port_text) if port_text else None
                return await browser.query(ip, port=port)
            except ValueError:
                self._emit(AppError(f"位址格式不對：{cmd.address}"))
            except TimeoutError, OSError:
                self._emit(AppError(ERR_NO_REPLY.format(address=cmd.address)))
            return None
        for info in browser.rooms:
            if info.room_id == cmd.room_id:
                return info
        self._emit(AppError(ERR_ROOM_NOT_FOUND))
        return None

    # ------------------------------------------------------------ wiring
    def _wire(
        self,
        pool: ConnectionPool,
        *,
        server_id: PlayerId,
        server: GameServer | None,
        room_name: str | None,
    ) -> _Room:
        manager = StreamManager(pool, local_peer_id=pool.peer_id)
        room = _Room(
            pool,
            manager,
            PlayerEngine(pool.peer_id, server_id, protocol_version=STREAM_PROTOCOL_VERSION),
            server,
            room_name,
        )
        self._room = room
        pool.add_data_handler(manager.handle_incoming_data)
        pool.add_peer_left_handler(manager.remove_peer)
        pool.add_peer_joined_handler(lambda pid: self._on_peer(room, PeerJoined(pid)))
        pool.add_peer_left_handler(lambda pid: self._on_peer(room, PeerLeft(pid)))
        for packet_type, (message_type, parse) in INBOUND.items():
            manager.register_handler(
                packet_type,
                lambda sender, payload, mt=message_type, fn=parse: self._on_message(
                    room, sender, mt, fn(payload)
                ),
            )
        return room

    def _entered(self, room: _Room) -> None:
        self._emit(
            RoomEntered(
                room_id=room.pool.room,
                my_id=room.pool.peer_id,
                is_owner=room.server is not None,
                local_ips=tuple(local_ip_addresses()),
            )
        )

    async def _leave_room(self) -> None:
        room, self._room = self._room, None
        if room is None:
            return
        for handle in room.timers.values():
            handle.cancel()
        room.timers.clear()
        await room.pool.stop()

    # ------------------------------------------------------------ inbound
    def _on_message(
        self, room: _Room, sender: PlayerId, message_type: MessageType, payload: dict[str, Any]
    ) -> None:
        if room is not self._room:
            return  # 已經離開的房間
        event = MessageReceived(sender, message_type, payload)
        if message_type.direction is Direction.TO_SERVER:
            if room.server is None:
                logger.warning("drop %s from %s: not the room owner", message_type, sender)
                return
            self._dispatch(room, room.server, event)
        else:
            self._dispatch(room, room.player, event)

    def _on_peer(self, room: _Room, event: PeerJoined | PeerLeft) -> None:
        if room is not self._room:
            return
        if room.server is not None:
            self._dispatch(room, room.server, event)
        self._dispatch(room, room.player, event)

    def _on_timer(self, room: _Room, timer: TimerId) -> None:
        room.timers.pop(timer, None)
        if room is self._room and room.server is not None:
            self._dispatch(room, room.server, TimerFired(timer))

    def _dispatch(self, room: _Room, engine: GameServer | PlayerEngine, event: Event) -> None:
        try:
            effects = engine.handle(event)
        except Exception:
            logger.exception("%s failed on %r", type(engine).__name__, event)
            return
        self._apply(effects, room)

    # ------------------------------------------------------------ effects
    def _apply(self, effects: list[Effect], room: _Room | None = None) -> None:
        room = room or self._room
        if room is None or room is not self._room:
            return
        for effect in effects:
            try:
                self._apply_one(room, effect)
            except Exception:
                logger.exception("failed to apply %r", effect)

    def _apply_one(self, room: _Room, effect: Effect) -> None:
        match effect:
            case Unicast(to=to, message_type=kind, payload=payload):
                sender = UNICAST_SENDERS.get(kind)
                if sender is None:
                    logger.error("no streaming packet for unicast %s yet; dropped", kind)
                    return
                try:
                    sender(room.manager, to, payload)
                except P2PError as exc:
                    logger.warning("unicast %s to %s failed: %s", kind, to, exc)
            case Broadcast(message_type=kind, payload=payload):
                broadcaster = BROADCAST_SENDERS.get(kind)
                if broadcaster is None:
                    logger.error("no streaming packet for broadcast %s yet; dropped", kind)
                    return
                broadcaster(room.manager, payload)
                if kind is MessageType.ROOM_STATE:
                    self._advertise(room, payload)
            case StartTimer(timer=timer, seconds=seconds):
                loop = asyncio.get_running_loop()
                old = room.timers.pop(timer, None)
                if old is not None:
                    old.cancel()
                room.timers[timer] = loop.call_later(seconds, self._on_timer, room, timer)
            case CancelTimer(timer=timer):
                handle = room.timers.pop(timer, None)
                if handle is not None:
                    handle.cancel()
            case ViewChanged() | GameOver():
                self._emit(effect)
            case Rejected(to=to, action=action, reason=reason, detail=detail):
                logger.info("server rejected %s from %s: %s %s", action, to, reason, detail)
                if to == room.pool.peer_id:
                    self._emit(AppError(f"操作被拒絕（{reason}）{detail}"))

    def _advertise(self, room: _Room, payload: Any) -> None:
        """開房者把公開名單同步到 p2p 的房間廣告，大廳清單才看得到人數與是否還能加入。"""
        if room.room_name is None:
            return
        room.pool.set_room_info(
            room.room_name, open=bool(payload["accepting"]), players=len(payload["players"])
        )

    # ------------------------------------------------------------ lobby
    async def _start_browser(self) -> None:
        if self._browser is not None:
            return
        browser = RoomBrowser(**self._options.browser_kwargs())
        browser.add_rooms_changed_handler(self._on_rooms)
        try:
            await browser.start()
        except OSError as exc:
            self._emit(AppError(f"無法列出房間：{exc}"))
            return
        self._browser = browser
        self._on_rooms(browser.rooms)

    async def _stop_browser(self) -> None:
        browser, self._browser = self._browser, None
        if browser is not None:
            await browser.stop()

    def _on_rooms(self, rooms: list[RoomInfo]) -> None:
        self._emit(
            RoomsUpdated(
                tuple(
                    RoomListing(
                        room_id=r.room_id, name=r.name, open=r.open, players=r.players, host=r.host
                    )
                    for r in rooms
                )
            )
        )

    def _emit(self, event: object) -> None:
        self._ui.put(event)
