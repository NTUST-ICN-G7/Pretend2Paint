"""房間清單：RoomAd 公告、RoomBrowser、query 與加入流程（全部在 localhost）。"""

import asyncio
import socket
from collections.abc import Callable

import pytest

from pretend2paint.p2p import ConnectionPool, RoomBrowser, RoomInfo, local_ip_addresses
from pretend2paint.p2p.messages import (
    Announcement,
    MessageError,
    RoomAd,
    decode_announcement,
    encode_announcement,
    encode_query,
    is_query,
)

LOCALHOST = "127.0.0.1"
FAST = {"discovery_interval": 0.05}


def free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind((LOCALHOST, 0))
        return s.getsockname()[1]


async def wait_until(cond: Callable[[], bool], timeout: float = 3.0) -> None:
    async with asyncio.timeout(timeout):
        while not cond():
            await asyncio.sleep(0.01)


def host_pool(name: str, peer_id: str, browser_port: int, **kwargs: object) -> ConnectionPool:
    """開房者：把公告單播給 browser 的 port（模擬廣播）。"""
    return ConnectionPool.host_room(
        name,
        peer_id=peer_id,
        host=LOCALHOST,
        discovery_port=free_udp_port(),
        discovery_targets=[(LOCALHOST, browser_port)],
        **FAST,
        **kwargs,  # type: ignore[arg-type]
    )


# ---------------------------------------------------------------- messages
def test_announcement_with_room_ad_roundtrip() -> None:
    ann = Announcement("h", "h", 5000, RoomAd("小明的房間", open=False, players=3))
    assert decode_announcement(encode_announcement(ann)) == ann


def test_announcement_room_ad_requires_room_equal_peer_id() -> None:
    data = encode_announcement(Announcement("h", "h", 5000, RoomAd("r"))).replace(
        b'"room":"h"', b'"room":"other"'
    )
    with pytest.raises(MessageError):
        decode_announcement(data)


@pytest.mark.parametrize(
    "ad",
    [RoomAd(""), RoomAd("x" * 33), RoomAd("r", open=1), RoomAd("r", players=-1)],  # type: ignore[arg-type]
)
def test_invalid_room_ad(ad: RoomAd) -> None:
    with pytest.raises(MessageError):
        encode_announcement(Announcement("h", "h", 5000, ad))


def test_query_message() -> None:
    assert is_query(encode_query())
    assert not is_query(encode_announcement(Announcement("h", "h", 5000)))
    assert not is_query(b"garbage")


# ---------------------------------------------------------------- pool
def test_host_room_and_set_room_info_rules() -> None:
    pool = ConnectionPool.host_room("房間", discovery=False)
    assert pool.room == pool.peer_id and pool.is_room_owner
    assert pool.room_info == RoomAd("房間")
    with pytest.raises(ValueError):
        ConnectionPool.host_room("房間", room="x", discovery=False)
    with pytest.raises(ValueError):
        ConnectionPool.host_room("", discovery=False)

    member = ConnectionPool("p1", room=pool.room, discovery=False)
    assert not member.is_room_owner
    with pytest.raises(ValueError):
        member.set_room_info("偷開房")


def test_local_ip_addresses_has_no_loopback() -> None:
    assert all(not ip.startswith("127.") for ip in local_ip_addresses())


# ---------------------------------------------------------------- browser
def test_browser_lists_updates_and_expires_rooms() -> None:
    async def scenario() -> None:
        port = free_udp_port()
        browser = RoomBrowser(discovery_port=port, ttl=0.4)
        changes: list[list[RoomInfo]] = []
        browser.add_rooms_changed_handler(changes.append)
        host = host_pool("Alice", "host-a", port)
        await browser.start()
        await host.start()
        # 房間成員的公告不應出現在清單
        member = ConnectionPool(
            "member",
            room="host-a",
            host=LOCALHOST,
            discovery_port=free_udp_port(),
            discovery_targets=[(LOCALHOST, port)],
            **FAST,  # type: ignore[arg-type]
        )
        await member.start()
        try:
            await wait_until(lambda: len(browser.rooms) == 1)
            room = browser.rooms[0]
            assert room == RoomInfo("host-a", "Alice", True, 0, LOCALHOST, host.listen_port)

            host.set_room_info("Alice", open=False, players=3)
            await wait_until(lambda: browser.rooms[0].players == 3)
            assert not browser.rooms[0].open
            await asyncio.sleep(0.2)
            assert len(browser.rooms) == 1

            await host.stop()
            await wait_until(lambda: browser.rooms == [])
            assert changes[-1] == []
        finally:
            await member.stop()
            await host.stop()
            await browser.stop()

    asyncio.run(scenario())


def test_query_host_by_ip() -> None:
    """手動輸入 IP：開房者的公告送不到 browser（模擬擋廣播），但 query 可以拿到房間。"""

    async def scenario() -> None:
        browser = RoomBrowser(discovery_port=free_udp_port())
        host = host_pool("Bob", "host-b", free_udp_port())  # 公告送到沒人聽的 port
        member = ConnectionPool(
            "member", room="host-b", host=LOCALHOST, discovery_port=free_udp_port(), **FAST
        )
        await browser.start()
        await host.start()
        await member.start()
        try:
            info = await browser.query(LOCALHOST, port=host.discovery_port)
            assert info.room_id == "host-b" and info.name == "Bob"
            assert info.port == host.listen_port
            assert ConnectionPool("x", discovery=False).discovery_port is None
            assert browser.rooms == [info]
            # 不是開房者不會回覆
            with pytest.raises(TimeoutError):
                await browser.query(
                    LOCALHOST,
                    port=member.discovery_port,
                    timeout=0.3,
                )
        finally:
            await member.stop()
            await host.stop()
            await browser.stop()

    asyncio.run(scenario())


def test_join_flow_from_browser() -> None:
    """大廳找到房間 → 用 room_id 建 pool → 直接連房主；room_id 就是 server_id。"""

    async def scenario() -> None:
        port = free_udp_port()
        browser = RoomBrowser(discovery_port=port)
        host = host_pool("Carol", "host-c", port)
        await browser.start()
        await host.start()
        joiner: ConnectionPool | None = None
        try:
            await wait_until(lambda: len(browser.rooms) == 1)
            info = browser.rooms[0]
            await browser.stop()
            joiner = ConnectionPool("p1", room=info.room_id, host=LOCALHOST, discovery=False)
            await joiner.start()
            server_id = await joiner.connect(info.host, info.port)
            assert server_id == info.room_id == host.peer_id
            await wait_until(lambda: host.peers == {"p1"})
        finally:
            if joiner is not None:
                await joiner.stop()
            await host.stop()
            await browser.stop()

    asyncio.run(scenario())


def test_browser_lifecycle_errors() -> None:
    async def scenario() -> None:
        browser = RoomBrowser(discovery_port=free_udp_port())
        with pytest.raises(RuntimeError):
            await browser.query(LOCALHOST)
        await browser.start()
        try:
            assert browser.is_running
            with pytest.raises(RuntimeError):
                await browser.start()
        finally:
            await browser.stop()
            await browser.stop()
        assert not browser.is_running

    asyncio.run(scenario())
