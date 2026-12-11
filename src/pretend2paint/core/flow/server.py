"""GameServer：自動遊戲伺服器（權威狀態機）。DESIGN.md 第 6.3 節。

只在開房者那台建立，保存所有秘密。輸入事件、輸出 Effect，本身不做任何 I/O。
開房者自己的操作也是經過他的 PlayerEngine 變成 MessageReceived 才進來，沒有捷徑。

隔離整合使用 v6 候選結算。公開前的兩種畫廊預設關閉。
"""

import logging
import random
import unicodedata
from dataclasses import replace
from typing import Any

from pretend2paint.common.types import Drawing, Phase, PlayerId
from pretend2paint.core import rules
from pretend2paint.core.flow.drawing_codec import (
    PayloadError,
    drawing_from_payload,
    drawing_to_payload,
)
from pretend2paint.core.flow.effects import (
    Broadcast,
    CancelTimer,
    Effect,
    Rejected,
    RejectReason,
    StartTimer,
    Unicast,
)
from pretend2paint.core.flow.events import (
    Event,
    MessageReceived,
    PeerJoined,
    PeerLeft,
    TimerFired,
)
from pretend2paint.core.flow.messages import Direction, MessageType
from pretend2paint.core.flow.settings import MAX_PLAYERS, MIN_PLAYERS, LobbySettings
from pretend2paint.core.flow.timers import TimerId, TimerKind
from pretend2paint.core.part_b import choose_spy as choose_weighted_spy
from pretend2paint.core.rules import demo

MAX_NICKNAME_LENGTH = 16
logger = logging.getLogger(__name__)


PLAYTEST_SCORES = demo.ScoreRules(
    civilian_hit=2,
    civilian_hit_spy_lost=3,
    civilian_per_extra_player=0,
    spy_escape=5,
    spy_caught_guess_right=3,
    spy_caught_guess_wrong=0,
    spy_tie_right=4,
    spy_tie_wrong=1,
)
"""試玩用分數：拉近一般玩家和間諜的差距，不隨人數放大（原本 Core B 的暫定值差太多）。"""

EARLY_STEP = 1
"""畫圖階段提早結束時計時器的 step，和原本的計時器區分。"""


