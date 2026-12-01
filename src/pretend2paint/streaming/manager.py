"""StreamManager：封包的收發與分發。

- 收：p2p 呼叫 ``handle_incoming_data``，解出封包後依類型分發給上層註冊的 handler。
- 送：提供各封包的送出方法。streaming 只負責「照指定的對象送出」，不決定誰該收。
"""

import asyncio
import logging
from collections.abc import Callable, Iterable
from typing import Protocol

from pretend2paint.common.types import Phase, PlayerId, Role

from .protocol import (
    BROADCAST_TYPES,
    PACKET_TYPES,
    STREAM_PROTOCOL_VERSION,
    PacketType,
    StreamPacket,
    StreamPacketDecoder,
    packet_name,
    payload_error,
)

logger = logging.getLogger(__name__)

type Handler = Callable[[PlayerId, dict], None]
"""上層的 handler：``handler(peer_id, payload)``。"""


def _with_req(payload: dict, req: int | None) -> dict:
    """有給 ``req`` 才放進 payload（DESIGN.md 7.3 的操作編號，選填）。"""
    return payload if req is None else {**payload, "req": req}


class ConnectionPool(Protocol):
    """streaming 用到的 p2p 介面（p2p 的連線池另外還有 ``send`` 與 ``drain``，這裡用不到）。"""

    def send_many(self, peer_ids: Iterable[PlayerId], data: bytes) -> None:
        """把 bytes 送給多個指定的 peer；空清單會丟 ``ValueError``，不會被當成「全部」。"""
        ...

    def broadcast(self, data: bytes) -> None:
        """把 bytes 送給房間內所有 peer。"""
        ...


