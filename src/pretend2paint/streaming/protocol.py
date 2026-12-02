"""封包格式：encode / decode。格式的唯一來源是 docs/protocol.md。"""

import json
import logging
import struct
import sys
from enum import IntEnum
from typing import Final

from pretend2paint.common.types import Phase, Role

logger = logging.getLogger(__name__)

HEADER_SIZE = 7  # 2 (Magic) + 1 (Type) + 4 (Length)
MAX_PAYLOAD_SIZE = 4 * 1024 * 1024
"""payload 長度上限（bytes）。超過的 header 一律視為壞資料。"""

STREAM_PROTOCOL_VERSION: Final = 1
"""遊戲協定版本（DESIGN.md 7.3：同版本才能組房）。

不是 p2p 的 ``PROTOCOL_VERSION``（那是 p2p 自己的訊息格式版本）。每次**不相容**地修改封包
就加 1；``JOIN_ROOM`` 與 ``ROOM_STATE`` 由 StreamManager 自動帶上，比對版本由 Core 負責。
"""


class PacketType(IntEnum):
    """封包類型。已發布的編號不可重新分配（見 docs/protocol.md）。

    是 ``IntEnum``，所以 log 與除錯時看得到名稱，也可以直接當整數比較或放進 header。

    ``DRAW_STROKE`` 與 ``SPY_SELECT_REF`` 已淘汰（core 不再使用，ADR 0008）：
    編號保留、不可重新分配，收發仍可用，但新程式不應再用。
    """

    DRAW_STROKE = 0x01
    SPY_SELECT_REF = 0x02
    ROUND_STATE_SYNC = 0x03
    CANVAS_SNAPSHOT = 0x04
    DEAL_WORD = 0x05
    SPY_REFERENCE = 0x06
    VOTE = 0x07
    SPY_GUESS = 0x08
    ROUND_RESULT = 0x09
    JOIN_ROOM = 0x0A
    ROOM_STATE = 0x0B
    UPDATE_CONFIG = 0x0C
    START_GAME = 0x0D
    NEXT_ROUND = 0x0E
    REVIEW_ITEM = 0x0F
    REVIEW_FLAG = 0x10
    GALLERY = 0x11
    VOTE_RESULT = 0x12
    SPY_GALLERY = 0x13
    GAME_OVER = 0x14
    ACTION_RESULT = 0x15


PACKET_TYPES = frozenset(PacketType)
"""所有已定義的封包類型。"""


def packet_name(packet_type: int) -> str:
    """給 log 用：已知類型回傳名稱，未知類型回傳十六進位。"""
    try:
        return PacketType(packet_type).name
    except ValueError:
        return f"0x{packet_type:02x}"


BROADCAST_TYPES = frozenset(
    {
        PacketType.ROUND_STATE_SYNC,
        PacketType.ROUND_RESULT,
        PacketType.ROOM_STATE,
        PacketType.VOTE_RESULT,
        PacketType.GAME_OVER,
    }
)
"""唯一允許廣播的類型。其餘一律單播（ADR 0005：機密資訊不可廣播）。"""

GAME_ID_FIELDS = ("match_id", "attempt_id")
"""遊戲中封包都要帶的場次與開局編號（DESIGN.md 第 7 節）；不符由 core 丟掉。"""

