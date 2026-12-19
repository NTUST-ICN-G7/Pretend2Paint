import dataclasses

import pytest

from pretend2paint.common.app import (
    AppError,
    CreateRoom,
    EnterRoom,
    RoomEntered,
    RoomLeft,
    RoomListing,
    RoomsUpdated,
)
from pretend2paint.common.types import Drawing, Phase, Role, Stroke
from pretend2paint.core.flow import PlayerView, StartGame, SubmitDrawing, ViewChanged
from pretend2paint.core.flow.drawing_codec import drawing_from_payload, drawing_to_payload
from pretend2paint.ui.app_logic import (
    AppState,
    EventAdapter,
    RoomChoice,
    Screen,
    command_from_event,
    drawing_from_canvas,
    drawing_to_canvas,
    room_choices,
    room_code,
    room_lines,
    screen_for,
    waiting_text,
)

ENTERED = RoomEntered("host-1", "me", False, ())
ROOMS = (
    RoomListing("abcd1234", "小明的房間", True, 2, "10.0.0.1"),
    RoomListing("abff5678", "小華的房間", False, 5, "10.0.0.2"),
)


@pytest.mark.parametrize(
    ("phase", "role", "expected"),
    [
        (Phase.LOBBY, None, Screen.LOBBY),
        (Phase.DEAL, Role.CIVILIAN, Screen.ROLE),
        (Phase.DEAL, None, Screen.WAITING),
        (Phase.DRAWING, Role.CIVILIAN, Screen.DRAWING),
        (Phase.DRAWING, Role.SPY, Screen.WAITING),
        (Phase.DRAWING, None, Screen.WAITING),
        (Phase.SPY_ACTION, Role.SPY, Screen.SPY_DRAWING),
        (Phase.SPY_ACTION, Role.CIVILIAN, Screen.WAITING),
        (Phase.REVIEW, Role.CIVILIAN, Screen.WAITING),
        (Phase.VOTING, Role.SPY, Screen.VOTING),
        (Phase.SPY_GUESS, Role.CIVILIAN, Screen.SPY_GUESS),
        (Phase.REVEAL, Role.SPY, Screen.RESULT),
        (Phase.ROUND_END, Role.SPY, Screen.RESULT),
    ],
)
def test_screen_for_phase(phase, role, expected) -> None:
    text = None if role is None else "題目"
    assert screen_for(PlayerView(phase=phase, my_role=role, my_text=text), True) is expected


def test_every_phase_has_a_screen() -> None:
    for phase in Phase:
        assert isinstance(screen_for(PlayerView(phase=phase), True), Screen)


def test_game_over_shows_result_from_any_phase() -> None:
    view = PlayerView(phase=Phase.DRAWING, my_role=Role.CIVILIAN, game_over="host_left")
    assert screen_for(view, True) is Screen.RESULT


def test_room_lifecycle() -> None:
    state = AppState()
    assert state.screen is Screen.LANDING
    state.apply(RoomsUpdated(ROOMS))
    state.apply(ENTERED)
    assert state.screen is Screen.WAITING
    state.apply(ViewChanged(PlayerView(errors=("暱稱重複",))))
    assert (state.screen, state.error, state.host_id) == (Screen.LOBBY, "暱稱重複", "host-1")
    state.apply(ViewChanged(PlayerView()))
    assert state.error == ""
    state.apply(AppError("連不上"))
    assert state.error == "連不上"
    state.apply(RoomLeft())
    state.apply(ViewChanged(PlayerView(phase=Phase.VOTING)))  # 離開後才到的舊畫面
    assert (state.screen, state.view) == (Screen.LANDING, None)


def test_unknown_event_is_ignored() -> None:
    state = AppState()
    state.apply(object())
    assert state.screen is Screen.LANDING


@pytest.mark.parametrize(
    ("typed", "expected"),
    [
        ("小明的房間", EnterRoom("A", room_id="abcd1234")),
        ("abff", EnterRoom("A", room_id="abff5678")),
        ("ab", EnterRoom("A", room_id="ab")),  # 兩個都符合，交給 runtime 回報找不到
        (" 192.168.1.5 ", EnterRoom("A", address="192.168.1.5")),
        ("192.168.1.5:50505", EnterRoom("A", address="192.168.1.5:50505")),
        ("12345678", EnterRoom("A", room_id="12345678")),  # 純數字的 ID 不是 IP
    ],
)
def test_join_target(typed, expected) -> None:
    event = {"event": "JOIN_ROOM", "payload": {"player_name": "A", "room_id": typed}}
    assert command_from_event(event, ROOMS) == expected


