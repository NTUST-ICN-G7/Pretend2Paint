"""PlayerEngine：每位玩家（含開房者）的狀態。DESIGN.md 第 6.3 節。

只知道自己該知道的東西：伺服器單播給我的、廣播給大家的。
UI 的操作在這裡變成送給伺服器的訊息；伺服器的訊息在這裡變成 PlayerView。
本身不做任何 I/O。

目前完成：大廳（加入、名單、設定、開始）、新局同步（Issue #11 Q-06）、伺服器斷線。
下一步：發題之後各階段的訊息。
"""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from pretend2paint.common.types import Phase, PlayerId
from pretend2paint.core.flow.effects import (
    Effect,
    GameOver,
    GameOverReason,
    Unicast,
    ViewChanged,
)
from pretend2paint.core.flow.events import (
    CastVote,
    Event,
    FlagDrawing,
    GuessWord,
    JoinRoom,
    MessageReceived,
    NextRound,
    PeerJoined,
    PeerLeft,
    StartGame,
    SubmitDrawing,
    TimerFired,
    UpdateConfig,
)
from pretend2paint.core.flow.messages import Direction, MessageType
from pretend2paint.core.flow.server import clean_nickname
from pretend2paint.core.flow.settings import MAX_PLAYERS, MIN_PLAYERS
from pretend2paint.core.flow.views import PlayerInfo, PlayerView

# UI 顯示用的提示文字
ERR_ALREADY_JOINED = "已經加入房間了"
ERR_NOT_JOINED = "還沒加入房間"
ERR_NOT_OWNER = "只有開房者可以這樣做"
ERR_WRONG_PHASE = "現在不能這樣做"
ERR_NOT_ENOUGH = f"至少要 {MIN_PLAYERS} 人才能開始"
ERR_GAME_OVER = "遊戲已經結束"


