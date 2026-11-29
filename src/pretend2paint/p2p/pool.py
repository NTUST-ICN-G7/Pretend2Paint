"""TCP full-mesh connection pool。

每兩個節點之間維持一條 TCP 連線。連線建立後先互送 `Hello`（handshake）確認
peer_id 與 room，之後連線上傳 p2p frame：`DATA` 包著上層（streaming）送下來的 raw bytes，
`PING` 是心跳。連續 `heartbeat_timeout` 秒沒收到對方任何 frame 就判定斷線。
"""

import asyncio
import logging
import uuid
from collections.abc import Callable, Coroutine, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from pretend2paint.common.types import PlayerId

from .config import (
    CONNECT_TIMEOUT,
    DEFAULT_DISCOVERY_PORT,
    DEFAULT_LISTEN_HOST,
    DEFAULT_ROOM,
    DEFAULT_TCP_PORT,
    DIAL_DELAY_INTERVALS,
    DISCOVERY_INTERVAL,
    HANDSHAKE_TIMEOUT,
    HEARTBEAT_INTERVAL,
    HEARTBEAT_TIMEOUT,
    MAX_FRAME_SIZE,
    MAX_WRITE_BUFFER,
    RETIRED_DRAIN_TIMEOUT,
)
from .discovery import Discovery
from .messages import (
    FRAME_DATA,
    FRAME_HEADER_SIZE,
    FRAME_PING,
    HANDSHAKE_HEADER_SIZE,
    Announcement,
    Hello,
    MessageError,
    RoomAd,
    decode_hello,
    encode_frame_header,
    encode_hello,
    parse_frame_header,
    parse_hello_header,
    validate_room_ad,
)

_PING_FRAME = encode_frame_header(FRAME_PING, 0)

logger = logging.getLogger(__name__)

type DataHandler = Callable[[PlayerId, bytes], None]
"""`handler(peer_id, raw_bytes)`：收到某個 peer 的資料。"""

type PeerHandler = Callable[[PlayerId], None]
"""`handler(peer_id)`：peer 加入或離開。"""


class P2PError(Exception):
    """p2p 模組錯誤的基底類別。"""


class PeerNotConnectedError(P2PError, LookupError):
    """指定的 peer 目前沒有連線。"""


class HandshakeError(P2PError):
    """連線建立後 handshake 失敗（格式錯誤、room 不同、連到自己、逾時）。"""


@dataclass(eq=False)
class _Connection:
    peer_id: PlayerId
    reader: asyncio.StreamReader
    writer: asyncio.StreamWriter
    outbound: bool
    last_rx: float = 0.0
    retired: bool = False
    """重複連線中被淘汰的那條：不再送資料，只把對方已送出的讀完。"""
    task: asyncio.Task[None] | None = field(default=None)
    heartbeat: asyncio.Task[None] | None = field(default=None)


