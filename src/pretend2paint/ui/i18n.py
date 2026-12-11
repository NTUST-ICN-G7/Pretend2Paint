"""介面語言：中文（預設）與英文。

用法::

    from pretend2paint.ui.i18n import tr
    tr("建立房間")                 # 中文介面回傳原字串，英文介面回傳翻譯
    tr("第 {n} 回合", n=3)          # 可帶參數，用 str.format

- **鍵就是中文原文**：中文介面完全不變，沒翻到的字串也會照常顯示中文。
- 只翻譯介面文字；題目、提示、暱稱等遊戲資料與 Core 送來的錯誤訊息不翻。
- 切換語言後由 ``app.py`` 重建所有畫面；語言設定存在 ``~/.pretend2paint.json``。
"""

from __future__ import annotations

import json
import logging
import re
from functools import cache
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

LANGUAGES: dict[str, str] = {"zh": "中文", "en": "English"}
DEFAULT_LANGUAGE = "zh"
SETTINGS_PATH = Path.home() / ".pretend2paint.json"

_language = DEFAULT_LANGUAGE


def get_language() -> str:
    return _language


def set_language(code: str) -> None:
    """切換語言；不認得的代碼當成預設語言。"""
    global _language
    _language = code if code in LANGUAGES else DEFAULT_LANGUAGE


def tr(text: str, /, **kwargs: Any) -> str:
    """翻譯介面文字；``kwargs`` 會用 ``str.format`` 填進去。"""
    if _language == "en":
        text = EN.get(text, text)
    return text.format(**kwargs) if kwargs else text


_CATEGORY = re.compile(r"^(?P<en>[^（]+?)\s*（(?P<zh>[^）]+)）$")
_CJK = re.compile(r"[\u4e00-\u9fff]")


@cache
def _word_pairs() -> dict[str, tuple[str, str]]:
    """題庫裡每個答案的 ``(英文, 中文)``；中英文都能當鍵查到同一組。"""
    from pretend2paint.core.part_b import WordBank  # 只在第一次用到時讀題庫

    pairs: dict[str, tuple[str, str]] = {}
    for card in WordBank.default().cards:
        names = (card.answer, *card.aliases)
        en = next((n for n in names if not _CJK.search(n)), card.answer)
        zh = next((n for n in names if _CJK.search(n)), card.answer)
        for name in names:
            pairs.setdefault(name.strip().lower(), (en, zh))
    return pairs


def word(text: str | None) -> str | None:
    """把題目或提示換成目前介面的語言。

    - 類別提示 ``Fruit（水果）``：中文介面顯示「水果」，英文介面顯示 ``Fruit``。
    - 答案：用題庫的英文答案與中文別名互換（``watermelon`` ↔ ``西瓜``）。
    - 題庫裡找不到的文字照原樣顯示。

    每個玩家各自看自己的語言；猜詞時中英文都算對（由 Core 的別名判斷）。
    """
    if not text:
        return text
    match = _CATEGORY.match(text.strip())
    if match:
        return match["en"].strip() if _language == "en" else match["zh"].strip()
    pair = _word_pairs().get(text.strip().lower())
    if pair is None:
        return text
    return pair[0] if _language == "en" else pair[1]


def load_language(path: Path | None = None) -> str:
    """從設定檔讀語言並套用；讀不到就用預設值。"""
    try:
        data = json.loads((path or SETTINGS_PATH).read_text(encoding="utf-8"))
        set_language(str(data.get("language", DEFAULT_LANGUAGE)))
    except OSError, ValueError, AttributeError:
        set_language(DEFAULT_LANGUAGE)
    return _language


def save_language(code: str, path: Path | None = None) -> None:
    """套用並存下語言設定；存檔失敗只記 log，不影響遊戲。"""
    set_language(code)
    target = path or SETTINGS_PATH
    try:
        data: dict[str, Any] = {}
        if target.exists():
            loaded = json.loads(target.read_text(encoding="utf-8"))
            data = loaded if isinstance(loaded, dict) else {}
        data["language"] = _language
        target.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except OSError, ValueError:
        logger.warning("無法儲存語言設定到 %s", target)


