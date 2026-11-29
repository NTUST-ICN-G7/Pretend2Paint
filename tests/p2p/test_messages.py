import json

import pytest

from pretend2paint.p2p.config import MAX_FRAME_SIZE, PROTOCOL_VERSION
from pretend2paint.p2p.messages import (
    FRAME_DATA,
    FRAME_HEADER_SIZE,
    FRAME_PING,
    HANDSHAKE_HEADER_SIZE,
    Announcement,
    Hello,
    MessageError,
    decode_announcement,
    decode_hello,
    encode_announcement,
    encode_frame_header,
    encode_hello,
    parse_frame_header,
    parse_hello_header,
)


def test_hello_roundtrip() -> None:
    raw = encode_hello(Hello("abc", "room1", 1234))
    length = parse_hello_header(raw[:HANDSHAKE_HEADER_SIZE])
    body = raw[HANDSHAKE_HEADER_SIZE:]
    assert length == len(body)
    assert decode_hello(body) == Hello("abc", "room1", 1234)


def test_hello_bad_magic() -> None:
    with pytest.raises(MessageError):
        parse_hello_header(b"XXXX\x00\x10")


def test_hello_too_large() -> None:
    with pytest.raises(MessageError):
        parse_hello_header(b"P2PH\xff\xff")


def test_announcement_roundtrip() -> None:
    ann = Announcement("abc", "default", 5000)
    assert decode_announcement(encode_announcement(ann)) == ann


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        b"[]",
        json.dumps({"app": "other", "v": 1, "kind": "announce"}).encode(),
        json.dumps(
            {"app": "pretend2paint", "v": 99, "kind": "announce", "peer_id": "a", "room": "r"}
        ).encode(),
        json.dumps(
            {
                "app": "pretend2paint",
                "v": PROTOCOL_VERSION,
                "kind": "announce",
                "peer_id": "a",
                "room": "r",
                "port": 0,
            }
        ).encode(),
        json.dumps(
            {
                "app": "pretend2paint",
                "v": PROTOCOL_VERSION,
                "kind": "hello",
                "peer_id": "a",
                "room": "r",
                "port": 1,
            }
        ).encode(),
        b"x" * 5000,
    ],
)
def test_announcement_rejects_invalid(data: bytes) -> None:
    with pytest.raises(MessageError):
        decode_announcement(data)


def test_frame_header_roundtrip() -> None:
    header = encode_frame_header(FRAME_DATA, 1234)
    assert len(header) == FRAME_HEADER_SIZE
    assert parse_frame_header(header) == (FRAME_DATA, 1234)
    assert parse_frame_header(encode_frame_header(FRAME_PING, 0)) == (FRAME_PING, 0)


@pytest.mark.parametrize(
    "header",
    [
        b"\x09\x00\x00\x00\x00",  # 未知類型
        bytes([FRAME_DATA]) + (MAX_FRAME_SIZE + 1).to_bytes(4, "big"),  # 太大
        bytes([FRAME_PING]) + (1).to_bytes(4, "big"),  # PING 不能帶 payload
        b"\x01\x00",  # 長度不對
    ],
)
def test_frame_header_rejects_invalid(header: bytes) -> None:
    with pytest.raises(MessageError):
        parse_frame_header(header)


def test_encode_frame_header_rejects_invalid() -> None:
    with pytest.raises(MessageError):
        encode_frame_header(0x7F, 0)
    with pytest.raises(MessageError):
        encode_frame_header(FRAME_DATA, MAX_FRAME_SIZE + 1)