class GameServer:
    """自動遊戲伺服器。"""

    def __init__(
        self,
        owner_id: PlayerId,
        rng: random.Random,
        settings: LobbySettings | None = None,
        *,
        words: rules.WordBank | None = None,
        protocol_version: int | None = None,
        galleries: bool = False,
    ) -> None:
        self._galleries = galleries
        """開房者用 --full-round 啟動時才送投票與猜詞畫廊（DESIGN §2.4 尚待組長核准）。"""
        self._protocol_version = protocol_version
        self._last_req: dict[PlayerId, int] = {}
        self._action_receipts: dict[PlayerId, dict[str, Any]] = {}
        self._owner = owner_id
        self._rng = rng
        self._words = words
        self._used: set[str] = set()
        self._card: rules.WordCard | None = None
        self._spy: PlayerId | None = None
        self._state: demo.MatchState | None = None
        self._ended = False
        self._drawings: dict[PlayerId, Drawing] = {}
        self._ballots: dict[PlayerId, PlayerId | None] = {}
        self._timer: TimerId | None = None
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
            case TimerFired(timer=timer) if timer == self._timer:
                self._timer = None
                return self._advance()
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
        if kind is MessageType.CANVAS_SNAPSHOT:
            return self._on_canvas_snapshot(msg)
        if kind is MessageType.VOTE and msg.payload.get("req") is not None:
            return self._on_vote_with_receipt(msg)
        if self._state is not None and not self._ended:
            if not self._is_current_attempt(msg):
                return [_reject(msg, RejectReason.BAD_PAYLOAD, "stale attempt")]
            req = msg.payload.get("req")
            if req is not None:
                if type(req) is not int or req <= self._last_req.get(msg.sender, 0):
                    return [_reject(msg, RejectReason.BAD_PAYLOAD, "stale request")]
                self._last_req[msg.sender] = req
                self._action_receipts.pop(msg.sender, None)
            return self._action(msg)
        return [_reject(msg, RejectReason.WRONG_PHASE)]

    def _is_current_attempt(self, msg: MessageReceived) -> bool:
        attempt = msg.payload.get("attempt_id")
        return (
            self._match_id is not None
            and msg.payload.get("match_id") == self._match_id
            and type(attempt) is int
            and attempt == self._attempt_id
        )

    # ------------------------------------------------------------------ 大廳

    def _on_join(self, msg: MessageReceived) -> list[Effect]:
        if self._protocol_version is not None and (
            type(msg.payload.get("protocol_version")) is not int
            or msg.payload["protocol_version"] != self._protocol_version
        ):
            return [_reject(msg, RejectReason.BAD_PAYLOAD, "協定版本不同")]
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
        effects: list[Effect] = [self._room_state(), self._round_state()]
        if self._words is None:
            return effects
        self._state = demo.MatchState(
            self._match_id,
            rules.RoundProgress(self._settings.rounds),
            dict.fromkeys(self._players, 0),
        )
        return [effects[0], *self._begin()]

    def _begin(self) -> list[Effect]:
        players = tuple(self._players)
        self._state = self._state.begin_attempt(players)
        self._attempt_id = self._state.progress.current_attempt_id
        self._round_no = self._state.progress.completed_rounds + 1
        self._action_receipts.clear()
        self._drawings = {}
        self._ballots = {}
        self._spy = choose_weighted_spy(
            players, self._rng, {pid: self._state.spy_history.get(pid, 0) for pid in players}
        )
        effects = self._enter(Phase.DEAL)
        previous = self._card.answer if self._card is not None else None
        self._card = self._words.draw(self._rng, self._used, last_answer=previous)
        for pid, deal in rules.deal_words(players, self._spy, self._card).items():
            effects.append(
                Unicast(
                    pid,
                    MessageType.DEAL_WORD,
                    {
                        "match_id": self._match_id,
                        "attempt_id": self._attempt_id,
                        "role": deal.role.value,
                        "text": deal.text,
                    },
                )
            )
        return effects

    def _identity(self):
        return {"match_id": self._match_id, "attempt_id": self._attempt_id}

    def _enter(self, phase: Phase) -> list[Effect]:
        effects = [CancelTimer(self._timer)] if self._timer else []
        self._phase = phase
        self._timer = None
        effects.append(self._round_state())
        if phase in self._settings.phase_seconds:
            drawing = phase in (Phase.DRAWING, Phase.SPY_ACTION)
            kind = TimerKind.SUBMIT_CLOSE if drawing else TimerKind.PHASE_END
            self._timer = TimerId(self._attempt_id, self._attempt_id, phase, kind)
            delay = self._settings.phase_seconds[phase]
            effects.append(
                StartTimer(
                    self._timer, delay + (self._settings.submit_grace_seconds if drawing else 0)
                )
            )
        return effects

    def _advance(self) -> list[Effect]:
        if self._phase is Phase.DEAL:
            return self._enter(Phase.DRAWING)
        if self._phase is Phase.DRAWING:
            civilians = tuple(pid for pid in self._players if pid != self._spy)
            self._drawings = rules.complete_drawings(civilians, self._drawings)
            self._safe = demo.pick_reference(civilians, self._rng)
            return [
                *self._enter(Phase.SPY_ACTION),
                Unicast(
                    self._spy,
                    MessageType.SPY_REFERENCE,
                    {**self._identity(), "drawing": drawing_to_payload(self._drawings[self._safe])},
                ),
            ]
        if self._phase is Phase.SPY_ACTION:
            self._drawings = rules.complete_drawings(tuple(self._players), self._drawings)
            if not self._gallery_permitted():
                return []
            self._ids = demo.build_anonymity_map({pid: pid for pid in self._players}, self._rng)
            items = self._gallery_items()
            return [
                *self._enter(Phase.VOTING),
                *(
                    Unicast(
                        pid,
                        MessageType.GALLERY,
                        {
                            **self._identity(),
                            "items": items,
                            "safe_label": self._ids.drawing_labels[self._safe],
                            "options": list(self._options(pid)),
                        },
                    )
                    for pid in self._players
                    if pid != self._spy
                ),
            ]
        if self._phase is Phase.VOTING:
            return self._end_vote()
        if self._phase is Phase.SPY_GUESS:
            return self._settle(None)
        if self._phase is Phase.REVEAL:
            effects = self._enter(Phase.ROUND_END)
            return [*effects, *self._maybe_finish()]
        return []

    def _gallery_permitted(self) -> bool:
        """DESIGN §2.4 的兩種畫廊；預設關閉，等組長核准。"""
        return self._galleries

    def _gallery_items(self):
        return [
            {
                "label": item.label,
                "drawing": drawing_to_payload(
                    self._drawings[self._ids.drawing_id_for_label(item.label)]
                ),
            }
            for item in self._ids.public_gallery()
        ]

    def _options(self, voter):
        return demo.vote_options(
            self._ids, voter=voter, spy=self._spy, reference_drawing=self._safe
        )

    def _on_canvas_snapshot(self, msg: MessageReceived) -> list[Effect]:
        pid, payload = msg.sender, msg.payload
        req = payload.get("req")
        last_req = self._last_req.get(pid, 0)
        if not self._is_current_attempt(msg) or type(req) is not int or req < 1 or req < last_req:
            logger.debug("drop canvas snapshot from %s: invalid or stale request", pid)
            return []
        if req == last_req:
            return self._replay_receipt(msg)

        reason = self._submit_drawing(msg)
        early = reason is None and self._everyone_drew()
        effects: list[Effect] = [self._remember_receipt(msg, req, reason)]
        if early:
            effects.extend(self._shorten_drawing_timer())
        return effects

    def _replay_receipt(self, msg: MessageReceived) -> list[Effect]:
        receipt = self._action_receipts.get(msg.sender)
        if receipt is None or receipt["action"] != msg.message_type.value:
            return []
        return [Unicast(msg.sender, MessageType.ACTION_RESULT, receipt)]

    def _remember_receipt(
        self, msg: MessageReceived, req: int, reason: RejectReason | None
    ) -> Unicast:
        # The caller's pending request holds any private ballot. The wire never echoes it.
        receipt = {
            "req": req,
            "action": msg.message_type.value,
            "accepted": reason is None,
            "reason": reason.value if reason is not None else None,
            "attempt_id": self._attempt_id,
        }
        self._last_req[msg.sender] = req
        self._action_receipts[msg.sender] = receipt
        return Unicast(msg.sender, MessageType.ACTION_RESULT, receipt)

    def _on_vote_with_receipt(self, msg: MessageReceived) -> list[Effect]:
        req = msg.payload["req"]
        last_req = self._last_req.get(msg.sender, 0)
        if not self._is_current_attempt(msg) or type(req) is not int or req < 1 or req < last_req:
            return []
        if req == last_req:
            return self._replay_receipt(msg)
        effects = (
            self._action(msg)
            if self._state is not None and not self._ended
            else [_reject(msg, RejectReason.WRONG_PHASE)]
        )
        reason = effects[0].reason if effects and isinstance(effects[0], Rejected) else None
        # The last vote can also end the phase. Queue the private receipt before that sync.
        return [self._remember_receipt(msg, req, reason), *effects]

    def _shorten_drawing_timer(self) -> list[Effect]:
        """該交的人都交了：倒數縮短成寬限秒數，期間重交仍以最後一次為準（試玩：減少空等）。"""
        old = self._timer
        if old is None or old.step == EARLY_STEP:
            return []
        self._timer = replace(old, step=EARLY_STEP)
        return [CancelTimer(old), StartTimer(self._timer, self._settings.submit_grace_seconds)]

    def _everyone_drew(self) -> bool:
        """這個畫圖階段該交畫的人是不是都交了。"""
        if self._phase is Phase.DRAWING:
            artists = {pid for pid in self._players if pid != self._spy}
        elif self._phase is Phase.SPY_ACTION:
            artists = {self._spy}
        else:
            return False
        return artists <= self._drawings.keys()

    def _submit_drawing(self, msg: MessageReceived) -> RejectReason | None:
        pid = msg.sender
        if (
            self._ended
            or self._timer is None
            or self._phase is not (Phase.SPY_ACTION if pid == self._spy else Phase.DRAWING)
        ):
            return RejectReason.WRONG_PHASE
        try:
            self._drawings[pid] = drawing_from_payload(msg.payload.get("drawing"))
        except PayloadError:
            return RejectReason.BAD_PAYLOAD
        return None

    def _action(self, msg: MessageReceived) -> list[Effect]:
        kind, pid, payload = msg.message_type, msg.sender, msg.payload
        if kind is MessageType.VOTE and self._phase is Phase.VOTING and pid != self._spy:
            if pid in self._ballots or "label" not in payload:
                return [_reject(msg, RejectReason.BAD_PAYLOAD)]
            label = payload["label"]
            if label is not None and label not in self._options(pid):
                return [_reject(msg, RejectReason.BAD_PAYLOAD)]
            self._ballots[pid] = None if label is None else self._ids.author_for_label(label)
            return self._end_vote() if len(self._ballots) == len(self._players) - 1 else []
        if kind is MessageType.SPY_GUESS and self._phase is Phase.SPY_GUESS and pid == self._spy:
            text = payload.get("text")
            if not isinstance(text, str) or not text.strip() or len(text.strip()) > 20:
                return [_reject(msg, RejectReason.BAD_PAYLOAD)]
            return self._settle(text)
        if kind is MessageType.NEXT_ROUND and self._phase is Phase.ROUND_END:
            return self._begin() if pid == self._owner else [_reject(msg, RejectReason.NOT_OWNER)]
        return [_reject(msg, RejectReason.WRONG_PHASE)]

    def _end_vote(self):
        self._vote = demo.resolve_ballots(
            tuple(self._players), self._spy, self._safe, self._ballots
        )
        effects = [
            Broadcast(
                MessageType.VOTE_RESULT, {**self._identity(), "status": self._vote.status.value}
            )
        ]
        if demo.guess_required(self._vote):
            return [
                *effects,
                *self._enter(Phase.SPY_GUESS),
                Unicast(
                    self._spy,
                    MessageType.SPY_GALLERY,
                    {**self._identity(), "items": self._gallery_items()},
                ),
            ]
        return [*effects, *self._settle(None)]

    def _settle(self, guess):
        correct = (
            rules.is_correct_guess(guess, self._card) if demo.guess_required(self._vote) else None
        )
        result = demo.settle_round(
            state=self._state,
            **self._identity(),
            spy=self._spy,
            safe_author=self._safe,
            ballots=self._ballots,
            guess_correct=correct,
            rules=PLAYTEST_SCORES,
        )
        outcome = {
            demo.VoteStatus.SPY_CAUGHT: "caught",
            demo.VoteStatus.SPY_ESCAPED: "escaped",
            demo.VoteStatus.TIE: "tie",
        }[self._vote.status]
        drawings = []
        for item in self._gallery_items():
            author = self._ids.author_for_label(item["label"])
            drawings.append(
                {
                    "drawing_index": int(item["label"][1:]),
                    "author_name": self._players[author],
                    "drawing": item["drawing"],
                    "marked": author == self._safe,
                    "flagged": False,
                    "votes": sum(target == author for target in self._ballots.values()),
                }
            )
        return self._publish(
            result,
            outcome=outcome,
            spy=self._spy,
            answer=self._card.answer,
            hint=self._card.hint,
            spy_guess=guess,
            guess_correct=correct,
            drawings=drawings,
            void_reason=None,
        )

    def _publish(self, result, **details):
        self._state = result.state
        packet = {
            **self._identity(),
            **details,
            "deltas": dict(result.delta),
            "completed_rounds": self._state.progress.completed_rounds,
            "scores": dict(self._state.scores),
        }
        return [*self._enter(Phase.REVEAL), Broadcast(MessageType.ROUND_RESULT, packet)]

    def _maybe_finish(self):
        if self._ended:
            return []
        if not self._state.progress.finished and len(self._players) >= MIN_PLAYERS:
            return []
        self._ended = True
        board = {pid: self._state.scores[pid] for pid in self._players}
        ranking = [
            {"player_id": pid, "score": score, "rank": rank}
            for pid, score, rank in rules.rank_with_ties(board)
        ]
        return [
            Broadcast(
                MessageType.GAME_OVER,
                {
                    "reason": "finished" if self._state.progress.finished else "not_enough_players",
                    "ranking": ranking,
                },
            )
        ]

    def _on_peer_left(self, player: PlayerId) -> list[Effect]:
        if player not in self._players or self._ended:
            return []
        if self._phase is Phase.LOBBY:
            del self._players[player]
            return [self._room_state()]
        if self._state is None:
            return []
        self._last_req.pop(player, None)
        self._action_receipts.pop(player, None)
        effects = []
        if self._state.players:
            result = demo.settle_void_disconnect(state=self._state, **self._identity())
            effects = self._publish(
                result,
                outcome="void",
                spy=None,
                answer=None,
                void_reason="disconnect",
                removed_players=[player],
            )
        del self._players[player]
        effects.append(self._room_state())
        if self._phase is Phase.ROUND_END:
            effects.extend(self._maybe_finish())
        return effects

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