def test_room_code_is_four_digits_and_joins() -> None:
    codes = [room_code(f"peer-{n}") for n in range(3000)]
    assert all(len(code) == 4 and code.isdigit() for code in codes)
    assert len(set(codes)) > 2000  # 分散，不會大家都一樣
    for room in ROOMS:
        code = room_code(room.room_id)
        assert any(code in line for line in room_lines(ROOMS))
        event = {"event": "JOIN_ROOM", "payload": {"player_name": "A", "room_id": f" {code} "}}
        assert command_from_event(event, ROOMS) == EnterRoom("A", room_id=room.room_id)


def test_room_code_is_stable() -> None:
    # 換算方式改了，不同版本的玩家會看到不同房號。
    assert room_code("abcd1234") == "6936"


def test_same_code_twice_does_not_pick_one() -> None:
    clash = (ROOMS[0], dataclasses.replace(ROOMS[0], name="另一間"))
    code = room_code(ROOMS[0].room_id)
    event = {"event": "JOIN_ROOM", "payload": {"player_name": "A", "room_id": code}}
    assert command_from_event(event, clash) == EnterRoom("A", room_id=code)


def test_create_and_start_go_through_adapter() -> None:
    sent = []
    adapter = EventAdapter(sent.append, AppState())
    adapter.put({"event": "CREATE_ROOM", "payload": {"player_name": "小明"}})
    adapter.put({"event": "START_GAME", "payload": {}})
    assert sent == [CreateRoom("小明的房間", "小明"), StartGame()]
    with pytest.raises(ValueError):
        adapter.put({"event": "???", "payload": {}})


def _canvas(*points, width=4):
    stroke = {"color": "#111827", "width": width, "points": [list(p) for p in points]}
    return {"image": "png", "width": 200, "height": 100, "strokes": [stroke]}


def test_drawing_becomes_core_drawing() -> None:
    event = {"event": "SUBMIT_DRAWING", "payload": {"drawing_data": _canvas((0, 0), (100, 50))}}
    command = command_from_event(event, ())
    assert command == SubmitDrawing(Drawing((Stroke("#111827", 0.02, ((0.0, 0.0), (0.5, 0.5))),)))


def test_huge_or_out_of_range_drawing_is_accepted_by_core() -> None:
    data = _canvas(*[(i % 200, i % 100) for i in range(20000)], (999, -5), width=900)
    data["strokes"] *= 3
    data["strokes"].append({"color": "#000000", "width": 1, "points": []})
    drawing = drawing_from_canvas(data)
    assert drawing_from_payload(drawing_to_payload(drawing)) == drawing
    assert drawing.strokes[0].points[-1] == (1.0, 0.0)


def test_many_tiny_strokes_are_accepted_by_core() -> None:
    data = _canvas((1, 1))
    data["strokes"] *= 900
    drawing = drawing_from_canvas(data)
    assert drawing_from_payload(drawing_to_payload(drawing)) == drawing


def test_reference_round_trip() -> None:
    drawing = Drawing((Stroke("#ff0000", 0.01, ((0.25, 0.5), (0.75, 1.0))),))
    assert drawing_from_canvas(drawing_to_canvas(drawing)) == drawing


def test_view_is_replaceable() -> None:
    state = AppState()
    state.apply(ENTERED)
    view = PlayerView(phase=Phase.DRAWING, my_role=Role.CIVILIAN, my_text="西瓜")
    state.apply(ViewChanged(view))
    assert state.screen is Screen.DRAWING
    state.apply(ViewChanged(dataclasses.replace(view, waiting=True)))
    assert state.screen is Screen.WAITING


def test_waiting_text_keeps_showing_the_players_word():
    spy = PlayerView(phase=Phase.DRAWING, my_role=Role.SPY, my_text="黃色的水果")
    assert "你的提示：黃色的水果" in waiting_text(spy)
    civilian = PlayerView(phase=Phase.SPY_ACTION, my_role=Role.CIVILIAN, my_text="香蕉")
    assert "你的題目：香蕉" in waiting_text(civilian)
    assert "：" not in waiting_text(PlayerView(phase=Phase.DEAL))


def test_room_choices_put_open_rooms_first():
    rooms = (
        RoomListing("aaa", "滿了", False, 4, "10.0.0.1"),
        RoomListing("bbb", "小美的房間", True, 2, "10.0.0.2"),
    )
    choices = room_choices(rooms)
    assert [c.name for c in choices] == ["小美的房間", "滿了"]
    assert choices[0] == RoomChoice(room_code("bbb"), "小美的房間", 2, True)