class StreamManager:
    def __init__(self, pool: ConnectionPool, *, local_peer_id: PlayerId | None = None) -> None:
        """傳入本機 ID 以啟用背景事件迴圈上的本機收發。"""
        self.pool = pool
        self._local_peer_id = local_peer_id
        self._decoders: dict[PlayerId, StreamPacketDecoder] = {}
        self._handlers: dict[int, list[Handler]] = {}

    # ------------------------------------------------------------------ 接收
    def register_handler(self, packet_type: int, handler: Handler) -> None:
        """註冊某類封包的 handler，同一類型可以註冊多個（依註冊順序呼叫）。

        :raises ValueError: 未知的封包類型
        """
        if packet_type not in PACKET_TYPES:
            raise ValueError(f"unknown packet type: {packet_type!r}")
        self._handlers.setdefault(PacketType(packet_type), []).append(handler)

    def handle_incoming_data(self, peer_id: PlayerId, raw_data: bytes) -> None:
        """p2p 收到某個 peer 的 bytes 時呼叫。壞資料只會被記錄並丟棄，不會丟例外。"""
        decoder = self._decoders.setdefault(peer_id, StreamPacketDecoder())
        decoder.feed_data(raw_data)

        try:
            packets = decoder.parse_packets()
        except Exception:
            logger.exception("Decoder failed for peer %s; resetting its buffer.", peer_id)
            self._decoders[peer_id] = StreamPacketDecoder()
            return

        for packet_type, payload in packets:
            self._dispatch_packet(peer_id, packet_type, payload)

    def remove_peer(self, peer_id: PlayerId) -> None:
        """peer 斷線時呼叫，清掉它的 decoder（避免重連後殘留半包）。"""
        self._decoders.pop(peer_id, None)

    def _dispatch_packet(self, peer_id: PlayerId, packet_type: int, payload: dict) -> None:
        error = payload_error(packet_type, payload)
        if error:
            logger.error(
                "Packet %s from %s invalid (%s); dropped.", packet_name(packet_type), peer_id, error
            )
            return

        if packet_type == PacketType.ROOM_STATE and payload["owner"] != peer_id:
            logger.warning("Room owner does not match sender %s; dropped.", peer_id)
            return

        handlers = self._handlers.get(packet_type, [])
        if not handlers:
            logger.debug("No handler for packet %s from %s.", packet_name(packet_type), peer_id)
            return

        for handler in handlers:
            try:
                handler(peer_id, payload)
            except Exception:
                logger.exception("Handler for packet %s raised.", packet_name(packet_type))

    # ------------------------------------------------------------------ 送出（單播）
    def send_join_room(
        self,
        target_peers: Iterable[PlayerId],
        nickname: str,
        *,
        req: int | None = None,
        protocol_version: int = STREAM_PROTOCOL_VERSION,
    ) -> None:
        """向選定的房主送出自己的暱稱，並自動帶上協定版本（同版本才能組房，由 Core 比對）。"""
        payload = _with_req({"nickname": nickname, "protocol_version": protocol_version}, req)
        self._send_to(PacketType.JOIN_ROOM, payload, target_peers, single=True)

    def send_update_config(
        self, target_peers: Iterable[PlayerId], settings: dict, *, req: int | None = None
    ) -> None:
        """向房主程式送出要變更的公開設定。"""
        payload = _with_req({"settings": settings}, req)
        self._send_to(PacketType.UPDATE_CONFIG, payload, target_peers, single=True)

    def send_start_game(self, target_peers: Iterable[PlayerId], *, req: int | None = None) -> None:
        """向房主程式提出開始遊戲的要求。"""
        self._send_to(PacketType.START_GAME, _with_req({}, req), target_peers, single=True)

    def send_draw_stroke(self, target_peers: Iterable[PlayerId], stroke_data: dict) -> None:
        """已淘汰：core 不再使用筆畫封包，請改用 ``send_canvas_snapshot``。"""
        self._send_to(PacketType.DRAW_STROKE, stroke_data, target_peers)

    def send_spy_selection(self, target_peers: Iterable[PlayerId], index: int) -> None:
        """已淘汰：參考圖改由房主自動抽選（ADR 0008），間諜不再盲選。"""
        self._send_to(PacketType.SPY_SELECT_REF, {"index": index}, target_peers)

    def send_next_round(
        self,
        target_peers: Iterable[PlayerId],
        *,
        match_id: str,
        attempt_id: int,
        req: int | None = None,
    ) -> None:
        """開房者 → 房主程式：分數畫面按「下一局」。只允許一個對象。"""
        payload = _with_req({"match_id": match_id, "attempt_id": attempt_id}, req)
        self._send_to(PacketType.NEXT_ROUND, payload, target_peers, single=True)

    def send_canvas_snapshot(
        self,
        target_peers: Iterable[PlayerId],
        drawing: dict,
        *,
        match_id: str,
        attempt_id: int,
        req: int | None = None,
    ) -> None:
        """玩家 → 房主：交出自己的畫（可重複送，以最後一次為準由 core 決定）。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "drawing": drawing}
        self._send_to(PacketType.CANVAS_SNAPSHOT, _with_req(payload, req), target_peers)

    def send_deal_word(
        self,
        target_peers: Iterable[PlayerId],
        text: str,
        *,
        role: Role | str,
        match_id: str,
        attempt_id: int,
    ) -> None:
        """房主 → 單一玩家：發題（一般玩家是答案，間諜是提示）。只允許一個對象。"""
        payload = {
            "match_id": match_id,
            "attempt_id": attempt_id,
            "role": Role(role).value,
            "text": text,
        }
        self._send_to(PacketType.DEAL_WORD, payload, target_peers, single=True)

    def send_spy_reference(
        self, target_peers: Iterable[PlayerId], drawing: dict, *, match_id: str, attempt_id: int
    ) -> None:
        """房主 → 間諜：自動抽到的參考圖（不含作者）。只允許一個對象。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "drawing": drawing}
        self._send_to(PacketType.SPY_REFERENCE, payload, target_peers, single=True)

    def send_review_item(
        self,
        target_peers: Iterable[PlayerId],
        *,
        match_id: str,
        attempt_id: int,
        label: str,
        drawing: dict,
        index: int,
        total: int,
        flags_left: int,
    ) -> None:
        """房主 → 單一審查者：審查階段的一張畫（匿名編號，不含作者）。只允許一個對象。"""
        payload = {
            "match_id": match_id,
            "attempt_id": attempt_id,
            "label": label,
            "drawing": drawing,
            "index": index,
            "total": total,
            "flags_left": flags_left,
        }
        self._send_to(PacketType.REVIEW_ITEM, payload, target_peers, single=True)

    def send_review_flag(
        self,
        target_peers: Iterable[PlayerId],
        label: str,
        *,
        match_id: str,
        attempt_id: int,
        req: int | None = None,
    ) -> None:
        """玩家 → 房主：檢舉編號 ``label`` 的畫含可辨認文字。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "label": label}
        self._send_to(PacketType.REVIEW_FLAG, _with_req(payload, req), target_peers)

    def send_gallery(
        self,
        target_peers: Iterable[PlayerId],
        items: list[dict],
        *,
        safe_label: str | None,
        options: list,
        match_id: str,
        attempt_id: int,
    ) -> None:
        """房主 → 單一一般玩家：投票用的全部畫作（``items`` 每項只有 label、drawing）。"""
        payload = {
            "match_id": match_id,
            "attempt_id": attempt_id,
            "items": items,
            "safe_label": safe_label,
            "options": options,
        }
        self._send_to(PacketType.GALLERY, payload, target_peers, single=True)

    def send_spy_gallery(
        self, target_peers: Iterable[PlayerId], items: list[dict], *, match_id: str, attempt_id: int
    ) -> None:
        """房主 → 間諜：未違規的畫作（``items`` 每項只有 label、drawing）。只允許一個對象。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "items": items}
        self._send_to(PacketType.SPY_GALLERY, payload, target_peers, single=True)

    def send_vote(
        self,
        target_peers: Iterable[PlayerId],
        label: str | None,
        *,
        match_id: str,
        attempt_id: int,
        req: int | None = None,
    ) -> None:
        """玩家 → 房主：投給編號 ``label`` 的畫；``None`` 代表主動棄票（匿名，不用玩家 ID）。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "label": label}
        self._send_to(PacketType.VOTE, _with_req(payload, req), target_peers)

    def send_spy_guess(
        self,
        target_peers: Iterable[PlayerId],
        text: str,
        *,
        match_id: str,
        attempt_id: int,
        req: int | None = None,
    ) -> None:
        """間諜 → 房主：猜答案。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "text": text}
        self._send_to(PacketType.SPY_GUESS, _with_req(payload, req), target_peers)

    def send_action_result(
        self,
        target_peers: Iterable[PlayerId],
        *,
        req: int,
        action: str,
        accepted: bool,
        reason: str | None = None,
        attempt_id: int | None = None,
    ) -> None:
        """房主 → 送出操作的人：操作回執（DESIGN.md 7.3，待核准）。只允許一個對象。

        ``accepted=True`` 時 ``reason`` 必須是 ``None``；被拒絕時 ``reason`` 是 Core 的
        RejectReason 值。大廳的操作 ``attempt_id`` 為 ``None``。
        """
        payload = {
            "req": req,
            "action": action,
            "accepted": accepted,
            "reason": reason,
            "attempt_id": attempt_id,
        }
        self._send_to(PacketType.ACTION_RESULT, payload, target_peers, single=True)

    # ------------------------------------------------------------------ 送出（廣播）
    def broadcast_room_state(
        self,
        owner: PlayerId,
        accepting: bool,
        players: list[dict],
        settings: dict,
        *,
        protocol_version: int = STREAM_PROTOCOL_VERSION,
    ) -> None:
        """公告房主、公開名單與大廳設定，並自動帶上房主的協定版本。"""
        if self._local_peer_id is not None and self._local_peer_id != owner:
            raise ValueError("room owner must be the local sender")
        self._broadcast(
            PacketType.ROOM_STATE,
            {
                "owner": owner,
                "accepting": accepting,
                "players": players,
                "settings": settings,
                "protocol_version": protocol_version,
            },
        )

    def broadcast_round_progress(
        self,
        *,
        phase: Phase | str,
        match_id: str,
        attempt_id: int,
        round_no: int,
        total_rounds: int,
        seconds_left: int | float | None,
    ) -> None:
        """廣播 Core 的完整階段同步，並附舊接收端需要的 state。"""
        phase = Phase(phase).value
        self._broadcast(
            PacketType.ROUND_STATE_SYNC,
            {
                "phase": phase,
                "state": phase,
                "match_id": match_id,
                "attempt_id": attempt_id,
                "round_no": round_no,
                "total_rounds": total_rounds,
                "seconds_left": seconds_left,
            },
        )

    def broadcast_round_state(self, state: Phase | str) -> None:
        """房主 → 所有人：同步目前的回合階段。

        :raises ValueError: ``state`` 不是合法的 ``Phase``（打錯字會在送出前就被擋下）
        """
        self._broadcast(PacketType.ROUND_STATE_SYNC, {"state": Phase(state).value})

    def broadcast_vote_result(self, *, match_id: str, attempt_id: int, status: str) -> None:
        """房主 → 所有人：投票結束的狀態。不含誰投給誰（只公開結果狀態）。"""
        payload = {"match_id": match_id, "attempt_id": attempt_id, "status": status}
        self._broadcast(PacketType.VOTE_RESULT, payload)

    def broadcast_game_over(self, *, reason: str, ranking: list) -> None:
        """房主 → 所有人：遊戲結束與最終排名。"""
        self._broadcast(PacketType.GAME_OVER, {"reason": reason, "ranking": ranking})

    def broadcast_round_result(
        self,
        spy: PlayerId | None,
        answer: str | None,
        scores: dict[PlayerId, int],
        *,
        outcome: str | None = None,
        hint: str | None = None,
        spy_guess: str | None = None,
        guess_correct: bool | None = None,
        drawings: list[dict] | None = None,
        violations: list[dict] | None = None,
        removed_players: list[PlayerId] | None = None,
        match_id: str | None = None,
        attempt_id: int | None = None,
        void_reason: str | None = None,
        deltas: dict[PlayerId, int] | None = None,
        completed_rounds: int | None = None,
    ) -> None:
        """房主在回合結算時廣播。作廢時傳入 ``spy=None``、``answer=None`` 和 ``void_reason``。

        傳入 ``outcome`` 時，``match_id``、``attempt_id``、``deltas``、``completed_rounds``
        也必須提供（``void_reason`` 非作廢時為 ``None``），否則送出前拋出 ``ValueError``。
        """
        payload: dict = {"scores": scores}
        meta = {
            "match_id": match_id,
            "attempt_id": attempt_id,
            "void_reason": void_reason,
            "deltas": deltas,
            "completed_rounds": completed_rounds,
        }
        details = {
            "spy": spy,
            "answer": answer,
            "hint": hint,
            "spy_guess": spy_guess,
            "guess_correct": guess_correct,
            "drawings": drawings,
        }
        if outcome is not None:
            payload.update(
                outcome=outcome,
                violations=[] if violations is None else violations,
                removed_players=[] if removed_players is None else removed_players,
                **meta,
            )
        else:
            if violations is not None:
                payload["violations"] = violations
            if removed_players is not None:
                payload["removed_players"] = removed_players
            payload.update({key: value for key, value in meta.items() if value is not None})

        if outcome is None or outcome == "void":
            payload.update({key: value for key, value in details.items() if value is not None})
        else:
            payload.update(details)

        self._broadcast(PacketType.ROUND_RESULT, payload)

    # ------------------------------------------------------------------ 內部
    def _send_to(
        self,
        packet_type: int,
        payload: dict,
        target_peers: Iterable[PlayerId],
        *,
        single: bool = False,
    ) -> None:
        if isinstance(target_peers, str):
            raise TypeError("target_peers must be a list of peer ids, not a str")
        peers = list(target_peers)
        if not peers:
            raise ValueError("target_peers must not be empty (unicast needs explicit targets)")
        if single and len(peers) != 1:
            raise ValueError("this packet must be sent to exactly one peer")

        data = self._encode(packet_type, payload)
        local = self._local_peer_id
        if local is None or local not in peers:
            self.pool.send_many(peers, data)
            return

        loop = asyncio.get_running_loop()
        remote = [p for p in peers if p != local]
        if remote:
            self.pool.send_many(remote, data)
        loop.call_soon(self.handle_incoming_data, local, data)

    def _broadcast(self, packet_type: int, payload: dict) -> None:
        if packet_type not in BROADCAST_TYPES:
            raise ValueError(f"packet {packet_name(packet_type)} must not be broadcast (ADR 0005)")
        data = self._encode(packet_type, payload)
        local = self._local_peer_id
        loop = asyncio.get_running_loop() if local is not None else None
        self.pool.broadcast(data)
        if loop is not None:
            loop.call_soon(self.handle_incoming_data, local, data)

    @staticmethod
    def _encode(packet_type: int, payload: dict) -> bytes:
        if error := payload_error(packet_type, payload):
            raise ValueError(error)
        return StreamPacket.encode(packet_type, payload)
