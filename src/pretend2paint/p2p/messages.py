"""p2p 自己的控制訊息：TCP handshake、連線 frame、UDP discovery announcement 與房間詢問。

這些只在 p2p 內部使用，與 streaming 的封包格式（docs/protocol.md）無關。
Handshake 完成後，TCP 連線上傳的是 p2p frame：`1-byte type + 4-byte length + payload`。
`DATA` frame 的 payload 是上層送下來的 raw bytes，`PING` frame 是心跳（payload 為空）。
"""

import json
import struct
from dataclasses import dataclass

from pretend2paint.common.types import PlayerId

from .config import (
    APP_ID,
    DISCOVERY_MAX_SIZE,
    HANDSHAKE_MAGIC,
    HANDSHAKE_MAX_SIZE,
    MAX_FRAME_SIZE,
    PROTOCOL_VERSION,
    ROOM_NAME_MAX_LEN,
)

_LENGTH = struct.Struct("!H")
HANDSHAKE_HEADER_SIZE = len(HANDSHAKE_MAGIC) + _LENGTH.size

_FRAME = struct.Struct("!BI")
FRAME_HEADER_SIZE = _FRAME.size

FRAME_DATA = 0x01
"""Frame 類型：上層資料。"""
FRAME_PING = 0x02
"""Frame 類型：心跳。"""

_FRAME_TYPES = frozenset({FRAME_DATA, FRAME_PING})


class MessageError(ValueError):
    """控制訊息格式錯誤（magic、版本、JSON、欄位不符）。"""


@dataclass(frozen=True, slots=True)
class Hello:
    """TCP 連線建立後雙方互送的 handshake。"""

    peer_id: PlayerId
    room: str
    listen_port: int


@dataclass(frozen=True, slots=True)
class RoomAd:
    """開房者在 discovery 公告裡附帶的房間資訊（全部是公開資訊）。"""

    name: str
    open: bool = True
    players: int = 0


@dataclass(frozen=True, slots=True)
class Announcement:
    """UDP discovery 廣播的內容。`room_ad` 只有開房者會帶。"""

    peer_id: PlayerId
    room: str
    tcp_port: int
    room_ad: RoomAd | None = None


def _dump(kind: str, peer_id: PlayerId, room: str, port: int, **extra: object) -> bytes:
    body = {
        "app": APP_ID,
        "v": PROTOCOL_VERSION,
        "kind": kind,
        "peer_id": peer_id,
        "room": room,
        "port": port,
        **extra,
    }
    return json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()


def _load_body(kind: str, data: bytes) -> dict:
    try:
        body = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MessageError(f"invalid JSON: {exc}") from exc
    if not isinstance(body, dict):
        raise MessageError("body must be a JSON object")
    if body.get("app") != APP_ID or body.get("kind") != kind:
        raise MessageError("not a pretend2paint message of the expected kind")
    if body.get("v") != PROTOCOL_VERSION:
        raise MessageError(f"unsupported protocol version: {body.get('v')!r}")
    return body


def _load(kind: str, data: bytes) -> tuple[PlayerId, str, int]:
    return _fields(_load_body(kind, data))


def _fields(body: dict) -> tuple[PlayerId, str, int]:
    peer_id, room, port = body.get("peer_id"), body.get("room"), body.get("port")
    if not isinstance(peer_id, str) or not peer_id:
        raise MessageError("peer_id must be a non-empty string")
    if not isinstance(room, str):
        raise MessageError("room must be a string")
    if not isinstance(port, int) or isinstance(port, bool) or not 0 <= port <= 65535:
        raise MessageError("port must be an integer in 0..65535")
    return peer_id, room, port


def encode_hello(hello: Hello) -> bytes:
    """把 handshake 編成 `magic + 2-byte length + JSON`。"""
    body = _dump("hello", hello.peer_id, hello.room, hello.listen_port)
    if len(body) > HANDSHAKE_MAX_SIZE:
        raise MessageError("handshake too large")
    return HANDSHAKE_MAGIC + _LENGTH.pack(len(body)) + body


