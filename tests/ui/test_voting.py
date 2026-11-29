from types import SimpleNamespace as NS

from pretend2paint.ui.voting import (
    ABSTAINED_MESSAGE,
    PROMPT_MESSAGE,
    REVEAL_MESSAGE,
    SPY_MESSAGE,
    SUBMITTED_MESSAGE,
    VOTED_MESSAGE,
    WAITING_MESSAGE,
    VoteSelection,
    display_label,
    voting_model,
)


def gallery(*labels: str) -> tuple[NS, ...]:
    """假的 GalleryItem：只有編號與畫作，沒有作者。"""
    return tuple(NS(label=label, drawing=NS(strokes=())) for label in labels)


def view(**overrides: object) -> NS:
    """預設的投票階段 PlayerView：4 人、D2 是參考圖、間諜不是自己。"""
    base: dict[str, object] = {
        "phase": "voting",
        "attempt_id": 1,
        "gallery": gallery("D1", "D2", "D3", "D4"),
        "safe_label": "D2",
        "vote_options": frozenset({"D1", "D3", "D4"}),
        "vote_state": "open",
        "my_vote": None,
        "my_role": "civilian",
    }
    base.update(overrides)
    return NS(**base)


def test_civilian_sees_anonymous_gallery_in_core_order() -> None:
    model = voting_model(view())

    assert model.show_gallery
    assert model.can_vote
    assert [item.label for item in model.items] == ["D1", "D2", "D3", "D4"]
    # 畫廊不可外洩作者：模型上只有 label / drawing，沒有作者欄位。
    assert not hasattr(model.items[0], "author")


def test_reveal_shows_the_same_gallery_without_voting() -> None:
    reveal = voting_model(view(phase="reveal", vote_state="not_eligible", vote_options=frozenset()))
    voting = voting_model(view(phase="voting"))

    assert reveal.show_gallery
    assert not reveal.can_vote
    assert not reveal.can_submit
    assert reveal.message == REVEAL_MESSAGE
    # 兩種狀態是同一份畫廊，順序與標記都不能變。
    assert [item.label for item in reveal.items] == [item.label for item in voting.items]
    assert [item.is_safe for item in reveal.items] == [item.is_safe for item in voting.items]


def test_spy_sees_the_gallery_in_reveal_but_cannot_vote() -> None:
    model = voting_model(
        view(phase="reveal", my_role="spy", vote_state="not_eligible", vote_options=frozenset())
    )

    assert model.show_gallery
    assert not model.can_vote
    assert model.message == REVEAL_MESSAGE


def test_marked_reference_is_shown_but_not_selectable() -> None:
    model = voting_model(view())
    marked = next(item for item in model.items if item.label == "D2")

    assert marked.is_safe
    assert not marked.selectable


def test_only_vote_options_are_selectable() -> None:
    model = voting_model(view())

    assert {item.label for item in model.items if item.selectable} == {"D1", "D3", "D4"}


def test_spy_never_sees_voting_controls() -> None:
    model = voting_model(view(vote_state="not_eligible", my_role="spy"))

    assert not model.can_vote
    assert not model.can_submit
    assert model.message == SPY_MESSAGE


def test_not_eligible_without_role_is_a_generic_wait() -> None:
    model = voting_model(view(vote_state="not_eligible", my_role=None))

    assert not model.can_vote
    assert model.message == WAITING_MESSAGE


def test_open_prompts_for_a_pick() -> None:
    assert voting_model(view()).message == PROMPT_MESSAGE


def test_cannot_submit_before_picking() -> None:
    model = voting_model(view())

    assert model.can_vote
    assert not model.can_submit
    assert model.selected is None


def test_cannot_submit_the_marked_reference() -> None:
    model = voting_model(view(), selected="D2")

    assert not model.can_submit
    # 仍然顯示「已選取」，由畫面負責讓玩家看得出來不能送。
    assert model.selected == "D2"


def test_can_submit_a_selectable_label() -> None:
    model = voting_model(view(), selected="D3")

    assert model.can_submit
    assert [item.label for item in model.items if item.is_selected] == ["D3"]


