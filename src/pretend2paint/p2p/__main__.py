"""P2P 實機測試工具：`uv run python -m pretend2paint.p2p`。

在多台電腦上各開一個，確認 UDP discovery、單播、廣播與大量傳輸在真實網路上可以用。
這只是測試用的小聊天程式，不是遊戲本體；訊息以換行分隔，與 streaming 的封包格式無關。

模式：
    （預設）               加入固定的 room（--room），所有節點互連
    --create <房間名稱>     開房，其他人在 --rooms 看得到
    --rooms                列出區網上的房間後離開
    --join <room_id 開頭或 IP> 加入房間（IP 會直接詢問那台的開房者）

指令：
    <文字>                 廣播給所有 peer
    /to <peer_id> <文字>   只送給一個 peer（可以只打 id 開頭幾個字）
    /connect <host> <port> 手動連線（discovery 被擋時用）
    /peers                 列出已連線的 peer
    /big <MiB>             對所有 peer 送一筆大資料並量測速度
    /quit                  離開
"""

import argparse
import asyncio
import contextlib
import logging
import sys
import threading
import time

from pretend2paint.common.types import PlayerId

from . import ConnectionPool, P2PError, RoomBrowser, RoomInfo, local_ip_addresses
from .config import DEFAULT_DISCOVERY_PORT, DEFAULT_ROOM, ROOM_TTL

_PREVIEW = 80


def _out(text: str) -> None:
    sys.stdout.write(text + "\n")
    sys.stdout.flush()


def _format_room(room: RoomInfo) -> str:
    state = "可加入" if room.open else "遊戲中"
    return f"{room.room_id[:8]}  {room.name}  ({room.players} 人, {state})  {room.host}:{room.port}"


async def _list_rooms(discovery_port: int, wait: float = ROOM_TTL) -> list[RoomInfo]:
    browser = RoomBrowser(discovery_port=discovery_port)
    await browser.start()
    try:
        await asyncio.sleep(wait)
        return browser.rooms
    finally:
        await browser.stop()


async def _find_room(target: str, discovery_port: int) -> RoomInfo | None:
    """用 room_id 開頭或 IP 找房間。"""
    browser = RoomBrowser(discovery_port=discovery_port)
    await browser.start()
    try:
        if target.replace(".", "").isdigit():
            try:
                return await browser.query(target)
            except TimeoutError:
                _out(f"! {target} 沒有回覆（不是開房者，或被防火牆擋住）")
                return None
        await asyncio.sleep(ROOM_TTL)
        matches = [r for r in browser.rooms if r.room_id.startswith(target)]
        if len(matches) != 1:
            _out(f"! room '{target}' {'not found' if not matches else 'is ambiguous'}")
            return None
        return matches[0]
    finally:
        await browser.stop()


class _LineChat:
    """把每個 peer 的 bytes 串流切成一行一行的訊息。"""

    def __init__(self, pool: ConnectionPool) -> None:
        self._pool = pool
        self._buffers: dict[PlayerId, bytearray] = {}

    def on_data(self, peer_id: PlayerId, data: bytes) -> None:
        buf = self._buffers.setdefault(peer_id, bytearray())
        buf.extend(data)
        while (idx := buf.find(b"\n")) >= 0:
            line = bytes(buf[:idx])
            del buf[: idx + 1]
            if len(line) > _PREVIEW:
                _out(f"[{peer_id[:8]}] <{len(line):,} bytes>")
            else:
                _out(f"[{peer_id[:8]}] {line.decode(errors='replace')}")

    def on_joined(self, peer_id: PlayerId) -> None:
        _out(f"* joined: {peer_id}  (peers: {len(self._pool.peers)})")

    def on_left(self, peer_id: PlayerId) -> None:
        self._buffers.pop(peer_id, None)
        _out(f"* left:   {peer_id}  (peers: {len(self._pool.peers)})")


def _resolve(pool: ConnectionPool, prefix: str) -> PlayerId | None:
    matches = [p for p in pool.peers if p.startswith(prefix)]
    if len(matches) == 1:
        return matches[0]
    _out(f"! peer '{prefix}' {'not found' if not matches else 'is ambiguous'}")
    return None