def parse_hello_header(header: bytes) -> int:
    """驗證 handshake header，回傳後面 JSON 的長度。"""
    if len(header) != HANDSHAKE_HEADER_SIZE or not header.startswith(HANDSHAKE_MAGIC):
        raise MessageError("bad handshake magic")
    (length,) = _LENGTH.unpack(header[len(HANDSHAKE_MAGIC) :])
    if length > HANDSHAKE_MAX_SIZE:
        raise MessageError("handshake too large")
    return length


def decode_hello(body: bytes) -> Hello:
    """解析 handshake 的 JSON 部分。"""
    peer_id, room, port = _load("hello", body)
    return Hello(peer_id=peer_id, room=room, listen_port=port)


def encode_frame_header(frame_type: int, length: int) -> bytes:
    """編出 frame header；`length` 是後面 payload 的長度。"""
    if frame_type not in _FRAME_TYPES:
        raise MessageError(f"unknown frame type: {frame_type!r}")
    if not 0 <= length <= MAX_FRAME_SIZE:
        raise MessageError(f"frame too large: {length}")
    return _FRAME.pack(frame_type, length)


def parse_frame_header(header: bytes) -> tuple[int, int]:
    """解析 frame header，回傳 `(frame_type, length)`；格式不符時丟 `MessageError`。"""
    if len(header) != FRAME_HEADER_SIZE:
        raise MessageError("bad frame header size")
    frame_type, length = _FRAME.unpack(header)
    if frame_type not in _FRAME_TYPES:
        raise MessageError(f"unknown frame type: 0x{frame_type:02x}")
    if length > MAX_FRAME_SIZE:
        raise MessageError(f"frame too large: {length}")
    if frame_type == FRAME_PING and length != 0:
        raise MessageError("ping frame must be empty")
    return frame_type, length


def validate_room_ad(ad: RoomAd) -> None:
    """檢查房間資訊；不合法時丟 `MessageError`。"""
    if not isinstance(ad.name, str) or not 1 <= len(ad.name) <= ROOM_NAME_MAX_LEN:
        raise MessageError(f"room name must be 1..{ROOM_NAME_MAX_LEN} characters")
    if not isinstance(ad.open, bool):
        raise MessageError("room open must be a bool")
    if not isinstance(ad.players, int) or isinstance(ad.players, bool) or ad.players < 0:
        raise MessageError("room players must be a non-negative integer")


def encode_announcement(ann: Announcement) -> bytes:
    """把 discovery announcement 編成 JSON datagram。"""
    extra: dict[str, object] = {}
    if ann.room_ad is not None:
        validate_room_ad(ann.room_ad)
        extra["host"] = {
            "name": ann.room_ad.name,
            "open": ann.room_ad.open,
            "players": ann.room_ad.players,
        }
    data = _dump("announce", ann.peer_id, ann.room, ann.tcp_port, **extra)
    if len(data) > DISCOVERY_MAX_SIZE:
        raise MessageError("announcement too large")
    return data


def decode_announcement(data: bytes) -> Announcement:
    """解析 discovery datagram；格式不符時丟 `MessageError`。"""
    if len(data) > DISCOVERY_MAX_SIZE:
        raise MessageError("announcement too large")
    body = _load_body("announce", data)
    peer_id, room, port = _fields(body)
    if port == 0:
        raise MessageError("announced tcp port must not be 0")
    room_ad = None
    host = body.get("host")
    if host is not None:
        if not isinstance(host, dict):
            raise MessageError("host must be an object")
        room_ad = RoomAd(name=host.get("name"), open=host.get("open"), players=host.get("players"))  # type: ignore[arg-type]
        validate_room_ad(room_ad)
        if room != peer_id:
            raise MessageError("room owner must announce room == peer_id")
    return Announcement(peer_id=peer_id, room=room, tcp_port=port, room_ad=room_ad)


def encode_query() -> bytes:
    """房間詢問：手動輸入開房者 IP 時，對它的 discovery port 送這個 datagram。"""
    body = {"app": APP_ID, "v": PROTOCOL_VERSION, "kind": "query"}
    return json.dumps(body, separators=(",", ":")).encode()


def is_query(data: bytes) -> bool:
    """判斷 datagram 是不是合法的房間詢問。"""
    if len(data) > DISCOVERY_MAX_SIZE:
        return False
    try:
        _load_body("query", data)
    except MessageError:
        return False
    return True