REQUIRED_FIELDS: dict[int, tuple[str, ...]] = {
    PacketType.DRAW_STROKE: (),  # 已淘汰
    PacketType.SPY_SELECT_REF: ("index",),  # 已淘汰
    PacketType.ROUND_STATE_SYNC: (),  # legacy state or full phase sync
    PacketType.CANVAS_SNAPSHOT: (*GAME_ID_FIELDS, "drawing"),
    PacketType.DEAL_WORD: (*GAME_ID_FIELDS, "role", "text"),
    PacketType.SPY_REFERENCE: (*GAME_ID_FIELDS, "drawing"),
    PacketType.VOTE: (*GAME_ID_FIELDS, "label"),
    PacketType.SPY_GUESS: (*GAME_ID_FIELDS, "text"),
    PacketType.ROUND_RESULT: ("scores",),
    PacketType.JOIN_ROOM: ("nickname",),
    PacketType.ROOM_STATE: ("owner", "accepting", "players", "settings"),
    PacketType.UPDATE_CONFIG: ("settings",),
    PacketType.START_GAME: (),
    PacketType.NEXT_ROUND: GAME_ID_FIELDS,
    PacketType.REVIEW_ITEM: (*GAME_ID_FIELDS, "label", "drawing", "index", "total", "flags_left"),
    PacketType.REVIEW_FLAG: (*GAME_ID_FIELDS, "label"),
    PacketType.GALLERY: (*GAME_ID_FIELDS, "items", "safe_label", "options"),
    PacketType.VOTE_RESULT: (*GAME_ID_FIELDS, "status"),
    PacketType.SPY_GALLERY: (*GAME_ID_FIELDS, "items"),
    PacketType.GAME_OVER: ("reason", "ranking"),
    PacketType.ACTION_RESULT: ("req", "action", "accepted", "reason", "attempt_id"),
}
"""各封包 payload 必備的欄位；收到缺欄位的封包會被丟棄，不會交給上層。"""

ROUND_RESULT_OUTCOMES = ("escaped", "caught", "tie", "void")
ROUND_RESULT_DETAILS = ("spy", "answer", "hint", "spy_guess", "guess_correct", "drawings")
ROUND_RESULT_PENALTIES = ("violations", "removed_players")
ROUND_RESULT_META = ("match_id", "attempt_id", "void_reason", "deltas", "completed_rounds")
ROUND_RESULT_VOID_REASONS = ("reference", "disconnect")

GAME_PACKET_TYPES = frozenset(
    {
        PacketType.CANVAS_SNAPSHOT,
        PacketType.DEAL_WORD,
        PacketType.SPY_REFERENCE,
        PacketType.VOTE,
        PacketType.SPY_GUESS,
        PacketType.NEXT_ROUND,
        PacketType.REVIEW_ITEM,
        PacketType.REVIEW_FLAG,
        PacketType.GALLERY,
        PacketType.VOTE_RESULT,
        PacketType.SPY_GALLERY,
        PacketType.GAME_OVER,
    }
)
"""由 ``_game_packet_error`` 檢查的類型（含 GAME_OVER，它沒有場次編號）。"""

REQ_TYPES = frozenset(
    {
        PacketType.JOIN_ROOM,
        PacketType.UPDATE_CONFIG,
        PacketType.START_GAME,
        PacketType.NEXT_ROUND,
        PacketType.CANVAS_SNAPSHOT,
        PacketType.REVIEW_FLAG,
        PacketType.VOTE,
        PacketType.SPY_GUESS,
    }
)
"""玩家 → 伺服器的操作封包：可以帶選填的操作編號 ``req``（DESIGN.md 7.3，提案）。"""

LOBBY_OPTIONAL_FIELDS: dict[int, dict[str, type]] = {
    PacketType.JOIN_ROOM: {"protocol_version": int, "req": int},
    PacketType.ROOM_STATE: {"protocol_version": int},
    PacketType.UPDATE_CONFIG: {"req": int},
    PacketType.START_GAME: {"req": int},
}
"""大廳封包允許的選填欄位（其餘多出的欄位一律丟棄）。"""

VOTE_RESULT_STATUSES = ("spy_escaped", "spy_caught", "tie")
"""``VOTE_RESULT.status`` 的合法值（Core B，#37）；沒有有效票時也送 ``tie``。"""

GAME_OVER_REASONS = ("finished", "host_left", "not_enough_players")
"""``GAME_OVER.reason`` 的合法值（``core.flow.effects.GameOverReason``）。"""

ANONYMOUS_TYPES = frozenset(
    {
        PacketType.SPY_REFERENCE,
        PacketType.REVIEW_ITEM,
        PacketType.GALLERY,
        PacketType.SPY_GALLERY,
    }
)
"""畫作不可帶作者或角色的封包（ADR 0008 機密規則 B）：多出任何欄位一律丟棄。"""