EN: dict[str, str] = {
    # ---------------------------------------------------------------- 設定
    "⚙  設定": "⚙  Settings",
    "設定": "Settings",
    "語言": "Language",
    "完成": "Done",
    "切換語言後會回到主選單。": "Switching the language takes you back to the main menu.",
    # ---------------------------------------------------------------- Main Menu
    "輸入暱稱，建立房間或加入朋友的房間。": "Enter a nickname, then create a room or join a friend's.",
    "準備好開畫了嗎？": "Ready to draw?",
    "你的暱稱": "Your nickname",
    "▶  建立房間": "▶  Create room",
    "🔍  加入房間": "🔍  Join room",
    "房號（4 位數）或房主 IP": "Room code (4 digits) or host IP",
    "確認加入": "Join",
    "取消": "Cancel",
    "附近的房間": "Rooms nearby",
    "⏏  離開遊戲": "⏏  Quit game",
    "還沒找到房間，可以自己開一間！": "No rooms yet. Why not create one?",
    "・遊戲中": " · in game",
    "畫一畫・藏起來・猜間諜！": "Draw · Hide · Find the spy!",
    "請先輸入暱稱。": "Please enter a nickname first.",
    "正在建立房間……": "Creating room…",
    "請輸入暱稱和房號。": "Please enter a nickname and a room code.",
    "正在加入房間……": "Joining room…",
    "輸入房號，或點下面的房間。": "Type a room code, or tap a room below.",
    "{players} 人": "{players} players",
    "{name}的房間": "{name}'s room",
    "房號 {code}　{name}（{players} 人，{state}）": "Room {code}  {name} ({players} players, {state})",
    "可加入": "open",
    "遊戲中": "in game",
    # ---------------------------------------------------------------- Lobby
    "還差 {n} 位玩家才能開始": "Need {n} more player(s)",
    "人數夠了，可以開始！": "Ready to start!",
    "等待房主開始遊戲": "Waiting for the host to start",
    "{name}（房主）": "{name} (host)",
    "🏠  等待房間": "🏠  Lobby",
    "房號  {code}": "Room  {code}",
    "房號": "Room code",
    "玩家": "Players",
    "局數": "Rounds",
    "{n} 局": "{n}",
    "作畫時間": "Drawing time",
    "{n} 秒": "{n} s",
    "房主": "Host",
    "其他人也可以輸入你的 IP 加入": "Others can join with your IP",
    "至少 {n} 人才能開始": "At least {n} players to start",
    "▶  開始遊戲": "▶  Start game",
    "等待中…": "Waiting…",
    "你": "You",
    "正在開始……": "Starting…",
    # ---------------------------------------------------------------- 角色
    "一般玩家": "Civilian",
    "間諜": "Spy",
    "答案": "Answer",
    "提示": "Hint",
    "把題目畫出來，但別畫得太明顯——小心間諜在偷看！": (
        "Draw the word, but not too obviously. The spy is watching!"
    ),
    "你不知道答案。看提示和別人的畫，畫一張混得進去的圖！": (
        "You don't know the word. Use the hint and the others' drawings to blend in!"
    ),
    "{icon}  你的身分": "{icon}  Your role",
    "第 {n} 回合": "Round {n}",
    "你這一局是": "This round you are",
    "你的提示": "Your hint",
    "你的題目": "Your word",
    "馬上開始畫圖……": "Drawing starts soon…",
    # ---------------------------------------------------------------- 等待、主程式
    "⏏  離開房間": "⏏  Leave room",
    "畫面更新失敗，請看終端機的錯誤訊息": "Screen update failed. See the terminal for details.",
    "正在發題……": "Dealing the words…",
    "一般玩家正在畫圖……": "Civilians are drawing…",
    "間諜正在畫圖……": "The spy is drawing…",
    "正在審查畫作……": "Reviewing drawings…",
    "連線中……": "Connecting…",
    "請稍候……": "Please wait…",
    "{label}：{text}": "{label}: {text}",
    "⏳  請稍候": "⏳  Please wait",
    # ---------------------------------------------------------------- 畫圖
    "細": "Thin",
    "中": "Medium",
    "粗": "Thick",
    "極粗": "Extra thick",
    "✏️\n畫筆": "✏️\nPen",
    "🪣\n填滿": "🪣\nFill",
    "🧽\n橡皮擦": "🧽\nEraser",
    "↩️\n復原": "↩️\nUndo",
    "🗑\n清空": "🗑\nClear",
    "尚無畫作內容": "No drawing yet",
    "無法顯示此畫作": "Can't show this drawing",
    "時間到，等待切換……": "Time's up, switching…",
    "送出中，等待房主確認……": "Sending, waiting for the host…",
    "畫作提交被拒絕": "Drawing was rejected",
    "畫作提交被拒絕，重試": "Drawing rejected, try again",
    "✔  完成！": "✔  Done!",
    "畫作已送出！": "Drawing sent!",
    "正在等待其他玩家完成作畫，請稍候……": "Waiting for the other players to finish drawing…",
    "🎨  畫圖時間！": "🎨  Time to draw!",
    "🚫 不能寫字或畫文字提示": "🚫 No letters or written clues",
    "在畫布上拖曳滑鼠開始畫": "Drag on the canvas to start drawing",
    "目前筆畫數：{n} 筆": "Strokes: {n}",
    "（未提供題目）": "(no word given)",
    "本階段剩餘時間：{n}s": "Time left: {n}s",
    "等待房主進入下一階段……": "Waiting for the host to move on…",
    "✔  送出偽裝": "✔  Submit disguise",
    "偽裝畫作已送出！": "Disguise sent!",
    "正在等待進入下一階段，請保持鎮定……": "Waiting for the next phase. Stay cool…",
    "🕵️  間諜作畫：看參考圖，混進去！": "🕵️  Spy: study the references and blend in!",
    "👀 參考畫作": "👀 Reference drawings",
    "尚未下筆": "Nothing drawn yet",
    "等待間諜行動……": "Waiting for the spy…",
    "間諜正在觀察畫作並完成偽裝，請稍候……": "The spy is studying the drawings and disguising…",
    "等待間諜完成作畫": "Waiting for the spy to finish",
    "間諜正在觀察平民畫作並完成偽裝畫作，請稍候……": (
        "The spy is studying the civilians' drawings and drawing a disguise…"
    ),
    "尚無參考圖": "No reference yet",
    "目前尚未收到平民畫作": "No civilian drawings received yet",
    "畫作 {i} / {n}": "Drawing {i} / {n}",
    # ---------------------------------------------------------------- 投票
    "🛡 一定不是間諜": "🛡 Definitely not the spy",
    "不可投": "Can't vote",
    "○ 點一下選這張": "○ Tap to pick",
    "✓ 已選這張": "✓ Picked",
    "🗳  投票時間！": "🗳  Time to vote!",
    "先點一張畫作": "Pick a drawing first",
    "棄票": "Abstain",
    "🗳  投給 {label}": "🗳  Vote for {label}",
    "請選一張你認為是間諜畫的畫作": "Pick the drawing you think the spy made",
    "畫作已公開，等待進入投票階段……": "Drawings revealed. Voting starts soon…",
    "這一階段不需要你投票，請等待其他玩家……": "No vote needed from you now. Please wait…",
    "你是間諜，這回合不能投票，請等待結果……": "You're the spy, so you can't vote this round. Please wait…",
    "已投票，等待其他玩家……": "Vote sent. Waiting for the others…",
    "已棄票，等待其他玩家……": "Abstained. Waiting for the others…",
    "已送出，等待其他玩家……": "Sent. Waiting for the others…",
    # ---------------------------------------------------------------- 猜詞
    "🕵️  間諜的最後機會：猜答案！": "🕵️  The spy's last chance: guess the word!",
    "✔  送出答案": "✔  Submit guess",
    "投票結束！間諜正在猜答案……": "Voting is over! The spy is guessing the word…",
    "已送出，等待結果……": "Sent. Waiting for the result…",
    "輪到你猜答案！猜猜看一般玩家的答案是什麼？（只有一次機會）": (
        "Your turn! What was the civilians' word? (one try only)"
    ),
    "最多 {limit} 個字（目前 {count} 個字）": "At most {limit} characters (now {count})",
    "請不要輸入不當內容": "Please don't use inappropriate words",
    "剩餘時間：{n}s": "Time left: {n}s",
    # ---------------------------------------------------------------- 結算
    "間諜成功潛伏！": "The spy got away!",
    "間諜被抓到了，但猜中答案！": "The spy was caught but guessed the word!",
    "間諜被抓到了！": "The spy was caught!",
    "平票！間諜猜中答案": "Tie! The spy guessed the word",
    "平票！間諜沒猜中": "Tie! The spy guessed wrong",
    "本局作廢！參考圖違規，重新開局": "Round void: reference drawing broke the rules. Restarting.",
    "本局作廢！有玩家斷線，重新開局": "Round void: a player disconnected. Restarting.",
    "房主斷線，遊戲中斷": "The host disconnected. Game stopped.",
    "人數不足，遊戲提前結束": "Not enough players. Game ended early.",
    "第 {n} / {total} 回合結果": "Round {n} / {total} results",
    "第 {n} 回合結果": "Round {n} results",
    "回合結果": "Round results",
    "回合結束": "Round over",
    "參考圖": "Reference",
    "違規": "Broke rules",
    "、": ", ",
    "最終排名": "Final ranking",
    "分數截至第 {n} 回合": "Scores after round {n}",
    "目前分數": "Current scores",
    "遊戲中斷，尚無分數": "Game stopped. No scores yet.",
    "未知": "Unknown",
    "本局不計分": "This round doesn't count",
    "等一下會重新開這一局": "The round will restart shortly",
    "🕵️  間諜是…": "🕵️  The spy is…",
    "間諜的提示": "Spy's hint",
    "間諜猜：{guess}": "Spy guessed: {guess}",
    "✓ 猜對了": "✓ Correct",
    "✗ 猜錯了": "✗ Wrong",
    "🖼  畫作與得票": "🖼  Drawings & votes",
    "作者": "Artist",
    "備註": "Note",
    "得票": "Votes",
    "畫作": "Drawing",
    "⭐  分數": "⭐  Scores",
    "（已移出）": " (removed)",
    "本回合": "Round",
    "總分": "Total",
    "名次": "#",
    "⚠ {name} 已被移出本場遊戲": "⚠ {name} was removed",
    "🏠  回主選單": "🏠  Main menu",
    "遊戲結束，謝謝遊玩！": "Game over. Thanks for playing!",
    "離開房間": "Leave room",
    "等待房主開始下一局……": "Waiting for the host to start the next round…",
    "▶  下一局": "▶  Next round",
}
