"""PlayerEngine：每位玩家（含開房者）的狀態。DESIGN.md 第 6.3 節。

只知道自己該知道的東西：伺服器單播給我的、廣播給大家的。
UI 的操作在這裡變成送給伺服器的訊息；伺服器的訊息在這裡變成 PlayerView。
本身不做任何 I/O。

畫面僅接收房主針對目前局次與角色發出的資料。
"""

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from pretend2paint.common.types import Phase, PlayerId, Role
from pretend2paint.core import rules
from pretend2paint.core.flow.drawing_codec import drawing_from_payload, drawing_to_payload
from pretend2paint.core.flow.effects import (
    Effect,
    GameOver,
    GameOverReason,
    RejectReason,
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
from pretend2paint.core.flow.views import (
    GalleryItem,
    PlayerInfo,
    PlayerView,
    RevealInfo,
    RevealItem,
    RoundSummary,
    VoteState,
)

# UI 顯示用的提示文字
ERR_ALREADY_JOINED = "已經加入房間了"
ERR_NOT_JOINED = "還沒加入房間"
ERR_NOT_OWNER = "只有開房者可以這樣做"
ERR_WRONG_PHASE = "現在不能這樣做"
ERR_NOT_ENOUGH = f"至少要 {MIN_PLAYERS} 人才能開始"
ERR_GAME_OVER = "遊戲已經結束"


class PlayerEngine:
    """一位玩家的狀態機。"""

    def __init__(
        self, my_id: PlayerId, server_id: PlayerId, *, protocol_version: int | None = None
    ) -> None:
        # 是不是開房者看伺服器的 ROOM_STATE.owner，不由自己宣稱
        self._protocol_version = protocol_version
        self._me = my_id
        self._server = server_id
        self._view = PlayerView()
        self._join_sent = False
        self._req = 0
        self._unacknowledged_drawings: set[int] = set()
        self._pending_votes: dict[int, str | None] = {}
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
            case SubmitDrawing(drawing=drawing) if (
                self._view.phase is Phase.DRAWING and self._view.my_role is Role.CIVILIAN
            ) or (self._view.phase is Phase.SPY_ACTION and self._view.my_role is Role.SPY):
                return self._action(
                    MessageType.CANVAS_SNAPSHOT, drawing=drawing_to_payload(drawing)
                )
            case CastVote(label=label) if (
                self._view.phase is Phase.VOTING
                and self._view.vote_state is VoteState.OPEN
                and (label is None or label in self._view.vote_options)
            ):
                return self._action(MessageType.VOTE, label=label)
            case GuessWord(text=text) if (
                self._view.phase is Phase.SPY_GUESS
                and self._view.must_guess
                and isinstance(text, str)
                and text.strip()
            ):
                return self._action(MessageType.SPY_GUESS, text=text)
            case NextRound() if self._view.can_next_round:
                return self._action(MessageType.NEXT_ROUND)
            case NextRound() | SubmitDrawing() | FlagDrawing() | CastVote() | GuessWord():
                # 遊戲中的操作在之後的 PR 實作
                return self._ui_error(ERR_WRONG_PHASE)
            case _:
                raise TypeError(f"PlayerEngine 不認得這個事件：{type(event).__name__}")

    # ------------------------------------------------------------------ UI 操作

    def _action(self, kind: MessageType, **payload: Any) -> list[Effect]:
        self._req += 1
        sent = self._send(
            kind,
            {
                **payload,
                "match_id": self._match_id,
                "attempt_id": self._view.attempt_id,
                "req": self._req,
            },
        )
        if kind is MessageType.CANVAS_SNAPSHOT:
            self._unacknowledged_drawings.add(self._req)
            return [*self._update(drawing_pending=self._req, drawing_result=None), sent]
        if kind is MessageType.VOTE:
            self._pending_votes[self._req] = payload["label"]
        return [sent]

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
            if msg.message_type is MessageType.DEAL_WORD:
                p = msg.payload
                if (
                    self._view.phase is Phase.DEAL
                    and self._view.my_role is None
                    and self._match_id is not None
                    and p["match_id"] == self._match_id
                    and _require(p["attempt_id"], int) == self._view.attempt_id
                ):
                    role = Role(p["role"])
                    text = _require(p["text"], str)
                    if text.strip():
                        return self._update(my_role=role, my_text=text)
                return []
            if msg.message_type is MessageType.ROOM_STATE:
                return self._on_room_state(msg.payload)
            if msg.message_type is MessageType.ROUND_STATE_SYNC:
                return self._on_round_state(msg.payload)
            if msg.message_type is MessageType.ACTION_RESULT:
                if msg.payload["action"] == MessageType.VOTE.value:
                    return self._on_vote_result(msg.payload)
                return self._on_canvas_result(msg.payload)
            return self._on_play(msg.message_type, msg.payload)
        except KeyError, TypeError, ValueError:
            return []  # payload 格式錯：丟掉，不改畫面

    def _on_vote_result(self, payload: Mapping[str, Any]) -> list[Effect]:
        req = _require(payload["req"], int)
        if (
            self._view.phase is not Phase.VOTING
            or self._view.vote_state is not VoteState.OPEN
            or req not in self._pending_votes
            or _require(payload["attempt_id"], int) != self._view.attempt_id
        ):
            return []
        accepted = _require(payload["accepted"], bool)
        reason = payload["reason"]
        if accepted:
            if reason is not None:
                return []
            label = self._pending_votes[req]
            self._pending_votes.clear()
            return self._update(
                vote_state=VoteState.ABSTAINED if label is None else VoteState.VOTED,
                my_vote=label,
            )
        reason = RejectReason(reason)
        del self._pending_votes[req]
        if any(newer > req for newer in self._pending_votes):
            return []
        return self._update(errors=(f"投票被拒絕（{reason}）",))

    def _on_canvas_result(self, payload: Mapping[str, Any]) -> list[Effect]:
        req = _require(payload["req"], int)
        if (
            payload["action"] != MessageType.CANVAS_SNAPSHOT.value
            or req not in self._unacknowledged_drawings
            or _require(payload["attempt_id"], int) != self._view.attempt_id
        ):
            return []
        accepted = _require(payload["accepted"], bool)
        reason = payload["reason"]
        if accepted and reason is not None:
            return []
        if not accepted:
            reason = RejectReason(reason)

        self._unacknowledged_drawings.remove(req)
        if req != self._view.drawing_pending:
            if accepted and not self._view.my_submitted:
                return self._update(my_submitted=True, errors=self._view.errors)
            return []
        return self._update(
            drawing_pending=None,
            drawing_result=(req, accepted),
            my_submitted=self._view.my_submitted or accepted,
            errors=() if accepted else (f"畫作提交被拒絕（{reason}）",),
        )

    def _on_play(self, kind, p):
        v = self._view
        if kind is MessageType.GAME_OVER:
            if v.phase is not Phase.ROUND_END:
                return []
            reason = GameOverReason(p["reason"])
            ranking = tuple(
                (_require(x["player_id"], str), _require(x["score"], int), _require(x["rank"], int))
                for x in p["ranking"]
            )
            return [
                *self._update(game_over=reason.value, ranking=ranking, can_next_round=False),
                GameOver(reason),
            ]
        if (
            self._match_id is None
            or p.get("match_id") != self._match_id
            or _require(p.get("attempt_id"), int) != v.attempt_id
        ):
            return []
        if (
            kind is MessageType.SPY_REFERENCE
            and v.phase is Phase.SPY_ACTION
            and v.my_role is Role.SPY
        ):
            return self._update(reference=drawing_from_payload(p["drawing"]), waiting=False)
        voting = (
            kind is MessageType.GALLERY and v.phase is Phase.VOTING and v.my_role is Role.CIVILIAN
        )
        guessing = (
            kind is MessageType.SPY_GALLERY and v.phase is Phase.SPY_GUESS and v.my_role is Role.SPY
        )
        if voting and v.vote_state in (VoteState.VOTED, VoteState.ABSTAINED):
            return []  # A repeated gallery cannot reopen a confirmed ballot.
        if voting or guessing:
            items = tuple(
                GalleryItem(item["label"], drawing_from_payload(item["drawing"]))
                for item in p["items"]
            )
            if voting:
                return self._update(
                    gallery=items,
                    safe_label=p["safe_label"],
                    vote_options=frozenset(p["options"]),
                    vote_state=VoteState.OPEN,
                    waiting=False,
                )
            return self._update(gallery=items, must_guess=True, waiting=False)
        if kind is MessageType.ROUND_RESULT and v.phase is Phase.REVEAL and v.last_round is None:
            removed = tuple(p.get("removed_players", ()))
            scores = p["scores"]
            players = tuple(replace(person, score=scores[person.id]) for person in v.players)
            delta = p["deltas"]
            reveal = None
            status = "void_disconnect" if p["outcome"] == "void" else "scored"
            if status == "scored":
                authors = {person.nickname: person.id for person in players}
                items = tuple(
                    RevealItem(
                        f"D{item['drawing_index']}",
                        authors[item["author_name"]],
                        item["author_name"],
                        drawing_from_payload(item["drawing"]),
                        item["flagged"],
                        authors[item["author_name"]] == p["spy"],
                        item.get("marked", False),
                        item["votes"],
                    )
                    for item in p["drawings"]
                )
                reveal = RevealInfo(
                    status,
                    p["spy"],
                    p["answer"],
                    p["hint"],
                    items,
                    p["outcome"],
                    p["spy_guess"],
                    p["guess_correct"],
                )
            board = {person.id: person.score for person in players if person.id not in removed}
            return self._update(
                players=players,
                reveal=reveal,
                last_round=RoundSummary(status, delta, dict.fromkeys(delta, 0), delta, removed),
                snapshot_round=p["completed_rounds"],
                ranking=tuple(rules.rank_with_ties(board)),
            )
        return []

    def _on_room_state(self, payload: Mapping[str, Any]) -> list[Effect]:
        owner = _require(payload["owner"], str)
        if owner != self._server:
            return []
        if self._protocol_version is not None and (
            type(payload.get("protocol_version")) is not int
            or payload["protocol_version"] != self._protocol_version
        ):
            return self._ui_error("房主的協定版本不同")
        old = {person.id: person.score for person in self._view.players}
        players = tuple(
            PlayerInfo(
                id=_require(p["id"], str),
                nickname=_require(p["nickname"], str),
                score=old.get(p["id"], 0),
            )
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
        active_ids = {person.id for person in players}
        departed = (
            *self._view.departed,
            *(
                (person.id, person.score, "disconnect")
                for person in self._view.players
                if person.id not in active_ids and self._view.phase is not Phase.LOBBY
            ),
        )
        return self._update(
            departed=departed,
            players=players,
            is_owner=is_owner,
            can_start=can_start,
            settings=settings,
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

        if same_round and phase is self._view.phase:
            return self._update(seconds_left=seconds_left, errors=self._view.errors)
        if same_round and tuple(Phase).index(phase) < tuple(Phase).index(self._view.phase):
            return []
        # 3. 全部確定後才一次寫入
        if new_match and self._match_id is not None:
            self._retired_matches.add(self._match_id)
        self._match_id = match_id
        self._unacknowledged_drawings.clear()
        self._pending_votes.clear()
        return self._update(
            drawing_pending=None,
            drawing_result=None,
            my_role=None if new_round else self._view.my_role,
            my_text=None if new_round else self._view.my_text,
            **(
                {
                    "reference": None,
                    "gallery": (),
                    "safe_label": None,
                    "vote_options": frozenset(),
                    "vote_state": VoteState.NOT_ELIGIBLE,
                    "my_vote": None,
                    "my_submitted": False,
                    "reveal": None,
                    "last_round": None,
                }
                if new_round
                else {}
            ),
            waiting=(
                (phase is Phase.DRAWING and self._view.my_role is Role.SPY)
                or (phase is Phase.SPY_ACTION and self._view.reference is None)
                or (phase in (Phase.VOTING, Phase.SPY_GUESS))
            ),
            must_guess=False,
            can_next_round=phase is Phase.ROUND_END and self._view.is_owner,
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
        self._unacknowledged_drawings.clear()
        self._pending_votes.clear()
        reason = GameOverReason.HOST_LEFT
        return [
            *self._update(game_over=reason.value, can_start=False, drawing_pending=None),
            GameOver(reason),
        ]

    # ------------------------------------------------------------------ 工具

    def _joined(self) -> bool:
        return any(p.id == self._me for p in self._view.players)

    def _send(self, kind: MessageType, payload: Mapping[str, Any]) -> Unicast:
        return Unicast(to=self._server, message_type=kind, payload=payload)

    def _update(self, *, errors: tuple[str, ...] = (), **changes: Any) -> list[Effect]:
        """套用伺服器給的新狀態；同時清掉上一個操作留下的錯誤提示。"""
        self._view = replace(self._view, errors=errors, **changes)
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
