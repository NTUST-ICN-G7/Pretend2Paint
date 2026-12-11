"""玩家輸入文字的字數與髒話檢查（不碰 tkinter）。

只擋常見字詞，不可能擋掉所有寫法。與答案無關，不判斷猜對猜錯。
"""

import re
import unicodedata

from pretend2paint.ui.i18n import tr

MAX_GUESS_LENGTH = 20
HIDDEN_TEXT = "（不當內容）"

# 只放明確的詞，避免誤擋「樹幹」「媽媽的」這類正常文字。
_BAD_WORDS = (
    "幹你",
    "幹妳",
    "幹林",
    "幹爆",
    "操你",
    "操妳",
    "肏",
    "他媽的",
    "去你媽",
    "你媽",
    "妳媽",
    "林娘",
    "靠北",
    "靠杯",
    "靠腰",
    "機掰",
    "雞掰",
    "雞雞",
    "屌",
    "懶叫",
    "王八蛋",
    "婊子",
    "賤人",
    "智障",
    "傻逼",
    "傻屄",
)
_BAD_EXACT = frozenset({"幹", "操", "靠", "媽的"})
_BAD_ENGLISH = re.compile(r"\b(?:fuck\w*|motherfuck\w*|shit\w*|bitch\w*|asshole\w*|cunt\w*|dick)\b")


def has_profanity(text: str) -> bool:
    """是否含有髒話；會忽略全形／大小寫，以及中文字之間的空白與標點。"""
    folded = unicodedata.normalize("NFKC", text).casefold()
    compact = "".join(ch for ch in folded if ch.isalnum())
    return (
        compact in _BAD_EXACT
        or any(word in compact for word in _BAD_WORDS)
        or _BAD_ENGLISH.search(folded) is not None
    )


def guess_error(text: str) -> str | None:
    """不能送出的原因；可以送出或還沒輸入時回傳 None。"""
    cleaned = text.strip()
    if len(cleaned) > MAX_GUESS_LENGTH:
        return tr(
            "最多 {limit} 個字（目前 {count} 個字）", limit=MAX_GUESS_LENGTH, count=len(cleaned)
        )
    if has_profanity(cleaned):
        return tr("請不要輸入不當內容")
    return None


def safe_display(text: str) -> str:
    """顯示別人輸入的文字前呼叫：遮掉髒話、截斷過長的文字。

    別人的電腦可能沒有做輸入檢查，所以顯示端也要擋。
    """
    if has_profanity(text):
        return HIDDEN_TEXT
    if len(text) > MAX_GUESS_LENGTH:
        return text[:MAX_GUESS_LENGTH] + "…"
    return text