def _typed_fields(record: object, fields: dict[str, type]) -> bool:
    """檢查 JSON 物件的必備欄位，整數欄位不接受布林值。"""
    return isinstance(record, dict) and all(type(record.get(k)) is t for k, t in fields.items())


def _is_number(value: object) -> bool:
    return type(value) in (int, float) and -sys.float_info.max <= value <= sys.float_info.max


def _settings_error(settings: object, *, announcement: bool) -> str | None:
    public_ints = {"rounds", "min_players", "max_players"} if announcement else {"rounds"}
    if not isinstance(settings, dict) or settings.keys() - public_ints - {"phase_seconds"}:
        return "invalid lobby settings"
    if any(type(settings[k]) is not int for k in settings.keys() & public_ints):
        return "lobby counts must be integers"
    timers = settings.get("phase_seconds", {})
    if not isinstance(timers, dict) or any(
        name not in Phase or not _is_number(seconds) for name, seconds in timers.items()
    ):
        return "invalid phase_seconds"
    return None


def _room_state_error(payload: dict) -> str | None:
    if not _typed_fields(payload, {"owner": str, "accepting": bool, "players": list}):
        return "invalid room state"
    player_fields = {"id": str, "nickname": str}
    for player in payload["players"]:
        if not _typed_fields(player, player_fields) or player.keys() != player_fields.keys():
            return "room roster entries require only id and nickname"
    return _settings_error(payload["settings"], announcement=True)


def _round_state_error(payload: dict) -> str | None:
    if payload.keys() == {"state"}:
        phase = payload["state"]
    else:
        fields = {
            "match_id": str,
            "attempt_id": int,
            "round_no": int,
            "total_rounds": int,
            "phase": str,
        }
        if (
            not _typed_fields(payload, fields)
            or "seconds_left" not in payload
            or payload.keys() - fields.keys() - {"state", "seconds_left"}
        ):
            return "incomplete or unknown round state fields"
        phase = payload["phase"]
        if payload.get("state", phase) != phase:
            return "conflicting round state fields"
        seconds = payload["seconds_left"]
        if seconds is not None and not _is_number(seconds):
            return "seconds_left must be a number or null"
    if not isinstance(phase, str) or phase not in Phase:
        return "unknown round phase"
    return None


def _is_drawing(value: object) -> bool:
    """只確認是 JSON 物件；畫作內容的格式由 core 的 drawing_codec 檢查。"""
    return isinstance(value, dict)


def _gallery_items_error(items: object) -> str | None:
    if not isinstance(items, list):
        return "items must be an array"
    for item in items:
        if (
            not isinstance(item, dict)
            or item.keys() != {"label", "drawing"}
            or type(item["label"]) is not str
            or not _is_drawing(item["drawing"])
        ):
            return "gallery items require only label and drawing"
    labels = [item["label"] for item in items]
    if len(set(labels)) != len(labels):
        return "gallery labels must be unique"
    return None


def _gallery_options_error(options: object, items: list) -> str | None:
    """``options`` = 收件者可以投的匿名編號（Core B，#37）：不重複的字串，且都在 ``items`` 裡。"""
    if (
        not isinstance(options, list)
        or any(type(label) is not str for label in options)
        or len(set(options)) != len(options)
    ):
        return "options must be an array of unique strings"
    if not set(options) <= {item["label"] for item in items}:
        return "options must be labels of gallery items"
    return None