async def _handle(pool: ConnectionPool, line: str) -> bool:
    """處理一行輸入；回傳 False 表示要離開。"""
    cmd, _, rest = line.partition(" ")
    try:
        match cmd:
            case "/quit":
                return False
            case "/peers":
                _out(f"peers ({len(pool.peers)}): " + ", ".join(sorted(pool.peers)))
            case "/connect":
                host, port = rest.split()
                _out(f"* connected: {await pool.connect(host, int(port))}")
            case "/to":
                prefix, _, text = rest.partition(" ")
                if (pid := _resolve(pool, prefix)) is not None:
                    pool.send(pid, text.encode() + b"\n")
            case "/big":
                size = int(float(rest or "1") * 1024 * 1024)
                if not pool.peers:
                    _out("! no peers")
                    return True
                start = time.perf_counter()
                pool.broadcast(b"x" * size + b"\n")
                await pool.drain()
                secs = time.perf_counter() - start
                _out(f"* sent {size:,} bytes to {len(pool.peers)} peer(s) in {secs:.2f}s")
            case _ if cmd.startswith("/"):
                _out("! unknown command (see module docstring)")
            case _:
                pool.broadcast(line.encode() + b"\n")
    except (ValueError, OSError, TimeoutError, P2PError) as exc:
        _out(f"! {type(exc).__name__}: {exc}")
    return True


def _start_stdin_thread(loop: asyncio.AbstractEventLoop, queue: asyncio.Queue[str | None]) -> None:
    """在另一條執行緒讀 stdin，再交給 event loop（Windows 也能用）。"""

    def reader() -> None:
        for line in sys.stdin:
            loop.call_soon_threadsafe(queue.put_nowait, line.rstrip("\r\n"))
        loop.call_soon_threadsafe(queue.put_nowait, None)

    threading.Thread(target=reader, name="stdin", daemon=True).start()


async def _run(args: argparse.Namespace) -> None:
    if args.rooms:
        rooms = await _list_rooms(args.discovery_port)
        _out(f"rooms ({len(rooms)}):")
        for room in rooms:
            _out("  " + _format_room(room))
        return
    common = {
        "port": args.port,
        "discovery": not args.no_discovery,
        "discovery_port": args.discovery_port,
    }
    joined: RoomInfo | None = None
    if args.create:
        pool = ConnectionPool.host_room(args.create, peer_id=args.id, **common)
        pool.set_room_info(args.create, players=1)  # 開房者自己也是玩家
    elif args.join:
        joined = await _find_room(args.join, args.discovery_port)
        if joined is None:
            return
        pool = ConnectionPool(args.id, room=joined.room_id, **common)
    else:
        pool = ConnectionPool(args.id, room=args.room, **common)
    chat = _LineChat(pool)
    pool.add_data_handler(chat.on_data)
    pool.add_peer_joined_handler(chat.on_joined)
    pool.add_peer_left_handler(chat.on_left)
    await pool.start()
    ips = ", ".join(local_ip_addresses()) or "?"
    _out(f"peer_id: {pool.peer_id}")
    _out(f"room:    {pool.room}" + (f"  （開房：{args.create}）" if args.create else ""))
    _out(f"listen:  TCP {pool.listen_port}  (IP: {ips})")
    _out(f"手動連線：/connect <IP> {pool.listen_port}    說明：/quit 離開")
    if joined is not None:
        await _handle(pool, f"/connect {joined.host} {joined.port}")
    for target in args.connect:
        await _handle(pool, f"/connect {target.replace(':', ' ')}")
    if args.create:

        def update_players(_peer_id: PlayerId) -> None:
            pool.set_room_info(args.create, players=len(pool.peers) + 1)

        pool.add_peer_joined_handler(update_players)
        pool.add_peer_left_handler(update_players)

    queue: asyncio.Queue[str | None] = asyncio.Queue()
    _start_stdin_thread(asyncio.get_running_loop(), queue)
    try:
        while (line := await queue.get()) is not None:
            if line and not await _handle(pool, line):
                break
    finally:
        await pool.stop()


def main(argv: list[str] | None = None) -> None:
    """命令列進入點。"""
    parser = argparse.ArgumentParser(
        prog="python -m pretend2paint.p2p", description="P2P 實機測試工具"
    )
    parser.add_argument("--id", help="自己的 peer id（預設自動產生）")
    parser.add_argument("--room", default=DEFAULT_ROOM, help="room 名稱（預設模式）")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--create", metavar="NAME", help="開房")
    mode.add_argument("--rooms", action="store_true", help="列出區網上的房間後離開")
    mode.add_argument("--join", metavar="ROOM_OR_IP", help="加入房間（room_id 開頭或開房者 IP）")
    parser.add_argument("--port", type=int, default=0, help="TCP port（預設由系統挑）")
    parser.add_argument("--discovery-port", type=int, default=DEFAULT_DISCOVERY_PORT)
    parser.add_argument("--no-discovery", action="store_true", help="關閉 UDP discovery")
    parser.add_argument(
        "--connect", action="append", default=[], metavar="HOST:PORT", help="啟動後手動連線"
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="顯示 debug log")
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run(args))


if __name__ == "__main__":
    main()
