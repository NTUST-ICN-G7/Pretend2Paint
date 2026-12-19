import pytest

pytest.importorskip("tkinter")  # CI 沒有 tkinter；有的電腦照常跑

from pretend2paint.ui.waiting_screen import split_waiting_text  # noqa: E402


def test_split_waiting_text_separates_the_players_word():
    text = "已交出畫作，等待其他玩家……\n\n你的題目：長頸鹿"
    assert split_waiting_text(text) == ("已交出畫作，等待其他玩家……", "你的題目", "長頸鹿")


def test_split_waiting_text_without_word_keeps_the_message():
    assert split_waiting_text("連線中……") == ("連線中……", None, None)


def test_split_waiting_text_keeps_colons_in_the_word():
    assert split_waiting_text("等待\n\n你的提示：兩個字：水果")[2] == "兩個字：水果"
