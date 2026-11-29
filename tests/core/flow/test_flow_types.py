import dataclasses
import json
from dataclasses import FrozenInstanceError

import pytest

from pretend2paint.common.types import BLANK_DRAWING, Drawing, Phase, Stroke
from pretend2paint.core.flow import (
    BROADCASTABLE_MESSAGES,
    SECRET_MESSAGES,
    Broadcast,
    CastVote,
    Direction,
    MessageReceived,
    MessageType,
    NextRound,
    PayloadError,
    PlayerView,
    RoundSummary,
    TimerId,
    TimerKind,
    Unicast,
    UpdateConfig,
    VoteState,
    drawing_from_payload,
    drawing_to_payload,
)

SAMPLE = Drawing(
    (
        Stroke("#FF0000", 0.01, ((0.0, 0.0), (0.5, 0.5))),
        Stroke("#00ff00", 0.02, ((1.0, 1.0),)),
    )
)


# ---- messages ----


def test_every_message_has_a_direction() -> None:
    to_server = {m for m in MessageType if m.direction is Direction.TO_SERVER}
    assert to_server == {
        MessageType.JOIN_ROOM,
        MessageType.UPDATE_CONFIG,
        MessageType.START_GAME,
        MessageType.CANVAS_SNAPSHOT,
        MessageType.REVIEW_FLAG,
        MessageType.VOTE,
        MessageType.SPY_GUESS,
        MessageType.NEXT_ROUND,
    }


def test_secret_messages_are_server_to_player() -> None:
    assert all(m.direction is Direction.TO_PLAYER for m in SECRET_MESSAGES)


@pytest.mark.parametrize("secret", sorted(SECRET_MESSAGES))
def test_secret_message_cannot_be_broadcast(secret: MessageType) -> None:
    with pytest.raises(ValueError):
        Broadcast(secret, {})
    Unicast("p1", secret, {})  # 單播可以


def test_public_message_can_be_broadcast() -> None:
    Broadcast(MessageType.REVEAL_ALL, {"attempt_id": 1})


# ---- timers ----


def test_timer_ids_compare_by_value() -> None:
    a = TimerId(1, 3, Phase.REVIEW, TimerKind.REVIEW_ITEM, step=2)
    assert a == TimerId(1, 3, Phase.REVIEW, TimerKind.REVIEW_ITEM, step=2)
    assert a != TimerId(2, 3, Phase.REVIEW, TimerKind.REVIEW_ITEM, step=2)


# ---- events / views ----


def test_cast_vote_none_means_abstain() -> None:
    assert CastVote(None).label is None


def test_default_player_view_is_lobby_and_cannot_vote() -> None:
    view = PlayerView()
    assert view.phase is Phase.LOBBY
    assert view.vote_state is VoteState.NOT_ELIGIBLE
    assert view.snapshot_round is None


def test_views_are_immutable() -> None:
    with pytest.raises(FrozenInstanceError):
        PlayerView().phase = Phase.DEAL  # type: ignore[misc]


# ---- drawing codec ----


def test_drawing_round_trip_through_json() -> None:
    text = json.dumps(drawing_to_payload(SAMPLE))
    assert drawing_from_payload(json.loads(text)) == SAMPLE


def test_blank_drawing_round_trip() -> None:
    assert drawing_from_payload(drawing_to_payload(BLANK_DRAWING)) == BLANK_DRAWING


@pytest.mark.parametrize(
    "bad",
    [
        None,
        [],
        {"strokes": "x"},
        {"strokes": [1]},
        {"strokes": [{"color": "red", "width": 0.1, "points": [[0, 0]]}]},
        {"strokes": [{"color": "#000000", "width": 0, "points": [[0, 0]]}]},
        {"strokes": [{"color": "#000000", "width": 0.1, "points": []}]},
        {"strokes": [{"color": "#000000", "width": 0.1, "points": [[0, 1.5]]}]},
        {"strokes": [{"color": "#000000", "width": 0.1, "points": [[0]]}]},
        {"strokes": [{"color": "#000000", "width": 0.1, "points": [[True, 0]]}]},
        {"strokes": [{"color": "#000000", "width": 0.1, "points": [[float("nan"), 0]]}]},
    ],
)
def test_bad_drawing_payload_rejected(bad: object) -> None:
    with pytest.raises(PayloadError):
        drawing_from_payload(bad)