def test_after_submit_controls_are_locked() -> None:
    model = voting_model(view(), selected="D3", submitted=True)

    assert not model.can_vote
    assert not model.can_submit
    assert model.message == SUBMITTED_MESSAGE


def test_voted_state_waits_for_other_players() -> None:
    model = voting_model(view(vote_state="voted", my_vote="D3"))

    assert not model.can_vote
    assert model.message == VOTED_MESSAGE


def test_abstained_state_waits_for_other_players() -> None:
    model = voting_model(view(vote_state="abstained", my_vote=None))

    assert not model.can_vote
    assert model.message == ABSTAINED_MESSAGE


def test_open_without_options_cannot_vote() -> None:
    # Core 還沒送 vote_options 時不可讓玩家亂投。
    model = voting_model(view(vote_options=frozenset()))

    assert not model.can_vote
    assert not model.can_submit


def test_missing_fields_fall_back_to_waiting() -> None:
    model = voting_model(NS())

    assert not model.show_gallery
    assert not model.can_vote
    assert model.items == ()
    assert model.message == WAITING_MESSAGE


def test_selection_resets_on_new_attempt_only() -> None:
    state = VoteSelection()
    assert state.sync(NS(attempt_id=1))
    state.selected = "D3"
    state.submitted = True

    assert not state.sync(NS(attempt_id=1))
    assert state.selected == "D3"
    assert state.submitted

    # 作廢補局沿用 round_no，但 attempt_id 一定是新的。
    assert state.sync(NS(attempt_id=2))
    assert state.selected is None
    assert not state.submitted


def test_display_label_hides_the_internal_drawing_id() -> None:
    assert display_label("D1") == "#1"
    assert display_label("D12") == "#12"
    # 認不得的格式原樣顯示，不猜。
    assert display_label("X") == "X"
    assert display_label("D") == "D"


def test_items_use_the_anonymous_display_label() -> None:
    model = voting_model(view())

    assert [item.display_label for item in model.items] == ["#1", "#2", "#3", "#4"]
    # 送給 Core 的仍然是原始編號。
    assert [item.label for item in model.items] == ["D1", "D2", "D3", "D4"]


def test_selection_adopts_the_vote_core_already_counted() -> None:
    # 重新連線或 UI 重建時，Core 已經知道自己投過哪張。
    state = VoteSelection()

    assert state.sync(NS(attempt_id=1, my_vote="D4"))
    assert state.selected == "D4"


def test_selection_is_not_overwritten_by_a_later_view() -> None:
    state = VoteSelection()
    state.sync(NS(attempt_id=1, my_vote=None))
    state.selected = "D3"

    assert not state.sync(NS(attempt_id=1, my_vote="D4"))
    assert state.selected == "D3"


def test_abstain_is_available_only_while_voting_is_open() -> None:
    assert voting_model(view()).can_abstain
    assert not voting_model(view(vote_state="not_eligible", my_role="spy")).can_abstain
    assert not voting_model(view(vote_options=frozenset())).can_abstain
    assert not voting_model(view(), submitted=True).can_abstain
    assert not voting_model(
        view(phase="reveal", vote_state="not_eligible", vote_options=frozenset())
    ).can_abstain


def test_abstain_locks_the_screen_and_clears_the_pick() -> None:
    model = voting_model(view(), selected="D3", abstained=True)

    assert not model.can_vote
    assert not model.can_submit
    assert not model.can_abstain
    assert model.selected is None
    assert model.message == ABSTAINED_MESSAGE
    assert [item.label for item in model.items if item.is_selected] == []


def test_core_reported_abstention_waits_for_other_players() -> None:
    model = voting_model(view(vote_state="abstained", my_vote=None))

    assert not model.can_vote
    assert model.message == ABSTAINED_MESSAGE


def test_vote_selection_abstain_locks_and_resets_on_new_attempt() -> None:
    state = VoteSelection()
    state.sync(NS(attempt_id=1))
    state.selected = "D3"
    state.abstain()

    assert state.selected is None
    assert state.submitted and state.abstained
    assert not state.sync(NS(attempt_id=1))
    assert state.abstained
    assert state.sync(NS(attempt_id=2))
    assert not state.abstained and not state.submitted