def _action_result_error(payload: dict) -> str | None:
    """操作回執（DESIGN.md 7.3，Core B #49 Q-12 定案）：房主單播給原送出者。

    ``req`` 是每個可信 sender × 房間連線從 1 遞增的正整數（不能是 bool），由 Core 產生與去重：
    同一個 ``req`` 重送要回同一份回執、不重做副作用；比已接受的 ``req`` 舊的回覆不能覆蓋它——
    這些都是 Core 的語意，streaming 只驗證型別。``reason`` 的值是 Core 的 ``RejectReason.value``，
    streaming 只檢查是非空字串，因為 RejectReason 在 core，streaming 不能 import（分層規則）。
    大廳操作（如 ``JOIN_ROOM``）沒有場次，``attempt_id`` 固定為 ``None``。
    """
    if payload.keys() != set(REQUIRED_FIELDS[PacketType.ACTION_RESULT]):
        return "unknown action result fields"
    if type(payload["req"]) is not int or payload["req"] < 1:
        return "req must be a positive integer"
    action, accepted, reason = payload["action"], payload["accepted"], payload["reason"]
    if type(action) is not str or not action or type(accepted) is not bool:
        return "action must be a non-empty string and accepted a boolean"
    if accepted and reason is not None:
        return "reason must be null when accepted"
    if not accepted and (type(reason) is not str or not reason):
        return "reason must be a non-empty string when rejected"
    attempt_id = payload["attempt_id"]
    if attempt_id is not None and type(attempt_id) is not int:
        return "attempt_id must be an integer or null"
    return None


def _game_packet_error(packet_type: int, payload: dict) -> str | None:
    """檢查遊戲中封包：場次編號與各類型的欄位型別。"""
    has_ids = GAME_ID_FIELDS[0] in REQUIRED_FIELDS[packet_type]
    if has_ids and (type(payload["match_id"]) is not str or type(payload["attempt_id"]) is not int):
        return "match_id must be a string and attempt_id an integer"
    if packet_type in ANONYMOUS_TYPES and payload.keys() != set(REQUIRED_FIELDS[packet_type]):
        return "anonymous packet must not carry extra fields"

    match packet_type:
        case PacketType.CANVAS_SNAPSHOT | PacketType.SPY_REFERENCE:
            return None if _is_drawing(payload["drawing"]) else "drawing must be an object"
        case PacketType.DEAL_WORD:
            if not isinstance(payload["text"], str) or payload["role"] not in (
                Role.CIVILIAN,
                Role.SPY,
            ):
                return "invalid private deal"
        case PacketType.VOTE:
            if payload["label"] is not None and type(payload["label"]) is not str:
                return "label must be a string or null"
        case PacketType.SPY_GUESS:
            return None if type(payload["text"]) is str else "text must be a string"
        case PacketType.REVIEW_ITEM:
            counts = ("index", "total", "flags_left")
            if type(payload["label"]) is not str or not _is_drawing(payload["drawing"]):
                return "invalid review item"
            if any(type(payload[key]) is not int for key in counts):
                return "review counts must be integers"
        case PacketType.REVIEW_FLAG:
            return None if type(payload["label"]) is str else "label must be a string"
        case PacketType.GALLERY:
            if payload["safe_label"] is not None and type(payload["safe_label"]) is not str:
                return "safe_label must be a string or null"
            if error := _gallery_items_error(payload["items"]):
                return error
            return _gallery_options_error(payload["options"], payload["items"])
        case PacketType.SPY_GALLERY:
            return _gallery_items_error(payload["items"])
        case PacketType.VOTE_RESULT:
            if payload["status"] not in VOTE_RESULT_STATUSES:
                return "unknown vote result status"
        case PacketType.GAME_OVER:
            if payload["reason"] not in GAME_OVER_REASONS or not isinstance(
                payload["ranking"], list
            ):
                return "invalid game over"
    return None


def _round_result_meta_error(payload: dict, outcome: str) -> str | None:
    """結算的場次、作廢原因、本局加減分與已完成回合數（DESIGN.md 7.1）。"""
    if not all(key in payload for key in ROUND_RESULT_META):
        return "round result requires match_id, attempt_id, void_reason, deltas, completed_rounds"
    if not _typed_fields(payload, {"match_id": str, "attempt_id": int, "completed_rounds": int}):
        return "invalid round result ids"
    deltas = payload["deltas"]
    if not isinstance(deltas, dict) or any(
        type(k) is not str or type(v) is not int for k, v in deltas.items()
    ):
        return "deltas must map player ids to integers"
    reason = payload["void_reason"]
    if outcome == "void":
        return None if reason in ROUND_RESULT_VOID_REASONS else "unknown void_reason"
    return None if reason is None else "void_reason must be null unless outcome is void"