class PlayerEngine:
    """一位玩家的狀態機。"""

    def __init__(self, my_id: PlayerId, server_id: PlayerId) -> None:
        # 是不是開房者看伺服器的 ROOM_STATE.owner，不由自己宣稱
        self._me = my_id
        self._server = server_id
        self._view = PlayerView()
        self._join_sent = False
        self._match_id: str | None = None
        self._retired_matches: set[str] = set()
        """換到新的 match 之後，舊的 match_id 放這裡，之後再收到一律丟掉。"""

    # ------------------------------------------------------------------ 入口

    def view(self) -> PlayerView:
        """目前的畫面狀態。"""
        return self._view

    def handle(self, event: Event) -> list[Effect]:
        """處理一個事件，回傳要做的事（送給伺服器的訊息、畫面更新）。"""
        if self._view.game_over is not None:
            return self._ui_error(ERR_GAME_OVER) if _is_ui_command(event) else []
        match event:
            case MessageReceived():
                return self._on_message(event)
            case PeerLeft(player=player):
                return self._on_peer_left(player)
            case PeerJoined() | TimerFired():
                return []
            case JoinRoom(nickname=nickname):
                return self._on_join(nickname)
            case UpdateConfig(settings=settings):
                return self._on_update_config(settings)
            case StartGame():
                return self._on_start()
            case NextRound() | SubmitDrawing() | FlagDrawing() | CastVote() | GuessWord():
                # 遊戲中的操作在之後的 PR 實作
                return self._ui_error(ERR_WRONG_PHASE)
            case _:
                raise TypeError(f"PlayerEngine 不認得這個事件：{type(event).__name__}")

    # ------------------------------------------------------------------ UI 操作

    def _on_join(self, nickname: str) -> list[Effect]:
        if self._join_sent:
            return self._ui_error(ERR_ALREADY_JOINED)
        try:
            name = clean_nickname(nickname)
        except ValueError as err:
            return self._ui_error(str(err))
        self._join_sent = True
        return [self._send(MessageType.JOIN_ROOM, {"nickname": name})]

    def _on_update_config(self, settings: Mapping[str, Any]) -> list[Effect]:
        if problem := self._lobby_owner_problem():
            return self._ui_error(problem)
        return [self._send(MessageType.UPDATE_CONFIG, {"settings": settings})]

    def _on_start(self) -> list[Effect]:
        if problem := self._lobby_owner_problem():
            return self._ui_error(problem)
        if not self._view.can_start:
            return self._ui_error(ERR_NOT_ENOUGH)
        return [self._send(MessageType.START_GAME, {})]

    def _lobby_owner_problem(self) -> str | None:
        """先在本機擋掉一定會被拒絕的操作，讓 UI 馬上顯示原因。伺服器仍會再驗證一次。"""
        if not self._joined():
            return ERR_NOT_JOINED
        if not self._view.is_owner:
            return ERR_NOT_OWNER
        if self._view.phase is not Phase.LOBBY:
            return ERR_WRONG_PHASE
        return None

    # ------------------------------------------------------------------ 伺服器訊息

    def _on_message(self, msg: MessageReceived) -> list[Effect]:
        # 只相信伺服器，而且只收「伺服器 → 玩家」方向的訊息（US-12-08）
        if msg.sender != self._server or msg.message_type.direction is not Direction.TO_PLAYER:
            return []
        try:
            if msg.message_type is MessageType.ROOM_STATE:
                return self._on_room_state(msg.payload)
            if msg.message_type is MessageType.ROUND_STATE_SYNC:
                return self._on_round_state(msg.payload)
        except KeyError, TypeError, ValueError:
            return []  # payload 格式錯：丟掉，不改畫面
        return []  # 其他訊息在之後的 PR 處理

    def _on_room_state(self, payload: Mapping[str, Any]) -> list[Effect]:
        owner = _require(payload["owner"], str)
        players = tuple(
            PlayerInfo(id=_require(p["id"], str), nickname=_require(p["nickname"], str))
            for p in _require(payload["players"], list)
        )
        settings = _require(payload["settings"], Mapping)
        is_owner = owner == self._me
        in_room = any(p.id == self._me for p in players)
        can_start = (
            is_owner
            and in_room
            and self._view.phase is Phase.LOBBY
            and MIN_PLAYERS <= len(players) <= MAX_PLAYERS
        )
        return self._update(
            players=players, is_owner=is_owner, can_start=can_start, settings=settings
        )

    def _on_round_state(self, payload: Mapping[str, Any]) -> list[Effect]:
        # 1. 先把所有欄位讀完、檢查完；有任何一個不合法就丟掉，狀態完全不動
        match_id = _require(payload["match_id"], str)
        attempt_id = _require(payload["attempt_id"], int)
        phase = Phase(payload["phase"])
        round_no = _require(payload["round_no"], int)
        total_rounds = _require(payload["total_rounds"], int)
        seconds = payload.get("seconds_left")
        seconds_left = None if seconds is None else float(_require(seconds, int | float))

        # 2. 決定要不要接受（Issue #11 Q-06）
        if match_id in self._retired_matches:
            return []  # 已經換掉的舊 match，延遲到的封包一律不收
        current = self._view.attempt_id
        new_match = match_id != self._match_id
        same_round = not new_match and attempt_id == current
        # 新局開始：伺服器送來 DEAL，而且是新的 match，或同一 match 但 attempt 比較新
        new_round = phase is Phase.DEAL and (new_match or attempt_id > (current or 0))
        if not (same_round or new_round):
            return []

        # 3. 全部確定後才一次寫入
        if new_match and self._match_id is not None:
            self._retired_matches.add(self._match_id)
        self._match_id = match_id
        return self._update(
            phase=phase,
            attempt_id=attempt_id,
            round_no=round_no,
            total_rounds=total_rounds,
            seconds_left=seconds_left,
            can_start=False,
        )

    def _on_peer_left(self, player: PlayerId) -> list[Effect]:
        if player != self._server:
            return []  # 其他人斷線由伺服器通知
        reason = GameOverReason.HOST_LEFT
        return [*self._update(game_over=reason.value, can_start=False), GameOver(reason)]

    # ------------------------------------------------------------------ 工具

    def _joined(self) -> bool:
        return any(p.id == self._me for p in self._view.players)

    def _send(self, kind: MessageType, payload: Mapping[str, Any]) -> Unicast:
        return Unicast(to=self._server, message_type=kind, payload=payload)

    def _update(self, **changes: Any) -> list[Effect]:
        """套用伺服器給的新狀態；同時清掉上一個操作留下的錯誤提示。"""
        self._view = replace(self._view, errors=(), **changes)
        return [ViewChanged(self._view)]

    def _ui_error(self, message: str) -> list[Effect]:
        self._view = replace(self._view, errors=(message,))
        return [ViewChanged(self._view)]


def _require(value: Any, kind: Any) -> Any:
    """型別不對就丟 TypeError；bool 不算 int。"""
    if isinstance(value, bool) and kind in (int, int | float):
        raise TypeError("bool 不是數字")
    if not isinstance(value, kind):
        raise TypeError(f"需要 {kind}，收到 {type(value).__name__}")
    return value


def _is_ui_command(event: Event) -> bool:
    return isinstance(
        event,
        JoinRoom
        | UpdateConfig
        | StartGame
        | NextRound
        | SubmitDrawing
        | FlagDrawing
        | CastVote
        | GuessWord,
    )
