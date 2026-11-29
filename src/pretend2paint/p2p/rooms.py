"""大廳用的房間清單：`RoomBrowser` 與 `RoomInfo`。

`RoomBrowser` 只監聽 discovery，不加入任何房間；收到開房者的公告就加進清單。
房間 ID 就是開房者的 peer_id（見 issue #7），所以選定房間就等於知道房主（core 的 server_id）。
"""

import asyncio
import logging
import socket
from collections.abc import Callable
from dataclasses import dataclass

from pretend2paint.common.types import PlayerId

from .config import DEFAULT_DISCOVERY_PORT, QUERY_TIMEOUT, ROOM_TTL
from .discovery import DatagramHandlerProtocol, open_udp_endpoint
from .messages import MessageError, decode_announcement, encode_query

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class RoomInfo:
    """區網上的一個房間（全部是公開資訊）。

    Attributes:
        room_id: 房間 ID，**等於開房者的 peer_id**，也就是 core 的 `server_id`。
        name: 房間名稱。
        open: 是否還接受加入（開始遊戲後開房者會設成 False）。
        players: 目前人數（由開房者回報）。
        host: 開房者的 IP。
        port: 開房者的 TCP port，加入時 `await pool.connect(host, port)`。
    """

    room_id: PlayerId
    name: str
    open: bool
    players: int
    host: str
    port: int


type RoomsChangedHandler = Callable[[list[RoomInfo]], None]
"""`handler(rooms)`：房間清單有變動（新增、更新、消失）時呼叫，`rooms` 依名稱排序。"""


class RoomBrowser:
    """列出區網上的房間（大廳畫面用）。

    所有方法都在背景 asyncio 執行緒呼叫。加入房間後請 `stop()`，不用一直開著。

    Args:
        discovery_port: 監聽的 UDP port（要和 `ConnectionPool` 的 `discovery_port` 相同）。
        ttl: 超過幾秒沒再看到某房間的公告，就把它從清單移除。
    """

    def __init__(
        self, *, discovery_port: int = DEFAULT_DISCOVERY_PORT, ttl: float = ROOM_TTL
    ) -> None:
        self._port = discovery_port
        self._ttl = ttl
        self._rooms: dict[PlayerId, tuple[RoomInfo, float]] = {}
        self._handlers: list[RoomsChangedHandler] = []
        self._queries: set[asyncio.Future[RoomInfo]] = set()
        self._transport: asyncio.DatagramTransport | None = None
        self._task: asyncio.Task[None] | None = None

    @property
    def rooms(self) -> list[RoomInfo]:
        """目前看得到的房間，依名稱排序。"""
        return sorted((info for info, _ in self._rooms.values()), key=lambda r: (r.name, r.room_id))

    @property
    def is_running(self) -> bool:
        """`start()` 之後、`stop()` 之前為 True。"""
        return self._transport is not None

    def add_rooms_changed_handler(self, handler: RoomsChangedHandler) -> None:
        """註冊「房間清單有變動」的 callback。"""
        self._handlers.append(handler)

    async def start(self) -> None:
        """開始監聽。

        Raises:
            RuntimeError: 已經在執行。
            OSError: 開不了 UDP socket。
        """
        if self._transport is not None:
            raise RuntimeError("RoomBrowser already started")
        self._transport = await open_udp_endpoint(self._port, self._handle_datagram)
        self._task = asyncio.create_task(self._expire_loop(), name="p2p-room-browser")

    async def stop(self) -> None:
        """停止監聽並清空清單。可重複呼叫。"""
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None
        if self._transport is not None:
            self._transport.close()
            self._transport = None
        for fut in list(self._queries):
            fut.cancel()
        self._rooms.clear()

    async def query(
        self, host: str, *, port: int | None = None, timeout: float = QUERY_TIMEOUT
    ) -> RoomInfo:
        """直接詢問某個 IP 的開房者（手動輸入 IP、或區網擋廣播時用）。

        詢問從一個臨時 port 送出，開房者的回覆會直接回到這裡；回覆的房間也會加進 `rooms`。

        Args:
            host: 開房者的 IP 或主機名稱。
            port: 對方的 discovery port；預設和自己相同。
            timeout: 等待回覆的秒數。

        Raises:
            RuntimeError: 尚未 `start()`。
            OSError: 主機名稱解析失敗等。
            TimeoutError: 對方沒有回覆（不是開房者、防火牆擋住、IP 打錯）。
        """
        if self._transport is None:
            raise RuntimeError("RoomBrowser is not running")
        loop = asyncio.get_running_loop()
        infos = await loop.getaddrinfo(host, None, family=socket.AF_INET, type=socket.SOCK_DGRAM)
        ip = infos[0][4][0]
        fut: asyncio.Future[RoomInfo] = loop.create_future()

        def on_reply(data: bytes, addr: tuple[str, int]) -> None:
            info = self._accept(data, addr)
            if info is not None and addr[0] == ip and not fut.done():
                fut.set_result(info)

        transport, _ = await loop.create_datagram_endpoint(
            lambda: DatagramHandlerProtocol(on_reply), local_addr=("0.0.0.0", 0)
        )
        self._queries.add(fut)
        try:
            transport.sendto(encode_query(), (ip, port or self._port))
            async with asyncio.timeout(timeout):
                return await fut
        finally:
            self._queries.discard(fut)
            transport.close()

    # ------------------------------------------------------------ internals
    def _handle_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        self._accept(data, addr)

    def _accept(self, data: bytes, addr: tuple[str, int]) -> RoomInfo | None:
        """收到 datagram：是開房者的公告就更新清單並回傳 `RoomInfo`，否則回傳 `None`。"""
        try:
            ann = decode_announcement(data)
        except MessageError:
            return None  # 不是公告（例如房間詢問、別的程式）
        if ann.room_ad is None:
            return None  # 房間成員的公告，只用來連 mesh
        info = RoomInfo(
            room_id=ann.room,
            name=ann.room_ad.name,
            open=ann.room_ad.open,
            players=ann.room_ad.players,
            host=addr[0],
            port=ann.tcp_port,
        )
        previous = self._rooms.get(info.room_id)
        self._rooms[info.room_id] = (info, asyncio.get_running_loop().time())
        if previous is None or previous[0] != info:
            self._emit()
        return info

    async def _expire_loop(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            await asyncio.sleep(self._ttl / 4)
            now = loop.time()
            stale = [rid for rid, (_, seen) in self._rooms.items() if now - seen > self._ttl]
            for rid in stale:
                del self._rooms[rid]
            if stale:
                self._emit()

    def _emit(self) -> None:
        rooms = self.rooms
        for handler in list(self._handlers):
            try:
                handler(rooms)
            except Exception:
                logger.exception("rooms changed handler failed")
