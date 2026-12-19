import ast
import re
from pathlib import Path

import pytest

from pretend2paint.ui import i18n, round_result, spy_guess, voting
from pretend2paint.ui.app_logic import _WAITING_TEXT
from pretend2paint.ui.i18n import EN, tr

UI_DIR = Path(i18n.__file__).parent
CJK = re.compile(r"[一-鿿]")


@pytest.fixture(autouse=True)
def _reset_language():
    i18n.set_language("zh")
    yield
    i18n.set_language("zh")


def _tr_literals() -> set[str]:
    """ui/ 底下所有 ``tr("…")`` 的第一個字串參數。"""
    found = set()
    for path in UI_DIR.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", None) == "tr"
                and node.args
                and isinstance(node.args[0], ast.Constant)
            ):
                found.add(node.args[0].value)
    return found


def _constant_strings() -> set[str]:
    """在使用的地方才翻譯的模組常數。"""
    values = {
        *round_result._TITLES.values(),
        *round_result._VOID_TITLES.values(),
        *round_result._INTERRUPTED_TITLES.values(),
        *_WAITING_TEXT.values(),
        spy_guess.WAITING_MESSAGE,
        spy_guess.SUBMITTED_MESSAGE,
    }
    values |= {getattr(voting, n) for n in dir(voting) if n.endswith("_MESSAGE")}
    return values | _tk_constant_strings()


def _tk_constant_strings() -> set[str]:
    """要 tkinter 才 import 得到的畫面常數；CI 沒有 tkinter 時略過（字面字串仍由 _tr_literals 檢查）。"""
    try:
        from pretend2paint.ui._role_prompt_window import _ROLE_STYLE
        from pretend2paint.ui.drawing_screens import DrawingScreen, SpyDrawingScreen
    except ModuleNotFoundError as error:
        if error.name != "tkinter":
            raise
        return set()
    values = {style[-1] for style in _ROLE_STYLE.values()}
    for cls in (DrawingScreen, SpyDrawingScreen):
        values |= {cls._submit_text, cls._accepted_title, cls._accepted_message}
    return values


def test_every_translated_string_has_english():
    keys = {s for s in _tr_literals() | _constant_strings() if CJK.search(s)}
    missing = sorted(keys - EN.keys())
    assert not missing, f"缺英文翻譯：{missing}"


def test_chinese_is_the_default_and_unchanged():
    assert tr("▶  建立房間") == "▶  建立房間"
    assert tr("第 {n} 回合", n=2) == "第 2 回合"


def test_english_translates_and_formats():
    i18n.set_language("en")
    assert tr("▶  建立房間") == "▶  Create room"
    assert tr("第 {n} 回合", n=2) == "Round 2"
    assert tr("沒有翻譯的字") == "沒有翻譯的字"


def test_placeholders_match_between_languages():
    names = re.compile(r"\{(\w+)\}")
    for zh, en in EN.items():
        assert set(names.findall(zh)) == set(names.findall(en)), zh


def test_unknown_language_falls_back_to_chinese():
    i18n.set_language("fr")
    assert i18n.get_language() == "zh"


def test_save_and_load_language(tmp_path):
    path = tmp_path / "settings.json"
    i18n.save_language("en", path)
    i18n.set_language("zh")
    assert i18n.load_language(path) == "en"
    assert tr("取消") == "Cancel"


def test_load_language_without_file_uses_default(tmp_path):
    i18n.set_language("en")
    assert i18n.load_language(tmp_path / "missing.json") == "zh"


def test_models_follow_the_language():
    i18n.set_language("en")
    assert (
        spy_guess.spy_guess_model(object()).message
        == "Voting is over! The spy is guessing the word…"
    )


def test_word_shows_each_player_their_own_language():
    assert i18n.word("watermelon") == "西瓜"
    assert i18n.word("西瓜") == "西瓜"
    assert i18n.word("Fruit（水果）") == "水果"
    i18n.set_language("en")
    assert i18n.word("watermelon") == "watermelon"
    assert i18n.word("西瓜") == "watermelon"
    assert i18n.word("Fruit（水果）") == "Fruit"


def test_word_covers_every_card_and_category():
    from pretend2paint.core.part_b import WordBank

    for lang in ("zh", "en"):
        i18n.set_language(lang)
        for card in WordBank.default().cards:
            shown = (i18n.word(card.answer), i18n.word(card.hint))
            has_cjk = [bool(CJK.search(text)) for text in shown]
            assert has_cjk == ([True, True] if lang == "zh" else [False, False]), (card, shown)


def test_word_leaves_unknown_text_alone():
    i18n.set_language("en")
    assert i18n.word("自訂題目") == "自訂題目"
    assert i18n.word(None) is None