def _round_result_error(payload: dict) -> str | None:
    scores = payload["scores"]
    if not isinstance(scores, dict) or any(
        type(k) is not str or type(v) is not int for k, v in scores.items()
    ):
        return "scores must map player ids to integers"
    if "outcome" not in payload:
        if not _typed_fields(payload, {"spy": str, "answer": str}):
            return "legacy round result requires spy and answer"
        extended = ROUND_RESULT_DETAILS[2:] + ROUND_RESULT_PENALTIES + ROUND_RESULT_META
        if any(key in payload for key in extended):
            return "extended round result requires outcome"
        return None

    outcome = payload["outcome"]
    if outcome not in ROUND_RESULT_OUTCOMES:
        return "unknown round result outcome"
    if not all(isinstance(payload.get(key), list) for key in ROUND_RESULT_PENALTIES):
        return "round result requires violations and removed_players arrays"
    if not all(isinstance(pid, str) for pid in payload["removed_players"]):
        return "removed_players must contain player ids"
    violation_fields = {"player_id": str, "name": str, "strikes": int, "penalty": int}
    if not all(
        _typed_fields(item, violation_fields) and item.keys() == violation_fields.keys()
        for item in payload["violations"]
    ):
        return "invalid violation entry"
    if error := _round_result_meta_error(payload, outcome):
        return error
    if outcome == "void":
        if payload.keys() - {"outcome", "scores", *ROUND_RESULT_PENALTIES, *ROUND_RESULT_META}:
            return "void round result can only include scores and penalty details"
        return None

    if not all(key in payload for key in ROUND_RESULT_DETAILS):
        return "missing regular round result details"
    if not all(isinstance(payload[key], str) for key in ("spy", "answer", "hint")):
        return "spy, answer and hint must be strings"
    if not isinstance(payload["drawings"], list):
        return "drawings must be an array"
    for item in payload["drawings"]:
        if not _typed_fields(item, {"drawing_index": int, "author_name": str, "votes": int}):
            return "invalid drawing result"
        if not _is_drawing(item.get("drawing")) or type(item.get("flagged")) is not bool:
            return "drawing result requires drawing (object) and flagged (boolean)"
        if "marked" in item and type(item["marked"]) is not bool:
            return "marked must be a boolean"
    if payload["spy_guess"] is not None and not isinstance(payload["spy_guess"], str):
        return "spy_guess must be a string or null"
    if payload["guess_correct"] is not None and not isinstance(payload["guess_correct"], bool):
        return "guess_correct must be a boolean or null"
    return None


def payload_error(packet_type: int, payload: dict) -> str | None:
    """檢查 payload 是否合法；合法回傳 ``None``，否則回傳原因。"""
    missing = [k for k in REQUIRED_FIELDS.get(packet_type, ()) if k not in payload]
    if missing:
        return f"missing fields {missing}"

    if packet_type in REQ_TYPES and "req" in payload:
        req = payload["req"]
        if type(req) is not int or req < 1:
            return "req must be a positive integer"

    if packet_type == PacketType.ROUND_RESULT:
        return _round_result_error(payload)

    if packet_type == PacketType.ROUND_STATE_SYNC:
        return _round_state_error(payload)
    if packet_type == PacketType.ACTION_RESULT:
        return _action_result_error(payload)
    if packet_type in GAME_PACKET_TYPES:
        return _game_packet_error(packet_type, payload)
    if packet_type in (
        PacketType.JOIN_ROOM,
        PacketType.ROOM_STATE,
        PacketType.START_GAME,
        PacketType.UPDATE_CONFIG,
    ):
        optional = LOBBY_OPTIONAL_FIELDS.get(packet_type, {})
        if payload.keys() - set(REQUIRED_FIELDS[packet_type]) - optional.keys():
            return "unknown lobby payload fields"
        if any(type(payload[key]) is not kind for key, kind in optional.items() if key in payload):
            return "optional lobby fields must be integers"
        if packet_type == PacketType.JOIN_ROOM and not isinstance(payload["nickname"], str):
            return "nickname must be a string"
        if packet_type == PacketType.ROOM_STATE:
            return _room_state_error(payload)
        if packet_type == PacketType.UPDATE_CONFIG:
            return _settings_error(payload["settings"], announcement=False)

    return None


