"""GameServer：自動遊戲伺服器（權威狀態機）。DESIGN.md 第 6.3 節。

只在開房者那台建立，保存所有秘密。輸入事件、輸出 Effect，本身不做任何 I/O。
開房者自己的操作也是經過他的 PlayerEngine 變成 MessageReceived 才進來，沒有捷徑。

目前完成：大廳（加入、暱稱、設定、開始）。
下一步：發題之後的流程，需要 B 的 rules（PR #5）合併後接上。
"""

import random
import unicodedata
from typing import Any

from pretend2paint.common.types import Phase, PlayerId
from pretend2paint.core.flow.drawing_codec import PayloadError
from pretend2paint.core.flow.effects import Broadcast, Effect, Rejected, RejectReason
from pretend2paint.core.flow.events import (
    Event,
    MessageReceived,
    PeerJoined,
    PeerLeft,
    TimerFired,
)
from pretend2paint.core.flow.messages import Direction, MessageType
from pretend2paint.core.flow.settings import MAX_PLAYERS, MIN_PLAYERS, LobbySettings

MAX_NICKNAME_LENGTH = 16


class GameServer:
    """自動遊戲伺服器。"""

    def __init__(
        self,
        owner_id: PlayerId,
        rng: random.Random,
        settings: LobbySettings | None = None,
    ) -> None:
        # 暫時的簽名：PR #5 合併後改成 (owner_id, config: GameConfig, words: WordBank, rng)
        self._owner = owner_id
        self._rng = rng
        self._settings = settings or LobbySettings()
        self._phase = Phase.LOBBY
        self._players: dict[PlayerId, str] = {}
        """加入順序 → 暱稱。dict 會保留插入順序。"""
        self._match_id: str | None = None
        self._attempt_id: int | None = None
        self._round_no = 0

    # ------------------------------------------------------------------ 入口

    def handle(self, event: Event) -> list[Effect]:
        """處理一個事件，回傳要做的事。不合法的操作回傳 Rejected，狀態不變。"""
        match event:
            case MessageReceived():
                return self._on_message(event)
            case PeerLeft(player=player):
                return self._on_peer_left(player)
            case PeerJoined() | TimerFired():
                # 連上不代表加入，要等 JOIN_ROOM；大廳沒有計時器
                return []
            case _:
                raise TypeError(f"GameServer 不處理 UI 操作：{type(event).__name__}")

    def debug_snapshot(self) -> dict[str, Any]:
        """只給測試和 log 用，裡面可能有秘密，絕不能送出去。"""
        return {
            "phase": self._phase,
            "players": dict(self._players),
            "settings": self._settings,
            "match_id": self._match_id,
            "attempt_id": self._attempt_id,
            "round_no": self._round_no,
        }

    # ------------------------------------------------------------------ 分派

    def _on_message(self, msg: MessageReceived) -> list[Effect]:
        kind = msg.message_type
        if kind.direction is not Direction.TO_SERVER:
            return [_reject(msg, RejectReason.WRONG_DIRECTION)]
        if kind is MessageType.JOIN_ROOM:
            return self._on_join(msg)
        if msg.sender not in self._players:
            return [_reject(msg, RejectReason.NOT_JOINED)]
        if kind is MessageType.UPDATE_CONFIG:
            return self._on_update_config(msg)
        if kind is MessageType.START_GAME:
            return self._on_start(msg)
        # 其他遊戲中的操作在之後的 PR 實作；大廳收到一律是階段不對
        return [_reject(msg, RejectReason.WRONG_PHASE)]

    # ------------------------------------------------------------------ 大廳

    def _on_join(self, msg: MessageReceived) -> list[Effect]:
        if self._phase is not Phase.LOBBY:
            return [_reject(msg, RejectReason.GAME_STARTED)]
        if msg.sender in self._players:
            return [_reject(msg, RejectReason.ALREADY_JOINED)]
        if len(self._players) >= MAX_PLAYERS:
            return [_reject(msg, RejectReason.ROOM_FULL)]
        try:
            nickname = clean_nickname(msg.payload.get("nickname"))
        except ValueError as err:
            return [_reject(msg, RejectReason.BAD_NICKNAME, str(err))]

        self._players[msg.sender] = self._unique_nickname(nickname)
        return [self._room_state()]

    def _on_update_config(self, msg: MessageReceived) -> list[Effect]:
        if msg.sender != self._owner:
            return [_reject(msg, RejectReason.NOT_OWNER)]
        if self._phase is not Phase.LOBBY:
            return [_reject(msg, RejectReason.WRONG_PHASE)]
        try:
            self._settings = self._settings.updated(msg.payload.get("settings"))
        except PayloadError as err:
            return [_reject(msg, RejectReason.BAD_SETTINGS, str(err))]
        return [self._room_state()]

    def _on_start(self, msg: MessageReceived) -> list[Effect]:
        if msg.sender != self._owner:
            return [_reject(msg, RejectReason.NOT_OWNER)]
        if self._phase is not Phase.LOBBY:
            return [_reject(msg, RejectReason.WRONG_PHASE)]
        if len(self._players) < MIN_PLAYERS:
            return [_reject(msg, RejectReason.NOT_ENOUGH_PLAYERS)]

        self._match_id = f"{self._rng.getrandbits(64):016x}"
        self._attempt_id = 1
        self._round_no = 1
        self._phase = Phase.DEAL
        # TODO(下一個 PR)：用 B 的 choose_spy / deal_words 發題（單播 DEAL_WORD）、啟動 DEAL 計時器
        return [self._room_state(), self._round_state()]

    def _on_peer_left(self, player: PlayerId) -> list[Effect]:
        if player not in self._players:
            return []
        if self._phase is Phase.LOBBY:
            del self._players[player]
            return [self._room_state()]
        # TODO(斷線 PR)：遊戲中斷線 → 提交點之前作廢、之後下一局前移除（DESIGN 第 11 節）
        return []

    # ------------------------------------------------------------------ 工具

    def _unique_nickname(self, nickname: str) -> str:
        """暱稱重複時加上編號：Alice、Alice (2)、Alice (3)…（不分大小寫）。"""
        taken = {name.casefold() for name in self._players.values()}
        candidate, n = nickname, 2
        while candidate.casefold() in taken:
            candidate, n = f"{nickname} ({n})", n + 1
        return candidate

    def _room_state(self) -> Broadcast:
        return Broadcast(
            MessageType.ROOM_STATE,
            {
                "owner": self._owner,
                "accepting": self._phase is Phase.LOBBY and len(self._players) < MAX_PLAYERS,
                "players": [{"id": pid, "nickname": name} for pid, name in self._players.items()],
                "settings": self._settings.to_payload(),
            },
        )

    def _round_state(self) -> Broadcast:
        seconds = self._settings.phase_seconds.get(self._phase)
        return Broadcast(
            MessageType.ROUND_STATE_SYNC,
            {
                "match_id": self._match_id,
                "attempt_id": self._attempt_id,
                "phase": self._phase.value,
                "round_no": self._round_no,
                "total_rounds": self._settings.rounds,
                "seconds_left": seconds,
            },
        )


def clean_nickname(raw: Any) -> str:
    """整理暱稱：去掉前後空白；不能空白、不能超過 16 字、不能有控制字元。"""
    if not isinstance(raw, str):
        raise ValueError("暱稱必須是文字")
    name = raw.strip()
    if not name:
        raise ValueError("暱稱不可空白")
    if len(name) > MAX_NICKNAME_LENGTH:
        raise ValueError(f"暱稱最多 {MAX_NICKNAME_LENGTH} 個字")
    if any(unicodedata.category(ch).startswith("C") for ch in name):
        raise ValueError("暱稱不能有控制字元")
    return name


def _reject(msg: MessageReceived, reason: RejectReason, detail: str = "") -> Rejected:
    return Rejected(to=msg.sender, action=msg.message_type, reason=reason, detail=detail)
