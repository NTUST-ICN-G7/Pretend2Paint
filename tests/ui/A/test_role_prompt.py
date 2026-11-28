import pytest

from pretend2paint.common.types import Role
from pretend2paint.ui.A._presentation import _build_role_prompt_view


def test_civilian_view_contains_answer_only() -> None:
    view = _build_role_prompt_view(Role.CIVILIAN, answer="西瓜")

    assert view.role_label == "一般玩家"
    assert view.prompt_label == "答案"
    assert view.prompt_text == "西瓜"
    assert not hasattr(view, "hint")


def test_spy_view_contains_hint_only() -> None:
    view = _build_role_prompt_view(Role.SPY, hint="兩個字的水果")

    assert view.role_label == "間諜"
    assert view.prompt_label == "提示"
    assert view.prompt_text == "兩個字的水果"
    assert not hasattr(view, "answer")


@pytest.mark.parametrize(
    ("role", "answer", "hint"),
    [
        (Role.CIVILIAN, None, None),
        (Role.CIVILIAN, "西瓜", "兩個字的水果"),
        (Role.SPY, None, None),
        (Role.SPY, "西瓜", "兩個字的水果"),
        (Role.CIVILIAN, None, "兩個字的水果"),
        (Role.SPY, "西瓜", None),
    ],
)
def test_role_view_rejects_missing_or_other_role_content(
    role: Role,
    answer: str | None,
    hint: str | None,
) -> None:
    with pytest.raises(ValueError):
        _build_role_prompt_view(role, answer=answer, hint=hint)