class StreamPacket:
    MAGIC = b"\x49\x43"  # "IC" 代表 ICN-G7

    @staticmethod
    def encode(packet_type: int, payload_dict: dict) -> bytes:
        """將字典編碼為帶有 7-byte Header 的二進位封包。

        :raises ValueError: 未知的封包類型，或 payload 超過 ``MAX_PAYLOAD_SIZE``
        :raises TypeError: payload 不是 dict，或內容無法轉成 JSON
        """
        if packet_type not in PACKET_TYPES:
            raise ValueError(f"unknown packet type: {packet_type!r}")
        if not isinstance(payload_dict, dict):
            raise TypeError("payload must be a dict")

        payload_bytes = json.dumps(payload_dict, ensure_ascii=False).encode("utf-8")
        if len(payload_bytes) > MAX_PAYLOAD_SIZE:
            raise ValueError(f"payload too large: {len(payload_bytes)} > {MAX_PAYLOAD_SIZE}")

        # 格式：2 bytes Magic, 1 byte Type, 4 bytes Length（network byte order, big-endian）
        header = struct.pack("!2sBI", StreamPacket.MAGIC, packet_type, len(payload_bytes))
        return header + payload_bytes


class StreamPacketDecoder:
    """處理 TCP 串流的累加與解包器（每個 peer 一個）。

    - 黏包、半包：正常處理。
    - 壞資料：只丟掉壞的部分並重新對齊到下一個 Magic，不會丟例外，也不會清空整個 buffer。
    """

    def __init__(self) -> None:
        self.buffer = bytearray()

    def feed_data(self, data: bytes) -> None:
        self.buffer.extend(data)

    def parse_packets(self) -> list[tuple[PacketType, dict]]:
        """解出 buffer 裡所有完整且合法的封包，回傳 ``(packet_type, payload)`` 串列。"""
        packets: list[tuple[PacketType, dict]] = []

        while self._sync() and len(self.buffer) >= HEADER_SIZE:
            packet_type = self.buffer[2]
            payload_len = struct.unpack("!I", self.buffer[3:7])[0]

            if payload_len > MAX_PAYLOAD_SIZE:
                logger.error("Payload length %d exceeds limit; resyncing.", payload_len)
                del self.buffer[:1]  # 這個 Magic 是假的，往後找下一個
                continue

            total_size = HEADER_SIZE + payload_len
            if len(self.buffer) < total_size:
                break  # 半包：等更多資料

            payload_bytes = bytes(self.buffer[HEADER_SIZE:total_size])
            del self.buffer[:total_size]

            if packet_type not in PACKET_TYPES:
                logger.warning("Unknown packet type 0x%02x; dropped.", packet_type)
                continue

            payload = self._decode_payload(payload_bytes)
            if payload is not None:
                packets.append((PacketType(packet_type), payload))

        return packets

    def _sync(self) -> bool:
        """丟掉 Magic 之前的垃圾 bytes。回傳 buffer 開頭是否已對齊到 Magic。"""
        magic = StreamPacket.MAGIC
        if self.buffer.startswith(magic):
            return True

        index = self.buffer.find(magic)
        if index == -1:
            # 保留最後 1 byte：它可能是下一個 Magic 的第一個 byte
            keep = 1 if self.buffer.endswith(magic[:1]) else 0
            dropped = len(self.buffer) - keep
            if dropped:
                logger.error("No Magic found; dropped %d bytes.", dropped)
                del self.buffer[:dropped]
            return False

        logger.error("Magic mismatch; skipped %d bytes to resync.", index)
        del self.buffer[:index]
        return True

    @staticmethod
    def _decode_payload(payload_bytes: bytes) -> dict | None:
        try:
            payload = json.loads(payload_bytes.decode("utf-8"))
        except (ValueError, RecursionError) as e:  # 含 UnicodeDecodeError / JSONDecodeError
            logger.error("Failed to decode payload: %s", e)
            return None
        if not isinstance(payload, dict):
            logger.error("Payload is not a JSON object; dropped.")
            return None
        return payload