class ConnectionPool:
    """P2P 節點：UDP discovery + TCP full-mesh 連線池。

    所有方法都必須在背景 asyncio 執行緒（event loop 所在的執行緒）呼叫，
    見 docs/decisions/0004-threading-model.md。

    Args:
        peer_id: 自己的 id；省略時自動產生（uuid4 hex）。
        room: 網路分區名稱，只會和同一個 room 的節點互連。
        host: TCP 監聽位址。
        port: TCP 監聽 port，0 表示由系統挑選。
        discovery: 是否啟用 UDP broadcast discovery。
        discovery_port: UDP discovery 使用的 port。
        discovery_targets: announcement 送往的 `(host, port)`；預設為區網廣播。
        discovery_interval: 廣播間隔（秒）。
        max_write_buffer: 每條連線尚未送出的資料上限（bytes），超過就斷開該連線。
        heartbeat_interval: 心跳間隔（秒）。
        heartbeat_timeout: 連續幾秒沒收到對方任何資料就判定斷線；必須大於 `heartbeat_interval`。

    Raises:
        ValueError: 心跳參數不合理。
    """

    def __init__(
        self,
        peer_id: PlayerId | None = None,
        *,
        room: str = DEFAULT_ROOM,
        host: str = DEFAULT_LISTEN_HOST,
        port: int = DEFAULT_TCP_PORT,
        discovery: bool = True,
        discovery_port: int = DEFAULT_DISCOVERY_PORT,
        discovery_targets: Sequence[tuple[str, int]] | None = None,
        discovery_interval: float = DISCOVERY_INTERVAL,
        max_write_buffer: int = MAX_WRITE_BUFFER,
        heartbeat_interval: float = HEARTBEAT_INTERVAL,
        heartbeat_timeout: float = HEARTBEAT_TIMEOUT,
    ) -> None:
        if heartbeat_interval <= 0 or heartbeat_timeout <= heartbeat_interval:
            raise ValueError("need 0 < heartbeat_interval < heartbeat_timeout")
        self._peer_id: PlayerId = peer_id or uuid.uuid4().hex
        self._max_write_buffer = max_write_buffer
        self._heartbeat_interval = heartbeat_interval
        self._heartbeat_timeout = heartbeat_timeout
        self._room = room
        self._host = host
        self._port = port
        self._server: asyncio.Server | None = None
        self._listen_port = 0
        self._conns: dict[PlayerId, _Connection] = {}
        self._dialing: set[tuple[str, int]] = set()
        self._dial_delay = discovery_interval * DIAL_DELAY_INTERVALS
        self._sightings: dict[PlayerId, tuple[float, float]] = {}
        """discovery 看到但還沒連上的 peer：(第一次看到, 最後一次看到) 的時間。"""
        self._background: set[asyncio.Task[None]] = set()
        self._data_handlers: list[DataHandler] = []
        self._joined_handlers: list[PeerHandler] = []
        self._left_handlers: list[PeerHandler] = []
        self._discovery: Discovery | None = None
        self._room_ad: RoomAd | None = None
        if discovery:
            targets = discovery_targets or Discovery.default_targets(discovery_port)
            self._discovery = Discovery(
                peer_id=self._peer_id,
                room=room,
                listen_port=discovery_port,
                targets=targets,
                on_found=self._on_discovered,
                interval=discovery_interval,
            )

    @classmethod
    def host_room(
        cls, name: str, *, peer_id: PlayerId | None = None, **kwargs: Any
    ) -> ConnectionPool:
        """建立一個「開房者」的連線池：`room` 設成自己的 peer_id，並公告房間名稱。

        房間 ID 就是開房者的 peer_id（issue #7），其他人用 `RoomBrowser` 看得到這個房間。
        其餘參數同 `ConnectionPool`（不可再傳 `room`）。

        Raises:
            ValueError: 房間名稱不合法，或傳了 `room`。
        """
        if "room" in kwargs:
            raise ValueError("host_room() sets room to the host's own peer_id")
        pid = peer_id or uuid.uuid4().hex
        pool = cls(pid, room=pid, **kwargs)
        pool.set_room_info(name)
        return pool

    # ------------------------------------------------------------ properties
    @property
    def peer_id(self) -> PlayerId:
        """自己的 peer id。"""
        return self._peer_id

    @property
    def room(self) -> str:
        """所在的 room 名稱。"""
        return self._room

    @property
    def is_room_owner(self) -> bool:
        """自己是不是這個房間的開房者（`room == peer_id`）。"""
        return self._room == self._peer_id

    @property
    def room_info(self) -> RoomAd | None:
        """目前公告的房間資訊；不是開房者或還沒設定時為 `None`。"""
        return self._room_ad

    def set_room_info(self, name: str, *, open: bool = True, players: int = 0) -> None:
        """開房者更新 discovery 公告裡的房間資訊（會立刻廣播一次）。

        只放公開資訊。開始遊戲後建議設 `open=False`，名單變動時更新 `players`。

        Raises:
            ValueError: 不是開房者（`room != peer_id`），或參數不合法。
        """
        if not self.is_room_owner:
            raise ValueError("only the room owner (room == peer_id) can advertise a room")
        ad = RoomAd(name=name, open=open, players=players)
        validate_room_ad(ad)
        self._room_ad = ad
        if self._discovery is not None:
            self._discovery.room_ad = ad
            self._discovery.announce_now()

    @property
    def discovery_port(self) -> int | None:
        """UDP discovery 監聽的 port；沒有啟用 discovery 時為 `None`。"""
        return self._discovery.listen_port if self._discovery is not None else None

    @property
    def listen_port(self) -> int:
        """實際監聽的 TCP port（`start()` 之前為 0）。"""
        return self._listen_port

    @property
    def peers(self) -> frozenset[PlayerId]:
        """目前已完成 handshake 的 peer id（不含自己）。"""
        return frozenset(self._conns)

    @property
    def is_running(self) -> bool:
        """`start()` 之後、`stop()` 之前為 True。"""
        return self._server is not None

    # ------------------------------------------------------------ callbacks
    def add_data_handler(self, handler: DataHandler) -> None:
        """註冊「收到資料」的 callback：`handler(peer_id, raw_bytes)`。"""
        self._data_handlers.append(handler)

    def add_peer_joined_handler(self, handler: PeerHandler) -> None:
        """註冊「peer 連上（handshake 完成）」的 callback：`handler(peer_id)`。"""
        self._joined_handlers.append(handler)

    def add_peer_left_handler(self, handler: PeerHandler) -> None:
        """註冊「peer 斷線」的 callback：`handler(peer_id)`。"""
        self._left_handlers.append(handler)

    # ------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        """開始監聽 TCP，並啟動 discovery（若有啟用）。

        Raises:
            RuntimeError: 已經在執行。
            OSError: port 被占用等 socket 錯誤。
        """
        if self._server is not None:
            raise RuntimeError("ConnectionPool already started")
        self._server = await asyncio.start_server(self._on_inbound, self._host, self._port)
        self._listen_port = self._server.sockets[0].getsockname()[1]
        logger.info("p2p %s listening on TCP %d", self._peer_id, self._listen_port)
        if self._discovery is not None:
            try:
                await self._discovery.start(self._listen_port)
            except OSError:
                await self.stop()
                raise

    async def stop(self) -> None:
        """關閉所有連線、server 與 discovery。可重複呼叫。

        自己關閉時**不會**觸發 `peer_left` callback。
        """
        if self._discovery is not None:
            await self._discovery.stop()
        if self._server is not None:
            self._server.close()
            self._server = None
        conns = list(self._conns.values())
        self._conns.clear()
        for conn in conns:
            conn.writer.close()
        tasks = [t for c in conns for t in (c.task, c.heartbeat) if t is not None]
        tasks += list(self._background)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._background.clear()
        self._listen_port = 0

    # ------------------------------------------------------------ connect
    async def connect(self, host: str, port: int) -> PlayerId:
        """主動連到 `host:port` 的節點（例如 discovery 被擋時手動輸入 IP）。

        Returns:
            對方的 peer id。已經連線過的話直接回傳既有的 id。

        Raises:
            RuntimeError: 尚未 `start()`。
            OSError / TimeoutError: 連不上。
            HandshakeError: handshake 失敗。
        """
        if self._server is None:
            raise RuntimeError("ConnectionPool is not running")
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=CONNECT_TIMEOUT
        )
        return await self._setup(reader, writer, outbound=True)

    # ------------------------------------------------------------ send
    def send(self, peer_id: PlayerId, data: bytes) -> None:
        """把 bytes 送給**單一**指定的 peer（單播）。

        Raises:
            TypeError: `data` 不是 bytes-like。
            PeerNotConnectedError: 該 peer 沒有連線。
        """
        _check_bytes(data)
        conn = self._conns.get(peer_id)
        if conn is None:
            raise PeerNotConnectedError(peer_id)
        self._write(conn, data)

    def send_many(self, peer_ids: Iterable[PlayerId], data: bytes) -> None:
        """把 bytes 送給多個指定的 peer。

        會先檢查全部 peer 都在線才開始送，避免只送出一部分。

        Raises:
            TypeError: `peer_ids` 是字串，或 `data` 不是 bytes-like。
            ValueError: `peer_ids` 為空（避免誤當成「全部」）。
            PeerNotConnectedError: 任一 peer 沒有連線。
        """
        if isinstance(peer_ids, str):
            raise TypeError("peer_ids must be an iterable of ids, not a str")
        _check_bytes(data)
        targets = list(dict.fromkeys(peer_ids))
        if not targets:
            raise ValueError("peer_ids must not be empty; use broadcast() to send to everyone")
        missing = [p for p in targets if p not in self._conns]
        if missing:
            raise PeerNotConnectedError(", ".join(missing))
        for pid in targets:
            self._write(self._conns[pid], data)

    def broadcast(self, data: bytes) -> None:
        """把 bytes 送給**所有**已連線的 peer（不含自己）。

        **機密資訊不可使用**，見 docs/decisions/0005-secret-information.md。

        Raises:
            TypeError: `data` 不是 bytes-like。
        """
        _check_bytes(data)
        for conn in list(self._conns.values()):
            self._write(conn, data)

    async def drain(self, peer_id: PlayerId | None = None) -> None:
        """等待寫入緩衝消化到低水位以下。

        `send` / `broadcast` 只是把資料放進緩衝區就返回。連續送大量資料（例如畫作）時，
        可以在送完後 `await pool.drain()`，避免緩衝區無限制成長。

        Args:
            peer_id: 只等這個 peer；`None` 表示等所有已連線的 peer。

        Raises:
            PeerNotConnectedError: 指定的 peer 沒有連線。

        等待中連線斷掉不會丟例外（斷線會另外觸發 `peer_left`）。
        """
        if peer_id is None:
            conns = list(self._conns.values())
        else:
            conn = self._conns.get(peer_id)
            if conn is None:
                raise PeerNotConnectedError(peer_id)
            conns = [conn]
        results = await asyncio.gather(
            *(c.writer.drain() for c in conns if not c.writer.is_closing()),
            return_exceptions=True,
        )
        for result in results:
            # 連線中斷（OSError / ConnectionError）由 read loop 處理，這裡忽略
            if isinstance(result, BaseException) and not isinstance(result, OSError):
                raise result

    # ------------------------------------------------------------ internals
    def _write(self, conn: _Connection, data: bytes) -> None:
        if conn.writer.is_closing():
            logger.warning("drop %d bytes to %s: connection closing", len(data), conn.peer_id)
            return
        view = memoryview(data).cast("B")
        for start in range(0, len(view), MAX_FRAME_SIZE):
            chunk = view[start : start + MAX_FRAME_SIZE]
            conn.writer.write(encode_frame_header(FRAME_DATA, len(chunk)))
            conn.writer.write(chunk)
        self._check_buffer(conn)

    def _check_buffer(self, conn: _Connection) -> None:
        pending = conn.writer.transport.get_write_buffer_size()
        if pending > self._max_write_buffer:
            # 對方太久沒讀（當機或卡住），斷線保護記憶體；read loop 會觸發 peer_left
            logger.warning(
                "peer %s write buffer %d > %d bytes, disconnecting",
                conn.peer_id,
                pending,
                self._max_write_buffer,
            )
            conn.writer.transport.abort()

    def _on_discovered(self, ann: Announcement, host: str) -> None:
        # 只有 id 較小的一方主動連線，避免雙方同時連造成重複連線
        if self._server is None or ann.peer_id in self._conns or self._peer_id > ann.peer_id:
            return
        # 持續看到一小段時間仍沒連上才撥號：對方可能正在手動 connect() 過來
        now = asyncio.get_running_loop().time()
        first, last = self._sightings.get(ann.peer_id, (now, now))
        if now - last > 3 * self._dial_delay:
            first = now  # 很久沒看到，重新計算
        self._sightings[ann.peer_id] = (first, now)
        if now - first < self._dial_delay:
            return
        addr = (host, ann.tcp_port)
        if addr in self._dialing:
            return
        self._dialing.add(addr)
        self._spawn(self._dial_discovered(addr))

    async def _dial_discovered(self, addr: tuple[str, int]) -> None:
        try:
            await self.connect(*addr)
        except (OSError, TimeoutError, HandshakeError) as exc:
            logger.info("dial %s:%d failed: %s", *addr, exc)
        finally:
            self._dialing.discard(addr)

    def _spawn(self, coro: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(coro)
        self._background.add(task)
        task.add_done_callback(self._background.discard)

    async def _on_inbound(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            await self._setup(reader, writer, outbound=False)
        except (OSError, TimeoutError, HandshakeError) as exc:
            logger.info("inbound connection rejected: %s", exc)

    async def _setup(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, *, outbound: bool
    ) -> PlayerId:
        try:
            writer.write(encode_hello(Hello(self._peer_id, self._room, self._listen_port)))
            hello = await asyncio.wait_for(_read_hello(reader), timeout=HANDSHAKE_TIMEOUT)
            if hello.peer_id == self._peer_id:
                raise HandshakeError("connected to self")
            if hello.room != self._room:
                raise HandshakeError(f"room mismatch: {hello.room!r} != {self._room!r}")
        except BaseException:
            writer.close()
            raise
        return self._register(_Connection(hello.peer_id, reader, writer, outbound))

    def _register(self, conn: _Connection) -> PlayerId:
        pid = conn.peer_id
        if self._server is None:
            conn.writer.close()
            raise HandshakeError("pool stopped during handshake")
        existing = self._conns.get(pid)
        if existing is not None:
            # 重複連線：雙方都保留「由 id 較小一方發起」的那條，結果一致
            dialer_new = self._peer_id if conn.outbound else pid
            if dialer_new != min(self._peer_id, pid):
                self._retire(conn)
                return pid
            logger.debug("replace duplicate connection to %s", pid)
            self._conns[pid] = conn
            self._retire(existing)
            self._start_tasks(conn)
            return pid
        self._sightings.pop(pid, None)
        self._conns[pid] = conn
        self._start_tasks(conn)
        logger.info("peer joined: %s (%s)", pid, "outbound" if conn.outbound else "inbound")
        self._emit(self._joined_handlers, pid)
        return pid

    def _start_tasks(self, conn: _Connection) -> None:
        pid = conn.peer_id
        conn.last_rx = asyncio.get_running_loop().time()
        conn.task = asyncio.create_task(self._read_loop(conn), name=f"p2p-read-{pid}")
        conn.heartbeat = asyncio.create_task(self._heartbeat_loop(conn), name=f"p2p-hb-{pid}")

    def _retire(self, conn: _Connection) -> None:
        """淘汰一條重複連線，但不丟資料。

        對方可能在知道有重複連線之前，已經在這條上送了資料（例如加入房間的 JOIN_ROOM）。
        所以不直接關閉：先半關閉（write_eof，告訴對方「我不會再送」），繼續把對方已送出的
        資料讀完交給上層，讀到 EOF 再關；最多等 `RETIRED_DRAIN_TIMEOUT` 秒。
        被淘汰的連線不會觸發 `peer_left`。
        """
        conn.retired = True
        if conn.heartbeat is not None:
            conn.heartbeat.cancel()
        if conn.task is None:
            conn.task = asyncio.create_task(self._read_loop(conn), name=f"p2p-drain-{conn.peer_id}")
        self._background.add(conn.task)
        conn.task.add_done_callback(self._background.discard)
        try:
            if conn.writer.can_write_eof():
                conn.writer.write_eof()
            else:
                conn.writer.close()
        except OSError:
            conn.writer.close()
        asyncio.get_running_loop().call_later(RETIRED_DRAIN_TIMEOUT, conn.writer.transport.abort)

    async def _heartbeat_loop(self, conn: _Connection) -> None:
        """定期送 PING，並在太久沒收到任何資料時中斷連線（read loop 會觸發 peer_left）。"""
        loop = asyncio.get_running_loop()
        while not conn.writer.is_closing() and not conn.retired:
            idle = loop.time() - conn.last_rx
            if idle > self._heartbeat_timeout:
                logger.warning("peer %s silent for %.1fs, disconnecting", conn.peer_id, idle)
                conn.writer.transport.abort()
                return
            conn.writer.write(_PING_FRAME)
            self._check_buffer(conn)
            await asyncio.sleep(min(self._heartbeat_interval, self._heartbeat_timeout - idle))

    async def _read_loop(self, conn: _Connection) -> None:
        loop = asyncio.get_running_loop()
        try:
            while True:
                frame_type, length = parse_frame_header(
                    await conn.reader.readexactly(FRAME_HEADER_SIZE)
                )
                payload = await conn.reader.readexactly(length) if length else b""
                conn.last_rx = loop.time()
                if frame_type != FRAME_DATA or not payload:
                    continue
                for handler in list(self._data_handlers):
                    try:
                        handler(conn.peer_id, payload)
                    except Exception:
                        logger.exception("data handler failed for peer %s", conn.peer_id)
        except asyncio.IncompleteReadError:
            logger.info("connection to %s closed", conn.peer_id)
        except (OSError, MessageError) as exc:
            logger.info("connection to %s lost: %s", conn.peer_id, exc)
        finally:
            if conn.heartbeat is not None and conn.heartbeat is not asyncio.current_task():
                conn.heartbeat.cancel()
            conn.writer.close()
            # 只有仍是目前那條連線時才算離開（被重複連線取代的不算）
            if self._conns.get(conn.peer_id) is conn:
                del self._conns[conn.peer_id]
                self._sightings.pop(conn.peer_id, None)
                logger.info("peer left: %s", conn.peer_id)
                self._emit(self._left_handlers, conn.peer_id)

    def _emit(self, handlers: list[PeerHandler], peer_id: PlayerId) -> None:
        for handler in list(handlers):
            try:
                handler(peer_id)
            except Exception:
                logger.exception("peer handler failed for %s", peer_id)


async def _read_hello(reader: asyncio.StreamReader) -> Hello:
    try:
        header = await reader.readexactly(HANDSHAKE_HEADER_SIZE)
        length = parse_hello_header(header)
        return decode_hello(await reader.readexactly(length))
    except asyncio.IncompleteReadError as exc:
        raise HandshakeError("connection closed during handshake") from exc
    except MessageError as exc:
        raise HandshakeError(str(exc)) from exc


def _check_bytes(data: object) -> None:
    if not isinstance(data, bytes | bytearray | memoryview):
        raise TypeError(f"data must be bytes-like, got {type(data).__name__}")