def test_too_many_points_rejected() -> None:
    big = {"strokes": [{"color": "#000000", "width": 0.1, "points": [[0.5, 0.5]] * 5001}]}
    with pytest.raises(PayloadError):
        drawing_from_payload(big)


# ---- review fixes（PR #16 B 的意見）----


@pytest.mark.parametrize(
    "bad",
    [
        {"strokes": [{"color": "#000000", "width": 0.1, "points": [[10**400, 0]]}]},
        {"strokes": [{"color": "#000000", "width": 10**400, "points": [[0, 0]]}]},
        {"strokes": [{"color": "#123456\n", "width": 0.1, "points": [[0, 0]]}]},
    ],
)
def test_huge_int_and_trailing_newline_rejected(bad: object) -> None:
    with pytest.raises(PayloadError):
        drawing_from_payload(bad)


@pytest.mark.parametrize(
    "player_only", [m for m in MessageType if m.direction is Direction.TO_SERVER]
)
def test_player_to_server_message_cannot_be_broadcast(player_only: MessageType) -> None:
    with pytest.raises(ValueError):
        Broadcast(player_only, {})


def test_broadcast_whitelist_has_no_secret_and_no_to_server() -> None:
    assert not (BROADCASTABLE_MESSAGES & SECRET_MESSAGES)
    assert all(m.direction is Direction.TO_PLAYER for m in BROADCASTABLE_MESSAGES)


def test_effect_and_event_payloads_are_snapshots() -> None:
    source = {"items": [1, 2], "nested": {"a": 1}}
    uni = Unicast("p1", MessageType.ROOM_STATE, source)
    bro = Broadcast(MessageType.ROOM_STATE, source)
    msg = MessageReceived("p1", MessageType.VOTE, source)
    cfg = UpdateConfig(source)
    source["items"].append(3)
    source["nested"]["a"] = 99
    for payload in (uni.payload, bro.payload, msg.payload, cfg.settings):
        assert payload == {"items": [1, 2], "nested": {"a": 1}}
    json.dumps(bro.payload)  # 仍然是一般 dict，可以直接序列化


def test_view_snapshots_do_not_follow_source() -> None:
    settings = {"rounds": 5}
    deltas = {"p1": 8}
    view = PlayerView(settings=settings)
    summary = RoundSummary("scored", deltas, {}, deltas)
    settings["rounds"] = 99
    deltas["p1"] = -100
    assert view.settings == {"rounds": 5}
    assert summary.normal_delta == {"p1": 8}
    with pytest.raises(TypeError):
        summary.total_delta["p1"] = 0  # type: ignore[index]


def test_next_round_is_player_to_server() -> None:
    assert MessageType.NEXT_ROUND.direction is Direction.TO_SERVER
    assert NextRound() == NextRound()


def test_view_settings_are_frozen_all_the_way_down() -> None:
    """UI 改不到巢狀設定，也不會影響其他人持有的同一份 view（#16 B 的審查）。"""
    view = PlayerView(settings={"rounds": 5, "phase_seconds": {"drawing": 30.0}, "order": [1, 2]})
    with pytest.raises(TypeError):
        view.settings["phase_seconds"]["drawing"] = 99  # type: ignore[index]
    assert view.settings["order"] == (1, 2)
    updated = dataclasses.replace(view, phase=Phase.DEAL)
    assert updated.phase is Phase.DEAL
    assert updated.settings["phase_seconds"]["drawing"] == 30.0
    assert view.phase is Phase.LOBBY
