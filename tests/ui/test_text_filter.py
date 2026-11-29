import pytest

from pretend2paint.ui.text_filter import (
    HIDDEN_TEXT,
    MAX_GUESS_LENGTH,
    guess_error,
    has_profanity,
    safe_display,
)


@pytest.mark.parametrize(
    "text",
    ["你媽", "我的雞雞", "靠 北", "靠．北", "幹", "Fuck you", "ＦＵＣＫ", "他媽的西瓜", "shit!"],
)
def test_profanity_is_blocked(text: str) -> None:
    assert has_profanity(text)
    assert guess_error(text) == "請不要輸入不當內容"
    assert safe_display(text) == HIDDEN_TEXT


@pytest.mark.parametrize(
    "text",
    [
        "西瓜",
        "摩托車",
        "機車",
        "樹幹",
        "幹部",
        "體操",
        "靠墊",
        "媽媽的手",
        "雞",
        "grass",
        "Moby Dickens",
    ],
)
def test_normal_words_are_allowed(text: str) -> None:
    assert not has_profanity(text)
    assert guess_error(text) is None
    assert safe_display(text) == text


def test_length_limit() -> None:
    assert guess_error("瓜" * MAX_GUESS_LENGTH) is None
    assert guess_error(f"  {'瓜' * MAX_GUESS_LENGTH}  ") is None
    assert guess_error("瓜" * 21) == "最多 20 個字（目前 21 個字）"
    assert safe_display("瓜" * 30) == "瓜" * MAX_GUESS_LENGTH + "…"


def test_empty_has_no_error_message() -> None:
    assert guess_error("") is None
